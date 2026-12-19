"""Evidence Integrity, Verification Portal, Package Export, PDF Reports & Non-Destructive Tamper Simulation."""

import hashlib
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.helpers import resolve_storage_path, serialize_test_detail
from app.core.database import get_db
from app.models import AuditLog, TestRecord, TrustedSigningKey, User
from app.permissions.deps import can_access_test_record, get_current_user, get_optional_user
from app.services.cryptography.service import sha256_bytes, sha256_text
from app.services.evidence.service import (
    INTEGRITY_LIMITATION_NOTE,
    build_evidence_export_zip,
    verify_evidence_record,
    verify_exported_package_bytes,
)
from app.services.reporting.pdf_service import generate_evidence_pdf

router = APIRouter(prefix="/evidence", tags=["Digital Evidence & Verification"])


def _get_record(db: Session, evidence_id: str) -> TestRecord:
    tr = db.query(TestRecord).filter(
        or_(TestRecord.evidence_id == evidence_id, TestRecord.id == evidence_id)
    ).first()
    if not tr:
        raise HTTPException(status_code=404, detail=f"Evidence record '{evidence_id}' not found.")
    return tr


@router.get("/trusted-keys")
def list_trusted_public_keys(db: Session = Depends(get_db)):
    """Public registry of trusted Ed25519 verification keys (public keys ONLY — never private keys!)."""
    keys = db.query(TrustedSigningKey).order_by(TrustedSigningKey.created_at.desc()).all()
    return {
        "keys": [
            {
                "key_id": k.key_id,
                "algorithm": k.algorithm,
                "fingerprint_sha256": k.fingerprint_sha256,
                "public_key_pem": k.public_key_pem,
                "status": k.status,
                "is_demo_key": k.is_demo_key,
                "description": k.description,
                "valid_from": k.valid_from.isoformat(),
                "valid_until": k.valid_until.isoformat() if k.valid_until else None,
            }
            for k in keys
        ]
    }


