"""Shared serializers and notification helpers for API routes."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import (
    AnalysisResult,
    CapturedImage,
    Case,
    ImageCalibration,
    Notification,
    ReactionRegion,
    TestRecord,
    User,
)


def create_notification(
    db: Session,
    user_id: str,
    event_type: str,
    title: str,
    message: str,
    severity: str = "INFO",
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
) -> Notification:
    n = Notification(
        user_id=user_id,
        event_type=event_type,
        severity=severity,
        title=title,
        message=message,
        resource_type=resource_type,
        resource_id=resource_id,
    )
    db.add(n)
    db.flush()
    return n


def notify_supervisors_and_reviewers(
    db: Session,
    unit_id: Optional[str],
    event_type: str,
    title: str,
    message: str,
    severity: str = "INFO",
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
) -> None:
    users = db.query(User).filter(User.is_deleted.is_(False), User.status == "ACTIVE").all()
    for u in users:
        role_code = u.role.code
        if role_code in {"FORENSIC_REVIEWER", "SYSTEM_ADMINISTRATOR"}:
            create_notification(db, u.id, event_type, title, message, severity, resource_type, resource_id)
        elif role_code == "SUPERVISOR" and (u.unit_id is None or u.unit_id == unit_id):
            create_notification(db, u.id, event_type, title, message, severity, resource_type, resource_id)


def serialize_user(u: User) -> Dict[str, Any]:
    return {
        "id": u.id,
        "operator_id": u.operator_id,
        "email": u.email,
        "full_name": u.full_name,
        "badge_number": u.badge_number,
        "designation": u.designation,
        "phone": u.phone,
        "status": u.status,
        "role": {
            "id": u.role.id,
            "code": u.role.code,
            "name": u.role.name,
            "permissions": [p.code for p in u.role.permissions],
        },
        "unit": {
            "id": u.unit.id,
            "code": u.unit.code,
            "name": u.unit.name,
            "zone": u.unit.zone,
            "city": u.unit.city,
            "state": u.unit.state,
        } if u.unit else None,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


def serialize_image(img: CapturedImage) -> Dict[str, Any]:
    return {
        "id": img.id,
        "image_role": img.image_role,
        "url": f"/api/images/{img.id}",
        "original_filename": img.original_filename,
        "mime_type": img.mime_type,
        "file_size_bytes": img.file_size_bytes,
        "width_px": img.width_px,
        "height_px": img.height_px,
        "sha256_hash": img.sha256_hash,
        "capture_source": img.capture_source,
        "is_immutable": img.is_immutable,
        "quality_score": img.quality_score,
        "quality_status": img.quality_status,
        "quality_report": img.quality_report,
        "captured_at": img.captured_at.isoformat(),
    }


def serialize_calibration(cal: ImageCalibration) -> Dict[str, Any]:
    return {
        "id": cal.id,
        "original_image_id": cal.original_image_id,
        "calibrated_image_id": cal.calibrated_image_id,
        "calibrated_image_url": f"/api/images/{cal.calibrated_image_id}" if cal.calibrated_image_id else None,
        "detection_mode": cal.detection_mode,
        "card_detected": cal.card_detected,
        "card_corners": cal.card_corners,
        "patches_detected_count": cal.patches_detected_count,
        "patches_expected_count": cal.patches_expected_count,
        "observed_patches": cal.observed_patches,
        "mean_delta_e_before": cal.mean_delta_e_before,
        "mean_delta_e_after": cal.mean_delta_e_after,
        "max_delta_e_after": cal.max_delta_e_after,
        "calibration_quality": cal.calibration_quality,
        "illumination_summary": cal.illumination_summary,
        "correction_matrix": cal.correction_matrix,
        "warnings": cal.warnings or [],
        "created_at": cal.created_at.isoformat(),
    }


def serialize_region(reg: ReactionRegion) -> Dict[str, Any]:
    return {
        "id": reg.id,
        "source_image_id": reg.source_image_id,
        "roi_crop_image_id": reg.roi_crop_image_id,
        "roi_crop_url": f"/api/images/{reg.roi_crop_image_id}" if reg.roi_crop_image_id else None,
        "selection_mode": reg.selection_mode,
        "bbox": {"x": reg.bbox_x, "y": reg.bbox_y, "w": reg.bbox_w, "h": reg.bbox_h},
        "background_removed_ratio": reg.background_removed_ratio,
        "region_quality_status": reg.region_quality_status,
        "sampled_rgb": reg.sampled_rgb,
        "sampled_lab": reg.sampled_lab,
        "std_lab": reg.std_lab,
        "pixel_count_used": reg.pixel_count_used,
        "created_at": reg.created_at.isoformat(),
    }


def serialize_analysis(a: AnalysisResult) -> Dict[str, Any]:
    return {
        "id": a.id,
        "calibration_id": a.calibration_id,
        "region_id": a.region_id,
        "profile_version_id": a.profile_version_id,
        "algorithm_version": a.algorithm_version,
        "classifier_mode": a.classifier_mode,
        "outcome": a.outcome,
        "confidence_score": a.confidence_score,
        "uncertainty_score": a.uncertainty_score,
        "image_quality_status": a.image_quality_status,
        "calibration_status": a.calibration_status,
        "measured_lab": a.measured_lab,
        "measured_rgb": a.measured_rgb,
        "reference_comparisons": a.reference_comparisons or [],
        "decision_rationale": a.decision_rationale,
        "scientific_disclaimer": a.scientific_disclaimer,
        "is_latest": a.is_latest,
        "warnings": [
            {
                "id": w.id,
                "code": w.code,
                "severity": w.severity,
                "message": w.message,
                "remediation": w.remediation,
            }
            for w in a.warnings
        ],
        "created_at": a.created_at.isoformat(),
    }


def serialize_case(c: Case) -> Dict[str, Any]:
    return {
        "id": c.id,
        "case_number": c.case_number,
        "reference_number": c.reference_number,
        "officer_id": c.officer_id,
        "officer_operator_id": c.officer.operator_id if c.officer else None,
        "officer_name": c.officer.full_name if c.officer else None,
        "unit_name": c.unit.name if c.unit else None,
        "unit_code": c.unit.code if c.unit else None,
        "testing_date": c.testing_date.isoformat(),
        "testing_time": c.testing_time,
        "location_name": c.location_name,
        "location_source": c.location_source,
        "latitude": c.latitude,
        "longitude": c.longitude,
        "gps_accuracy_m": c.gps_accuracy_m,
        "gps_permission_status": c.gps_permission_status,
        "location_acquired_at": c.location_acquired_at.isoformat() if c.location_acquired_at else None,
        "notes": c.notes,
        "status": c.status,
        "is_demo_record": c.is_demo_record,
        "samples": [
            {
                "id": s.id,
                "sample_reference_id": s.sample_reference_id,
                "description": s.description,
                "physical_form": s.physical_form,
            }
            for s in c.samples
        ],
        "created_at": c.created_at.isoformat(),
    }


def serialize_test_summary(tr: TestRecord) -> Dict[str, Any]:
    current_manifest = next((m for m in tr.manifests if m.is_current), None)
    return {
        "id": tr.id,
        "evidence_id": tr.evidence_id,
        "case_id": tr.case_id,
        "case_number": tr.case.case_number if tr.case else None,
        "sample_reference_id": tr.sample.sample_reference_id if tr.sample else None,
        "officer_id": tr.officer_id,
        "officer_operator_id": tr.officer.operator_id if tr.officer else None,
        "officer_name": tr.officer.full_name if tr.officer else None,
        "unit_id": tr.unit_id,
        "unit_code": tr.unit.code if tr.unit else None,
        "unit_name": tr.unit.name if tr.unit else None,
        "testing_date": tr.case.testing_date.isoformat() if tr.case else tr.created_at.date().isoformat(),
        "location_name": tr.case.location_name if tr.case else "—",
        "location_source": tr.case.location_source if tr.case else "MANUAL_ANNOTATED",
        "kit_id": tr.kit_id,
        "kit_code": tr.kit.kit_code if tr.kit else None,
        "kit_name": tr.kit.name if tr.kit else None,
        "kit_batch_number": tr.kit_batch_number,
        "profile_version_label": tr.profile_version.version_label if tr.profile_version else None,
        "profile_validation_status": tr.profile_version.validation_status if tr.profile_version else "UNSPECIFIED",
        "workflow_step": tr.workflow_step,
        "status": tr.status,
        "review_status": tr.review_status,
        "sync_status": tr.sync_status,
        "machine_outcome": tr.machine_outcome,
        "human_reviewed_outcome": tr.human_reviewed_outcome,
        "is_signed": bool(current_manifest and current_manifest.signature),
        "integrity_status": "SIGNED" if (current_manifest and current_manifest.signature) else "UNSIGNED",
        "is_demo_record": tr.is_demo_record,
        "record_version": tr.record_version,
        "submitted_at": tr.submitted_at.isoformat() if tr.submitted_at else None,
        "created_at": tr.created_at.isoformat(),
    }


def serialize_test_detail(tr: TestRecord) -> Dict[str, Any]:
    data = serialize_test_summary(tr)
    latest_cal = sorted(tr.calibrations, key=lambda x: x.created_at, reverse=True)[0] if tr.calibrations else None
    latest_reg = sorted(tr.regions, key=lambda x: x.created_at, reverse=True)[0] if tr.regions else None
    latest_ana = sorted(tr.analysis_results, key=lambda x: x.created_at, reverse=True)[0] if tr.analysis_results else None
    current_manifest = next((m for m in tr.manifests if m.is_current), None)

    data.update({
        "case": serialize_case(tr.case) if tr.case else None,
        "kit_manufacturer": tr.kit_manufacturer,
        "kit_expiry_date": tr.kit_expiry_date.isoformat() if tr.kit_expiry_date else None,
        "officer_observations": tr.officer_observations,
        "officer_disagreed": tr.officer_disagreed,
        "client_captured_at": tr.client_captured_at.isoformat() if tr.client_captured_at else None,
        "server_received_at": tr.server_received_at.isoformat() if tr.server_received_at else None,
        "client_timezone": tr.client_timezone,
        "app_version": tr.app_version,
        "device_metadata": tr.device_metadata,
        "location_snapshot": tr.location_snapshot,
        "timestamp_disclaimer": (
            "Device clocks and GPS readings are client-supplied metadata and are not independently "
            "trusted proof of physical presence or exact time of capture."
        ),
        "images": [serialize_image(i) for i in sorted(tr.images, key=lambda x: x.created_at)],
        "latest_calibration": serialize_calibration(latest_cal) if latest_cal else None,
        "latest_region": serialize_region(latest_reg) if latest_reg else None,
        "latest_analysis": serialize_analysis(latest_ana) if latest_ana else None,
        "analysis_history": [serialize_analysis(a) for a in sorted(tr.analysis_results, key=lambda x: x.created_at, reverse=True)],
        "manifest": {
            "id": current_manifest.id,
            "evidence_id": current_manifest.evidence_id,
            "record_version": current_manifest.record_version,
            "payload_version": current_manifest.payload_version,
            "manifest_sha256": current_manifest.manifest_sha256,
            "image_sha256": current_manifest.image_sha256,
            "payload_json": current_manifest.payload_json,
            "signature": {
                "algorithm": current_manifest.signature.algorithm,
                "signing_key_id": current_manifest.signature.signing_key_id,
                "signature_b64": current_manifest.signature.signature_b64,
                "signed_at": current_manifest.signature.signed_at.isoformat(),
            } if current_manifest.signature else None,
            "created_at": current_manifest.created_at.isoformat(),
        } if current_manifest else None,
        "reviews": [
            {
                "id": r.id,
                "status": r.status,
                "decision": r.decision,
                "reviewed_outcome": r.reviewed_outcome,
                "comments": r.comments,
                "expert_annotations": r.expert_annotations or [],
                "reviewer_name": r.reviewer.full_name if r.reviewer else None,
                "reviewer_operator_id": r.reviewer.operator_id if r.reviewer else None,
                "assigned_at": r.assigned_at.isoformat(),
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            }
            for r in sorted(tr.reviews, key=lambda x: x.assigned_at, reverse=True)
        ],
    })
    return data


def resolve_storage_path(stored_path: str):
    """Resolve a relative or legacy absolute image storage path safely against BACKEND_ROOT."""
    from pathlib import Path
    from app.core.config import BACKEND_ROOT

    p = Path(stored_path)
    if p.is_absolute() and p.exists():
        return p
    return BACKEND_ROOT / stored_path.replace("\\", "/")


def save_image_bytes(
    storage_dir,
    test_record_id: str,
    role: str,
    data: bytes,
    ext: str = ".jpg",
) -> str:
    from pathlib import Path
    from app.core.config import BACKEND_ROOT

    target_dir = Path(storage_dir) / "images" / test_record_id
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    fname = f"{role.lower()}_{ts}{ext}"
    full_path = target_dir / fname
    full_path.write_bytes(data)
    try:
        return full_path.resolve().relative_to(BACKEND_ROOT.resolve()).as_posix()
    except ValueError:
        return f"storage/images/{test_record_id}/{fname}"
