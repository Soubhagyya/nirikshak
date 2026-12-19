"""Evidence Manifest Creation, Signing, Independent Verification & ZIP Export."""

import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    AnalysisResult,
    AuditLog,
    CapturedImage,
    DigitalSignature,
    EvidenceManifest,
    ExportRecord,
    TestRecord,
    TrustedSigningKey,
    User,
)
from app.services.audit.service import append_audit_event, verify_audit_chain
from app.services.cryptography.service import (
    canonicalize_json,
    key_manager,
    sha256_bytes,
    sha256_text,
)

INTEGRITY_LIMITATION_NOTE = (
    "A valid cryptographic signature and hash prove integrity relative to the server signing key "
    "at signing time. They do NOT independently verify physical presence, true device clock accuracy, "
    "or scientific confirmation of a substance. Presumptive field-test results require laboratory confirmation."
)


def _get_original_image(test_record: TestRecord) -> Optional[CapturedImage]:
    originals = [img for img in test_record.images if img.image_role == "ORIGINAL"]
    if not originals:
        return None
    return sorted(originals, key=lambda x: x.created_at, reverse=True)[0]


def _get_latest_analysis(test_record: TestRecord) -> Optional[AnalysisResult]:
    latest = [a for a in test_record.analysis_results if a.is_latest]
    if latest:
        return sorted(latest, key=lambda x: x.created_at, reverse=True)[0]
    if test_record.analysis_results:
        return sorted(test_record.analysis_results, key=lambda x: x.created_at, reverse=True)[0]
    return None


def build_and_sign_manifest(
    db: Session,
    test_record: TestRecord,
    actor: Optional[User] = None,
    ip_address: Optional[str] = None,
) -> EvidenceManifest:
    """Create canonical evidence manifest and sign it using server-side Ed25519 key."""
    key_manager.register_active_key(db)
    original_img = _get_original_image(test_record)
    if not original_img:
        raise ValueError("Cannot sign evidence manifest without an original captured image.")

    analysis = _get_latest_analysis(test_record)
    profile_ver = test_record.profile_version

    # Mark previous manifests as non-current (never delete!)
    for m in test_record.manifests:
        if m.is_current:
            m.is_current = False

    payload: Dict[str, Any] = {
        "payload_version": "1.0",
        "evidence_id": test_record.evidence_id,
        "case_id": test_record.case.case_number,
        "sample_reference_id": test_record.sample.sample_reference_id if test_record.sample else None,
        "image_sha256": original_img.sha256_hash,
        "image_size_bytes": original_img.file_size_bytes,
        "operator_id": test_record.officer.operator_id,
        "unit_code": test_record.unit.code if test_record.unit else None,
        "capture_timestamp": (
            test_record.client_captured_at.isoformat() if test_record.client_captured_at else original_img.captured_at.isoformat()
        ),
        "server_received_at": test_record.server_received_at.isoformat(),
        "location_metadata": test_record.location_snapshot or {
            "location_name": test_record.case.location_name,
            "location_source": test_record.case.location_source,
            "latitude": test_record.case.latitude,
            "longitude": test_record.case.longitude,
            "accuracy_m": test_record.case.gps_accuracy_m,
        },
        "kit_id": test_record.kit.kit_code,
        "kit_batch_number": test_record.kit_batch_number,
        "analysis_profile_id": profile_ver.profile.profile_code if profile_ver else None,
        "analysis_profile_version": profile_ver.version_label if profile_ver else None,
        "analysis_profile_validation_status": profile_ver.validation_status if profile_ver else "UNSPECIFIED",
        "analysis_result": analysis.outcome if analysis else (test_record.machine_outcome or "UNANALYSED"),
        "classifier_mode": analysis.classifier_mode if analysis else "UNSPECIFIED",
        "record_version": test_record.record_version,
        "is_demo_record": test_record.is_demo_record,
    }

    canonical = canonicalize_json(payload)
    manifest_hash = sha256_text(canonical)
    sig_b64, key_id = key_manager.sign_canonical_payload(canonical)

    manifest = EvidenceManifest(
        test_record_id=test_record.id,
        evidence_id=test_record.evidence_id,
        record_version=test_record.record_version,
        payload_version="1.0",
        canonical_payload=canonical,
        payload_json=payload,
        manifest_sha256=manifest_hash,
        image_sha256=original_img.sha256_hash,
        is_current=True,
    )
    db.add(manifest)
    db.flush()

    signature = DigitalSignature(
        manifest_id=manifest.id,
        signing_key_id=key_id,
        algorithm="Ed25519",
        signature_b64=sig_b64,
        signed_payload_version="1.0",
        signed_at=datetime.now(timezone.utc),
    )
    db.add(signature)
    db.flush()

    append_audit_event(
        db,
        action="EVIDENCE_MANIFEST_SIGNED",
        resource_type="EVIDENCE",
        resource_id=test_record.evidence_id,
        actor=actor,
        ip_address=ip_address,
        details={
            "manifest_sha256": manifest_hash,
            "image_sha256": original_img.sha256_hash,
            "signing_key_id": key_id,
            "record_version": test_record.record_version,
            "outcome": payload["analysis_result"],
        },
    )
    return manifest