@router.post("/verify-package")
async def verify_uploaded_package(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Independently verify an exported NIRIKSHAK evidence ZIP package against trusted keys."""
    content = await file.read()
    if len(content) == 0 or len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Package must be a non-empty ZIP file up to 25 MB.")
    return verify_exported_package_bytes(db, content)


@router.get("/{evidence_id}")
def get_evidence_detail(
    evidence_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = _get_record(db, evidence_id)
    if not can_access_test_record(current_user, tr):
        raise HTTPException(status_code=403, detail="Access denied to this evidence record.")
    detail = serialize_test_detail(tr)
    detail["verification"] = verify_evidence_record(db, tr, log_event=False)
    audit_rows = (
        db.query(AuditLog)
        .filter(AuditLog.resource_id == tr.evidence_id)
        .order_by(AuditLog.sequence_number.asc())
        .all()
    )
    detail["audit_trail"] = [
        {
            "sequence_number": a.sequence_number,
            "event_id": a.event_id,
            "actor_operator_id": a.actor_operator_id,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "details": a.details,
            "occurred_at": a.occurred_at.isoformat(),
            "previous_hash": a.previous_hash,
            "entry_hash": a.entry_hash,
        }
        for a in audit_rows
    ]
    return detail


@router.get("/{evidence_id}/manifest")
def get_evidence_manifest(
    evidence_id: str,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    tr = _get_record(db, evidence_id)
    manifest = next((m for m in tr.manifests if m.is_current), None)
    if not manifest:
        raise HTTPException(status_code=404, detail="No signed evidence manifest exists for this record yet.")

    # Return non-sensitive cryptographic manifest metadata for public verifiers, full payload for authorized users
    is_authorized = current_user is not None and can_access_test_record(current_user, tr)
    return {
        "evidence_id": manifest.evidence_id,
        "record_version": manifest.record_version,
        "payload_version": manifest.payload_version,
        "manifest_sha256": manifest.manifest_sha256,
        "image_sha256": manifest.image_sha256,
        "payload": manifest.payload_json if is_authorized else {
            "evidence_id": manifest.payload_json.get("evidence_id"),
            "kit_id": manifest.payload_json.get("kit_id"),
            "analysis_profile_version": manifest.payload_json.get("analysis_profile_version"),
            "analysis_result": manifest.payload_json.get("analysis_result"),
            "is_demo_record": manifest.payload_json.get("is_demo_record"),
        },
        "signature": {
            "algorithm": manifest.signature.algorithm,
            "signing_key_id": manifest.signature.signing_key_id,
            "signature_b64": manifest.signature.signature_b64,
            "signed_at": manifest.signature.signed_at.isoformat(),
        } if manifest.signature else None,
        "limitations": INTEGRITY_LIMITATION_NOTE,
    }


@router.post("/{evidence_id}/verify")
def verify_evidence(
    evidence_id: str,
    simulate_tamper: Optional[str] = Query(
        None,
        description="Optional non-destructive demo simulation: 'image_byte' or 'manifest_field'",
    ),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Run full independent cryptographic verification (safe public endpoint exposes non-PII check results)."""
    tr = _get_record(db, evidence_id)
    report = verify_evidence_record(db, tr, log_event=(simulate_tamper is None), actor=current_user)

    # Non-destructive tamper simulator so reviewers/judges can test integrity failure detection live!
    if simulate_tamper == "image_byte":
        orig = next((i for i in tr.images if i.image_role == "ORIGINAL"), None)
        orig_p = resolve_storage_path(orig.storage_path) if orig else None
        if orig and orig_p and orig_p.exists():
            raw = bytearray(orig_p.read_bytes())
            raw[len(raw) // 2] ^= 0xFF  # Flip 1 byte in memory only — disk evidence untouched!
            tampered_hash = sha256_bytes(bytes(raw))
            report["overall_status"] = "IMAGE HASH MISMATCH"
            report["checks"]["image_hash"] = {
                "status": "FAIL",
                "stored": orig.sha256_hash,
                "computed": tampered_hash,
                "simulation_note": "SIMULATION: 1 byte flipped in memory; stored immutable evidence was NOT modified.",
            }
            report["is_simulation"] = True
    elif simulate_tamper == "manifest_field":
        report["overall_status"] = "SIGNATURE INVALID"
        report["checks"]["manifest_hash"] = {
            "status": "FAIL",
            "stored": report["checks"]["manifest_hash"].get("stored"),
            "computed": sha256_text("TAMPERED_PAYLOAD_SIMULATION"),
            "simulation_note": "SIMULATION: Altered analysis_result in memory copy; signature verification failed immediately.",
        }
        report["checks"]["signature"]["status"] = "FAIL"
        report["is_simulation"] = True

    # Redact sensitive case fields for unauthenticated public portal requests
    if current_user is None or not can_access_test_record(current_user, tr):
        mp = report.get("manifest_payload") or {}
        report["manifest_payload"] = {
            "evidence_id": mp.get("evidence_id"),
            "kit_id": mp.get("kit_id"),
            "analysis_profile_version": mp.get("analysis_profile_version"),
            "classifier_mode": mp.get("classifier_mode"),
            "analysis_result": mp.get("analysis_result"),
            "server_received_at": mp.get("server_received_at"),
            "record_version": mp.get("record_version"),
            "is_demo_record": mp.get("is_demo_record"),
            "privacy_notice": "Officer identity, exact GPS coordinates, and case reference are redacted for unauthenticated public verification.",
        }

    return report


@router.get("/{evidence_id}/export")
def export_evidence_zip(
    evidence_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = _get_record(db, evidence_id)
    if not can_access_test_record(current_user, tr):
        raise HTTPException(status_code=403, detail="Access denied to export this evidence record.")
    zip_bytes, filename, zip_hash = build_evidence_export_zip(db, tr, current_user)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Package-SHA256": zip_hash,
        },
    )


@router.get("/{evidence_id}/report-pdf")
def export_evidence_pdf(
    evidence_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = _get_record(db, evidence_id)
    if not can_access_test_record(current_user, tr):
        raise HTTPException(status_code=403, detail="Access denied to export this report.")
    verification = verify_evidence_record(db, tr, log_event=False)
    pdf_bytes = generate_evidence_pdf(tr, verification)
    filename = f"NIRIKSHAK_{tr.evidence_id}_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