def verify_evidence_record(
    db: Session,
    test_record: TestRecord,
    log_event: bool = True,
    actor: Optional[User] = None,
) -> Dict[str, Any]:
    """Run all cryptographic verification checks on an evidence record."""
    now = datetime.now(timezone.utc)
    original_img = _get_original_image(test_record)
    current_manifests = [m for m in test_record.manifests if m.is_current]
    manifest = current_manifests[0] if current_manifests else None

    checks: Dict[str, Any] = {
        "image_hash": {"status": "UNAVAILABLE", "stored": None, "computed": None},
        "manifest_hash": {"status": "UNAVAILABLE", "stored": None, "computed": None},
        "signature": {"status": "UNAVAILABLE", "key_id": None, "algorithm": "Ed25519"},
        "audit_chain": {"status": "UNAVAILABLE"},
        "record_version": {"status": "UNAVAILABLE", "record_version": test_record.record_version, "manifest_version": None},
    }

    if not original_img or not manifest or not manifest.signature:
        result = {
            "evidence_id": test_record.evidence_id,
            "overall_status": "RECORD INCOMPLETE",
            "verified_at": now.isoformat(),
            "checks": checks,
            "limitations": INTEGRITY_LIMITATION_NOTE,
            "is_demo_record": test_record.is_demo_record,
        }
        return result

    # 1. Recalculate original image SHA-256 directly from disk bytes
    from app.core.config import BACKEND_ROOT
    img_path = Path(original_img.storage_path)
    if not img_path.is_absolute():
        img_path = BACKEND_ROOT / original_img.storage_path.replace("\\", "/")
    if img_path.exists():
        raw_bytes = img_path.read_bytes()
        computed_img_hash = sha256_bytes(raw_bytes)
        match_img = (computed_img_hash == original_img.sha256_hash == manifest.image_sha256)
        checks["image_hash"] = {
            "status": "PASS" if match_img else "FAIL",
            "stored": original_img.sha256_hash,
            "manifest_recorded": manifest.image_sha256,
            "computed": computed_img_hash,
            "file_size_bytes": len(raw_bytes),
        }
    else:
        checks["image_hash"] = {
            "status": "MISSING_FILE",
            "stored": original_img.sha256_hash,
            "computed": None,
        }

    # 2. Verify canonical manifest hash
    computed_manifest_hash = sha256_text(manifest.canonical_payload)
    checks["manifest_hash"] = {
        "status": "PASS" if computed_manifest_hash == manifest.manifest_sha256 else "FAIL",
        "stored": manifest.manifest_sha256,
        "computed": computed_manifest_hash,
    }

    # 3. Verify Ed25519 signature strictly against trusted key registry
    sig = manifest.signature
    trusted_key = db.query(TrustedSigningKey).filter(
        TrustedSigningKey.key_id == sig.signing_key_id
    ).first()
    if not trusted_key:
        checks["signature"] = {
            "status": "UNTRUSTED_KEY",
            "key_id": sig.signing_key_id,
            "algorithm": sig.algorithm,
            "signed_at": sig.signed_at.isoformat(),
        }
    elif trusted_key.status == "REVOKED":
        checks["signature"] = {
            "status": "KEY_REVOKED",
            "key_id": sig.signing_key_id,
            "algorithm": sig.algorithm,
            "key_fingerprint": trusted_key.fingerprint_sha256,
        }
    else:
        sig_ok = key_manager.verify_signature_with_pem(
            manifest.canonical_payload, sig.signature_b64, trusted_key.public_key_pem
        )
        checks["signature"] = {
            "status": "PASS" if sig_ok else "FAIL",
            "key_id": sig.signing_key_id,
            "algorithm": sig.algorithm,
            "key_fingerprint": trusted_key.fingerprint_sha256,
            "key_status": trusted_key.status,
            "is_demo_key": trusted_key.is_demo_key,
            "signed_at": sig.signed_at.isoformat(),
        }

    # 4. Verify record version alignment
    ver_ok = manifest.record_version == test_record.record_version
    checks["record_version"] = {
        "status": "PASS" if ver_ok else "MISMATCH",
        "record_version": test_record.record_version,
        "manifest_version": manifest.record_version,
    }

    # 5. Verify full append-only audit hash chain
    audit_check = verify_audit_chain(db, resource_id=test_record.evidence_id)
    checks["audit_chain"] = audit_check

    # Determine overall status with strict fail-closed semantics
    if checks["image_hash"]["status"] in {"FAIL", "MISSING_FILE"}:
        overall = "IMAGE HASH MISMATCH"
    elif checks["manifest_hash"]["status"] == "FAIL" or checks["signature"]["status"] in {"FAIL", "UNTRUSTED_KEY", "KEY_REVOKED"}:
        overall = "SIGNATURE INVALID"
    elif audit_check["status"] != "VERIFIED":
        overall = "AUDIT CHAIN BROKEN"
    elif checks["record_version"]["status"] != "PASS":
        overall = "RECORD INCOMPLETE"
    else:
        overall = "VERIFIED"

    if log_event:
        append_audit_event(
            db,
            action="EVIDENCE_VERIFIED",
            resource_type="EVIDENCE",
            resource_id=test_record.evidence_id,
            actor=actor,
            details={"overall_status": overall},
            commit=True,
        )

    return {
        "evidence_id": test_record.evidence_id,
        "case_number": test_record.case.case_number,
        "overall_status": overall,
        "verified_at": now.isoformat(),
        "public_key_id": sig.signing_key_id,
        "public_key_fingerprint": checks["signature"].get("key_fingerprint"),
        "checks": checks,
        "manifest_payload": manifest.payload_json,
        "limitations": INTEGRITY_LIMITATION_NOTE,
        "is_demo_record": test_record.is_demo_record,
    }


def verify_exported_package_bytes(db: Session, zip_bytes: bytes) -> Dict[str, Any]:
    """Independently verify an uploaded NIRIKSHAK evidence export ZIP package."""
    now = datetime.now(timezone.utc)
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), "r")
    except Exception:
        return {
            "overall_status": "RECORD INCOMPLETE",
            "verified_at": now.isoformat(),
            "error": "Uploaded file is not a valid ZIP evidence package.",
            "limitations": INTEGRITY_LIMITATION_NOTE,
        }

    required = {"manifest.json", "signature.json"}
    names = set(zf.namelist())
    if not required.issubset(names):
        return {
            "overall_status": "RECORD INCOMPLETE",
            "verified_at": now.isoformat(),
            "error": f"Package is missing required files: {sorted(required - names)}",
            "limitations": INTEGRITY_LIMITATION_NOTE,
        }

    manifest_raw = zf.read("manifest.json").decode("utf-8")
    manifest_obj = json.loads(manifest_raw)
    sig_obj = json.loads(zf.read("signature.json").decode("utf-8"))

    canonical_payload = manifest_obj.get("canonical_payload") or canonicalize_json(manifest_obj.get("payload", {}))
    expected_img_hash = manifest_obj.get("image_sha256") or manifest_obj.get("payload", {}).get("image_sha256")
    evidence_id = manifest_obj.get("evidence_id") or manifest_obj.get("payload", {}).get("evidence_id", "UNKNOWN")

    # Find original image entry
    orig_candidates = [n for n in names if n.startswith("original_image.")]
    if not orig_candidates:
        img_check = {"status": "MISSING_FILE", "stored": expected_img_hash, "computed": None}
    else:
        img_bytes = zf.read(orig_candidates[0])
        computed_img = sha256_bytes(img_bytes)
        img_check = {
            "status": "PASS" if computed_img == expected_img_hash else "FAIL",
            "stored": expected_img_hash,
            "computed": computed_img,
            "filename": orig_candidates[0],
        }

    # Verify manifest hash
    computed_manifest = sha256_text(canonical_payload)
    stored_manifest = manifest_obj.get("manifest_sha256")
    manifest_check = {
        "status": "PASS" if computed_manifest == stored_manifest else "FAIL",
        "stored": stored_manifest,
        "computed": computed_manifest,
    }

    # Strictly look up public key from trusted server registry — NEVER trust a key inside the ZIP!
    key_id = sig_obj.get("signing_key_id")
    trusted_key = db.query(TrustedSigningKey).filter(TrustedSigningKey.key_id == key_id).first() if key_id else None
    if not trusted_key:
        sig_check = {
            "status": "UNTRUSTED_KEY",
            "key_id": key_id,
            "message": "Signing key ID is not present in NIRIKSHAK's trusted key registry.",
        }
    elif trusted_key.status == "REVOKED":
        sig_check = {"status": "KEY_REVOKED", "key_id": key_id}
    else:
        sig_ok = key_manager.verify_signature_with_pem(
            canonical_payload, sig_obj.get("signature_b64", ""), trusted_key.public_key_pem
        )
        sig_check = {
            "status": "PASS" if sig_ok else "FAIL",
            "key_id": key_id,
            "algorithm": sig_obj.get("algorithm", "Ed25519"),
            "key_fingerprint": trusted_key.fingerprint_sha256,
            "is_demo_key": trusted_key.is_demo_key,
        }

    # Check included audit trail excerpt if present
    audit_check: Dict[str, Any] = {"status": "NOT_INCLUDED"}
    if "audit_trail.json" in names:
        try:
            audit_rows = json.loads(zf.read("audit_trail.json").decode("utf-8"))
            audit_check = {
                "status": "PASS" if isinstance(audit_rows, list) and len(audit_rows) > 0 else "EMPTY",
                "entries_included": len(audit_rows) if isinstance(audit_rows, list) else 0,
                "note": "Excerpt verified structurally; full chain verification requires the authoritative registry.",
            }
        except Exception:
            audit_check = {"status": "MALFORMED"}

    if img_check["status"] != "PASS":
        overall = "IMAGE HASH MISMATCH"
    elif manifest_check["status"] != "PASS" or sig_check["status"] != "PASS":
        overall = "SIGNATURE INVALID"
    else:
        overall = "VERIFIED"

    return {
        "evidence_id": evidence_id,
        "overall_status": overall,
        "verified_at": now.isoformat(),
        "public_key_id": key_id,
        "public_key_fingerprint": sig_check.get("key_fingerprint"),
        "checks": {
            "image_hash": img_check,
            "manifest_hash": manifest_check,
            "signature": sig_check,
            "audit_chain": audit_check,
        },
        "manifest_payload": manifest_obj.get("payload", {}),
        "limitations": INTEGRITY_LIMITATION_NOTE,
    }


def build_evidence_export_zip(db: Session, test_record: TestRecord, actor: User) -> tuple[bytes, str, str]:
    """Generate a complete ZIP evidence package with manifest, signature, images, and audit excerpt."""
    original_img = _get_original_image(test_record)
    calibrated_imgs = [i for i in test_record.images if i.image_role == "CALIBRATED"]
    roi_imgs = [i for i in test_record.images if i.image_role == "ROI_CROP"]
    current_manifests = [m for m in test_record.manifests if m.is_current]
    manifest = current_manifests[0] if current_manifests else None
    analysis = _get_latest_analysis(test_record)
    audit_entries = (
        db.query(AuditLog)
        .filter(AuditLog.resource_id == test_record.evidence_id)
        .order_by(AuditLog.sequence_number.asc())
        .all()
    )

    from app.core.config import BACKEND_ROOT

    def _rp(sp: str) -> Path:
        pp = Path(sp)
        return pp if pp.is_absolute() else (BACKEND_ROOT / sp.replace("\\", "/"))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if original_img and _rp(original_img.storage_path).exists():
            ext = _rp(original_img.storage_path).suffix or ".png"
            zf.writestr(f"original_image{ext}", _rp(original_img.storage_path).read_bytes())

        if calibrated_imgs and _rp(calibrated_imgs[-1].storage_path).exists():
            ext = _rp(calibrated_imgs[-1].storage_path).suffix or ".png"
            zf.writestr(f"calibrated_image{ext}", _rp(calibrated_imgs[-1].storage_path).read_bytes())

        if roi_imgs and _rp(roi_imgs[-1].storage_path).exists():
            ext = _rp(roi_imgs[-1].storage_path).suffix or ".png"
            zf.writestr(f"roi_crop{ext}", _rp(roi_imgs[-1].storage_path).read_bytes())

        if manifest:
            manifest_doc = {
                "evidence_id": manifest.evidence_id,
                "record_version": manifest.record_version,
                "payload_version": manifest.payload_version,
                "image_sha256": manifest.image_sha256,
                "manifest_sha256": manifest.manifest_sha256,
                "canonical_payload": manifest.canonical_payload,
                "payload": manifest.payload_json,
                "created_at": manifest.created_at.isoformat(),
            }
            zf.writestr("manifest.json", json.dumps(manifest_doc, indent=2))
            if manifest.signature:
                sig = manifest.signature
                trusted = db.query(TrustedSigningKey).filter(TrustedSigningKey.key_id == sig.signing_key_id).first()
                sig_doc = {
                    "algorithm": sig.algorithm,
                    "signing_key_id": sig.signing_key_id,
                    "signature_b64": sig.signature_b64,
                    "signed_payload_version": sig.signed_payload_version,
                    "signed_at": sig.signed_at.isoformat(),
                    "public_key_fingerprint_hint": trusted.fingerprint_sha256 if trusted else None,
                    "warning": "Verifiers must validate against NIRIKSHAK's trusted public key registry, not an untrusted embedded key.",
                }
                zf.writestr("signature.json", json.dumps(sig_doc, indent=2))

        if analysis:
            report = {
                "outcome": analysis.outcome,
                "classifier_mode": analysis.classifier_mode,
                "algorithm_version": analysis.algorithm_version,
                "confidence_score": analysis.confidence_score,
                "uncertainty_score": analysis.uncertainty_score,
                "image_quality_status": analysis.image_quality_status,
                "calibration_status": analysis.calibration_status,
                "measured_lab": analysis.measured_lab,
                "measured_rgb": analysis.measured_rgb,
                "reference_comparisons": analysis.reference_comparisons,
                "decision_rationale": analysis.decision_rationale,
                "scientific_disclaimer": analysis.scientific_disclaimer,
                "warnings": [
                    {"code": w.code, "severity": w.severity, "message": w.message, "remediation": w.remediation}
                    for w in analysis.warnings
                ],
            }
            zf.writestr("analysis_report.json", json.dumps(report, indent=2))

        audit_list = [
            {
                "sequence_number": e.sequence_number,
                "event_id": e.event_id,
                "actor_operator_id": e.actor_operator_id,
                "action": e.action,
                "resource_id": e.resource_id,
                "occurred_at": e.occurred_at.isoformat(),
                "details": e.details,
                "previous_hash": e.previous_hash,
                "entry_hash": e.entry_hash,
            }
            for e in audit_entries
        ]
        zf.writestr("audit_trail.json", json.dumps(audit_list, indent=2))

        verification_info = verify_evidence_record(db, test_record, log_event=False)
        zf.writestr("verification_snapshot.json", json.dumps(verification_info, indent=2))

        readme_txt = (
            f"NIRIKSHAK DIGITAL EVIDENCE EXPORT PACKAGE\n"
            f"=========================================\n"
            f"Evidence ID : {test_record.evidence_id}\n"
            f"Case Number : {test_record.case.case_number}\n"
            f"Exported At : {datetime.now(timezone.utc).isoformat()}\n"
            f"Exported By : {actor.operator_id}\n"
            f"Demo Record : {test_record.is_demo_record}\n\n"
            f"DISCLAIMER:\n{INTEGRITY_LIMITATION_NOTE}\n"
        )
        zf.writestr("README.txt", readme_txt)

    zip_bytes = buf.getvalue()
    zip_hash = sha256_bytes(zip_bytes)
    filename = f"NIRIKSHAK_{test_record.evidence_id}_package.zip"

    exp = ExportRecord(
        export_type="EVIDENCE_ZIP",
        resource_id=test_record.evidence_id,
        requested_by=actor.id,
        file_name=filename,
        file_sha256=zip_hash,
    )
    db.add(exp)
    append_audit_event(
        db,
        action="EVIDENCE_EXPORTED",
        resource_type="EVIDENCE",
        resource_id=test_record.evidence_id,
        actor=actor,
        details={"export_type": "EVIDENCE_ZIP", "file_name": filename, "file_sha256": zip_hash},
        commit=True,
    )
    return zip_bytes, filename, zip_hash
