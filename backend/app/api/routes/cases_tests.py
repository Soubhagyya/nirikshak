"""Cases, Field Tests, Image Capture, Calibration, ROI, Analysis, Submission & Offline Sync."""

import base64
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.api.helpers import (
    create_notification,
    notify_supervisors_and_reviewers,
    resolve_storage_path,
    save_image_bytes,
    serialize_analysis,
    serialize_calibration,
    serialize_case,
    serialize_image,
    serialize_region,
    serialize_test_detail,
    serialize_test_summary,
)
from app.core.config import settings
from app.core.database import get_db
from app.models import (
    AnalysisResult,
    AnalysisWarning,
    CapturedImage,
    Case,
    ImageCalibration,
    KitProfileVersion,
    ReactionRegion,
    ReviewRecord,
    Sample,
    SyncJob,
    TestRecord,
    TestingKit,
    User,
)
from app.permissions.deps import (
    ROLE_ADMIN,
    ROLE_FIELD_OFFICER,
    ROLE_FORENSIC_REVIEWER,
    ROLE_SUPERVISOR,
    can_access_test_record,
    get_current_user,
)
from app.services.audit.service import append_audit_event
from app.services.calibration.service import calibrate_image
from app.services.classification.service import (
    classify_reaction,
    extract_roi_color_features,
    suggest_reaction_roi,
)
from app.services.cryptography.service import sha256_bytes
from app.services.evidence.service import build_and_sign_manifest
from app.services.image_processing.quality import assess_image_quality
from app.services.image_processing.synthetic_fixtures import SUPPORTED_SCENARIOS, generate_synthetic_test_image

router = APIRouter(tags=["Cases & Field Tests"])


def _gen_case_number() -> str:
    now = datetime.now(timezone.utc)
    return f"NCB-CS-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _gen_evidence_id() -> str:
    now = datetime.now(timezone.utc)
    return f"EVD-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"


def _decode_image_bytes(raw_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(status_code=400, detail="Uploaded file could not be decoded as a valid image.")
    return img


def _encode_png(bgr: np.ndarray) -> bytes:
    ok, enc = cv2.imencode(".png", bgr)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode derived image.")
    return enc.tobytes()


def _profile_version_to_dict(pv: Optional[KitProfileVersion]) -> Optional[Dict[str, Any]]:
    if not pv:
        return None
    return {
        "id": pv.id,
        "profile_code": pv.profile.profile_code,
        "profile_name": pv.profile.name,
        "version_label": pv.version_label,
        "validation_status": pv.validation_status,
        "approval_status": pv.approval_status,
        "classification_parameters": pv.classification_parameters or {},
        "calibration_requirements": pv.calibration_requirements or {},
        "supported_outcomes": pv.supported_outcomes or [],
        "reference_patches": [
            {
                "patch_index": p.patch_index,
                "patch_code": p.patch_code,
                "label": p.label,
                "role": p.role,
                "expected_r": p.expected_r,
                "expected_g": p.expected_g,
                "expected_b": p.expected_b,
                "expected_l": p.expected_l,
                "expected_a": p.expected_a,
                "expected_b_lab": p.expected_b_lab,
                "delta_e_tolerance": p.delta_e_tolerance,
            }
            for p in pv.reference_patches
        ],
    }


def _resolve_profile_version_for_kit(db: Session, kit: TestingKit, requested_pv_id: Optional[str]) -> Optional[KitProfileVersion]:
    if requested_pv_id:
        pv = db.query(KitProfileVersion).filter(KitProfileVersion.id == requested_pv_id).first()
        if not pv or pv.profile.kit_id != kit.id:
            raise HTTPException(
                status_code=400,
                detail="Selected profile version does not belong to the chosen testing kit. Cross-kit profile use is blocked.",
            )
        return pv
    for prof in kit.profiles:
        if prof.active_version_id:
            pv = db.query(KitProfileVersion).filter(KitProfileVersion.id == prof.active_version_id).first()
            if pv:
                return pv
        if prof.versions:
            return prof.versions[0]
    return None


class CaseCreateRequest(BaseModel):
    reference_number: Optional[str] = None
    testing_date: Optional[date] = None
    testing_time: Optional[str] = None
    location_name: str = Field(..., min_length=2, max_length=220)
    location_source: str = "MANUAL_ANNOTATED"  # GPS | MANUAL_ANNOTATED
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    gps_accuracy_m: Optional[float] = Field(None, ge=0)
    gps_permission_status: Optional[str] = None
    location_acquired_at: Optional[datetime] = None
    sample_reference_id: str = Field(..., min_length=2, max_length=80)
    sample_description: Optional[str] = None
    physical_form: Optional[str] = None
    notes: Optional[str] = None


class TestCreateRequest(BaseModel):
    case_id: str
    kit_id: str
    profile_version_id: Optional[str] = None
    kit_batch_number: Optional[str] = None
    kit_manufacturer: Optional[str] = None
    kit_expiry_date: Optional[date] = None
    client_idempotency_key: Optional[str] = None
    client_captured_at: Optional[datetime] = None
    client_timezone: Optional[str] = None
    app_version: Optional[str] = None
    device_metadata: Optional[Dict[str, Any]] = None
    location_snapshot: Optional[Dict[str, Any]] = None


class CalibrationRequest(BaseModel):
    manual_corners: Optional[List[List[float]]] = None  # 4 [[x,y],...] normalized 0..1


class ROIBox(BaseModel):
    x: float = Field(..., ge=0.0, le=0.98)
    y: float = Field(..., ge=0.0, le=0.98)
    w: float = Field(..., gt=0.02, le=1.0)
    h: float = Field(..., gt=0.02, le=1.0)


class AnalyseRequest(BaseModel):
    bbox: Optional[ROIBox] = None
    selection_mode: str = "AUTO"
    manual_corners: Optional[List[List[float]]] = None


class SubmitTestRequest(BaseModel):
    officer_observations: Optional[str] = None
    officer_disagreed: bool = False
    request_manual_review: bool = False
    save_as_draft: bool = False


class SyncPayloadRequest(BaseModel):
    client_idempotency_key: str
    case_data: CaseCreateRequest
    kit_id: str
    kit_batch_number: Optional[str] = None
    kit_manufacturer: Optional[str] = None
    kit_expiry_date: Optional[date] = None
    image_base64: Optional[str] = None
    image_mime_type: Optional[str] = "image/jpeg"
    image_filename: Optional[str] = "offline_capture.jpg"
    client_captured_at: Optional[datetime] = None
    client_timezone: Optional[str] = None
    officer_observations: Optional[str] = None
    request_manual_review: bool = False
    auto_analyse_and_submit: bool = True
    device_metadata: Optional[Dict[str, Any]] = None


@router.get("/fixtures/{scenario}")
def get_synthetic_fixture(scenario: str):
    """Return a clearly watermarked synthetic colorimetric demo photograph (JPEG)."""
    allowed = set(SUPPORTED_SCENARIOS)
    if scenario not in allowed:
        raise HTTPException(status_code=404, detail=f"Unknown scenario. Choose from: {sorted(allowed)}")
    data = generate_synthetic_test_image(scenario=scenario, seed=26231)
    return Response(content=data, media_type="image/jpeg")


@router.post("/cases", status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    # Never fabricate GPS coordinates: if lat/lon omitted, force MANUAL_ANNOTATED
    loc_source = payload.location_source
    if payload.latitude is None or payload.longitude is None:
        loc_source = "MANUAL_ANNOTATED"

    c = Case(
        case_number=_gen_case_number(),
        reference_number=payload.reference_number,
        officer_id=current_user.id,
        unit_id=current_user.unit_id,
        testing_date=payload.testing_date or now.date(),
        testing_time=payload.testing_time or now.strftime("%H:%M"),
        location_name=payload.location_name.strip(),
        location_source=loc_source,
        latitude=payload.latitude,
        longitude=payload.longitude,
        gps_accuracy_m=payload.gps_accuracy_m,
        gps_permission_status=payload.gps_permission_status,
        location_acquired_at=payload.location_acquired_at,
        notes=payload.notes,
        is_demo_record=settings.DEMO_MODE,
    )
    db.add(c)
    db.flush()

    sample = Sample(
        case_id=c.id,
        sample_reference_id=payload.sample_reference_id.strip(),
        description=payload.sample_description,
        physical_form=payload.physical_form,
    )
    db.add(sample)
    append_audit_event(
        db,
        action="CASE_CREATED",
        resource_type="CASE",
        resource_id=c.case_number,
        actor=current_user,
        ip_address=request.client.host if request.client else None,
        details={"location_source": loc_source, "sample_reference_id": sample.sample_reference_id},
        commit=True,
    )
    db.refresh(c)
    return serialize_case(c)


@router.get("/cases")
def list_cases(
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Case)
    if current_user.role.code == ROLE_FIELD_OFFICER:
        q = q.filter(Case.officer_id == current_user.id)
    elif current_user.role.code == ROLE_SUPERVISOR and current_user.unit_id:
        q = q.filter(or_(Case.unit_id == current_user.unit_id, Case.officer_id == current_user.id))

    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(Case.case_number.ilike(like), Case.location_name.ilike(like), Case.reference_number.ilike(like)))

    total = q.count()
    items = q.order_by(desc(Case.created_at)).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [serialize_case(c) for c in items]}


@router.get("/cases/{case_id}")
def get_case(case_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Case).filter(or_(Case.id == case_id, Case.case_number == case_id)).first()
    if not c:
        raise HTTPException(status_code=404, detail="Case not found.")
    if current_user.role.code == ROLE_FIELD_OFFICER and c.officer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to this case.")
    return serialize_case(c)


@router.patch("/cases/{case_id}")
def update_case(
    case_id: str,
    payload: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.query(Case).filter(or_(Case.id == case_id, Case.case_number == case_id)).first()
    if not c:
        raise HTTPException(status_code=404, detail="Case not found.")
    if current_user.role.code == ROLE_FIELD_OFFICER and c.officer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")
    allowed_fields = {"reference_number", "notes", "location_name"}
    changed = {}
    for k in allowed_fields:
        if k in payload and payload[k] is not None:
            setattr(c, k, payload[k])
            changed[k] = payload[k]
    append_audit_event(
        db, action="CASE_UPDATED", resource_type="CASE", resource_id=c.case_number, actor=current_user,
        details=changed, commit=True,
    )
    db.refresh(c)
    return serialize_case(c)


@router.post("/tests", status_code=status.HTTP_201_CREATED)
def create_test(
    payload: TestCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.client_idempotency_key:
        existing = db.query(TestRecord).filter(
            TestRecord.client_idempotency_key == payload.client_idempotency_key
        ).first()
        if existing:
            return serialize_test_detail(existing)

    case = db.query(Case).filter(or_(Case.id == payload.case_id, Case.case_number == payload.case_id)).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    if current_user.role.code == ROLE_FIELD_OFFICER and case.officer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot attach test to another officer's case.")

    kit = db.query(TestingKit).filter(TestingKit.id == payload.kit_id, TestingKit.is_deleted.is_(False)).first()
    if not kit:
        raise HTTPException(status_code=404, detail="Testing kit not found.")

    pv = _resolve_profile_version_for_kit(db, kit, payload.profile_version_id)
    sample = case.samples[0] if case.samples else None

    loc_snap = payload.location_snapshot or {
        "location_name": case.location_name,
        "location_source": case.location_source,
        "latitude": case.latitude,
        "longitude": case.longitude,
        "accuracy_m": case.gps_accuracy_m,
        "gps_permission_status": case.gps_permission_status,
        "acquired_at": case.location_acquired_at.isoformat() if case.location_acquired_at else None,
    }

    tr = TestRecord(
        evidence_id=_gen_evidence_id(),
        client_idempotency_key=payload.client_idempotency_key,
        case_id=case.id,
        sample_id=sample.id if sample else None,
        officer_id=current_user.id,
        unit_id=current_user.unit_id,
        kit_id=kit.id,
        kit_batch_number=payload.kit_batch_number or kit.default_batch_number,
        kit_manufacturer=payload.kit_manufacturer or kit.manufacturer,
        kit_expiry_date=payload.kit_expiry_date,
        profile_version_id=pv.id if pv else None,
        workflow_step=2,
        status="DRAFT",
        review_status="NOT_SUBMITTED",
        sync_status="SYNCED",
        client_captured_at=payload.client_captured_at,
        client_timezone=payload.client_timezone,
        app_version=payload.app_version or settings.APP_VERSION,
        device_metadata=payload.device_metadata,
        location_snapshot=loc_snap,
        is_demo_record=settings.DEMO_MODE or kit.is_demo_kit,
    )
    db.add(tr)
    db.flush()
    append_audit_event(
        db,
        action="TEST_RECORD_CREATED",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
        actor=current_user,
        ip_address=request.client.host if request.client else None,
        details={
            "case_number": case.case_number,
            "kit_code": kit.kit_code,
            "profile_version": pv.version_label if pv else None,
        },
        commit=True,
    )
    db.refresh(tr)
    return serialize_test_detail(tr)


@router.get("/tests")
def list_tests(
    search: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    review_status: Optional[str] = Query(None),
    unit_id: Optional[str] = Query(None),
    kit_id: Optional[str] = Query(None),
    officer_id: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    mine_only: bool = Query(False),
    status_filter: Optional[str] = Query(None, alias="status"),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(TestRecord).join(Case, TestRecord.case_id == Case.id)

    if mine_only or current_user.role.code == ROLE_FIELD_OFFICER:
        q = q.filter(TestRecord.officer_id == current_user.id)
    elif current_user.role.code == ROLE_SUPERVISOR and current_user.unit_id and not unit_id:
        q = q.filter(or_(TestRecord.unit_id == current_user.unit_id, TestRecord.officer_id == current_user.id))

    if unit_id:
        q = q.filter(TestRecord.unit_id == unit_id)
    if kit_id:
        q = q.filter(TestRecord.kit_id == kit_id)
    if officer_id:
        q = q.filter(TestRecord.officer_id == officer_id)
    if outcome:
        q = q.filter(TestRecord.machine_outcome == outcome)
    if review_status:
        q = q.filter(TestRecord.review_status == review_status)
    if status_filter:
        q = q.filter(TestRecord.status == status_filter)
    if date_from:
        q = q.filter(Case.testing_date >= date_from)
    if date_to:
        q = q.filter(Case.testing_date <= date_to)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                TestRecord.evidence_id.ilike(like),
                Case.case_number.ilike(like),
                Case.location_name.ilike(like),
                TestRecord.kit_batch_number.ilike(like),
                TestRecord.machine_outcome.ilike(like),
            )
        )

    sort_map = {
        "created_at": TestRecord.created_at,
        "evidence_id": TestRecord.evidence_id,
        "machine_outcome": TestRecord.machine_outcome,
        "review_status": TestRecord.review_status,
        "testing_date": Case.testing_date,
    }
    col = sort_map.get(sort_by, TestRecord.created_at)
    q = q.order_by(col.asc() if sort_dir.lower() == "asc" else desc(col))

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [serialize_test_summary(tr) for tr in items],
    }


@router.get("/tests/{test_id}")
def get_test(test_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tr = db.query(TestRecord).filter(or_(TestRecord.id == test_id, TestRecord.evidence_id == test_id)).first()
    if not tr:
        raise HTTPException(status_code=404, detail="Test record not found.")
    if not can_access_test_record(current_user, tr):
        raise HTTPException(status_code=403, detail="You are not authorised to view this test record.")
    return serialize_test_detail(tr)


@router.post("/tests/{test_id}/capture")
async def capture_image(
    test_id: str,
    request: Request,
    file: UploadFile = File(...),
    capture_source: str = Form("CAMERA"),
    client_captured_at: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.query(TestRecord).filter(or_(TestRecord.id == test_id, TestRecord.evidence_id == test_id)).first()
    if not tr:
        raise HTTPException(status_code=404, detail="Test record not found.")
    if tr.officer_id != current_user.id and current_user.role.code != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Only the assigned officer can upload capture images.")
    if tr.status == "SUBMITTED":
        raise HTTPException(status_code=409, detail="Submitted evidence records cannot have their original image overwritten.")

    mime = (file.content_type or "application/octet-stream").lower()
    if mime not in settings.allowed_mime_set:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{mime}'. Allowed: {sorted(settings.allowed_mime_set)}",
        )

    raw_bytes = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(raw_bytes) == 0 or len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Image size must be between 1 byte and {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    bgr = _decode_image_bytes(raw_bytes)
    h, w = bgr.shape[:2]

    # Immediately compute SHA-256 of the exact original unmodified image bytes!
    img_hash = sha256_bytes(raw_bytes)
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(mime, ".jpg")
    saved_path = save_image_bytes(settings.storage_path, tr.id, "ORIGINAL", raw_bytes, ext=ext)

    quality = assess_image_quality(bgr)
    cap_dt = datetime.now(timezone.utc)
    if client_captured_at:
        try:
            cap_dt = datetime.fromisoformat(client_captured_at.replace("Z", "+00:00"))
        except Exception:
            pass

    img_rec = CapturedImage(
        test_record_id=tr.id,
        image_role="ORIGINAL",
        storage_path=saved_path,
        original_filename=file.filename,
        mime_type=mime,
        file_size_bytes=len(raw_bytes),
        width_px=w,
        height_px=h,
        sha256_hash=img_hash,
        capture_source=capture_source.upper() if capture_source.upper() in {"CAMERA", "GALLERY", "SYNTHETIC_DEMO"} else "CAMERA",
        is_immutable=True,
        quality_score=quality["quality_score"],
        quality_status=quality["status"],
        quality_report=quality,
        captured_at=cap_dt,
    )
    db.add(img_rec)
    tr.client_captured_at = cap_dt
    tr.workflow_step = max(tr.workflow_step, 3)

    append_audit_event(
        db,
        action="IMAGE_CAPTURED",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
        actor=current_user,
        ip_address=request.client.host if request.client else None,
        details={
            "image_sha256": img_hash,
            "file_size_bytes": len(raw_bytes),
            "resolution": f"{w}x{h}",
            "quality_status": quality["status"],
            "quality_score": quality["quality_score"],
            "capture_source": img_rec.capture_source,
        },
        commit=True,
    )
    db.refresh(img_rec)
    return {"image": serialize_image(img_rec), "quality": quality}


@router.post("/tests/{test_id}/calibrate")
def run_calibration(
    test_id: str,
    payload: CalibrationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.query(TestRecord).filter(or_(TestRecord.id == test_id, TestRecord.evidence_id == test_id)).first()
    if not tr:
        raise HTTPException(status_code=404, detail="Test record not found.")
    if not can_access_test_record(current_user, tr):
        raise HTTPException(status_code=403, detail="Access denied.")

    originals = [i for i in tr.images if i.image_role == "ORIGINAL"]
    if not originals:
        raise HTTPException(status_code=400, detail="Capture an original image before running calibration.")
    orig = sorted(originals, key=lambda x: x.created_at, reverse=True)[0]
    bgr = _decode_image_bytes(resolve_storage_path(orig.storage_path).read_bytes())

    pv_dict = _profile_version_to_dict(tr.profile_version)
    ref_patches = pv_dict["reference_patches"] if pv_dict else []

    cal_res = calibrate_image(bgr, ref_patches, manual_corners=payload.manual_corners)

    cal_img_id = None
    if cal_res.get("calibrated_bgr") is not None:
        cal_png = _encode_png(cal_res["calibrated_bgr"])
        cal_path = save_image_bytes(settings.storage_path, tr.id, "CALIBRATED", cal_png, ext=".png")
        ch, cw = cal_res["calibrated_bgr"].shape[:2]
        cal_img = CapturedImage(
            test_record_id=tr.id,
            image_role="CALIBRATED",
            storage_path=cal_path,
            original_filename=f"calibrated_{tr.evidence_id}.png",
            mime_type="image/png",
            file_size_bytes=len(cal_png),
            width_px=cw,
            height_px=ch,
            sha256_hash=sha256_bytes(cal_png),
            capture_source="DERIVED_CALIBRATION",
            is_immutable=False,
        )
        db.add(cal_img)
        db.flush()
        cal_img_id = cal_img.id

    cal_rec = ImageCalibration(
        test_record_id=tr.id,
        original_image_id=orig.id,
        calibrated_image_id=cal_img_id,
        detection_mode=cal_res["detection_mode"],
        card_detected=cal_res["card_detected"],
        card_corners=cal_res["card_corners"],
        patches_detected_count=cal_res["patches_detected_count"],
        patches_expected_count=cal_res["patches_expected_count"],
        observed_patches=cal_res["observed_patches"],
        mean_delta_e_before=cal_res["mean_delta_e_before"],
        mean_delta_e_after=cal_res["mean_delta_e_after"],
        max_delta_e_after=cal_res["max_delta_e_after"],
        calibration_quality=cal_res["calibration_quality"],
        illumination_summary=cal_res["illumination_summary"],
        correction_matrix=cal_res["correction_matrix"],
        warnings=cal_res["warnings"],
    )
    db.add(cal_rec)
    tr.workflow_step = max(tr.workflow_step, 4)

    # Also compute a suggested ROI bbox on the calibrated (or original) image
    roi_src = cal_res["calibrated_bgr"] if cal_res.get("calibrated_bgr") is not None else bgr
    suggested_roi = suggest_reaction_roi(roi_src, cal_res.get("card_corners"))

    append_audit_event(
        db,
        action="CALIBRATION_COMPLETED",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
        actor=current_user,
        details={
            "calibration_quality": cal_rec.calibration_quality,
            "detection_mode": cal_rec.detection_mode,
            "mean_delta_e_before": cal_rec.mean_delta_e_before,
            "mean_delta_e_after": cal_rec.mean_delta_e_after,
        },
        commit=True,
    )
    db.refresh(cal_rec)
    return {"calibration": serialize_calibration(cal_rec), "suggested_roi": suggested_roi}


@router.post("/tests/{test_id}/analyse")
def analyse_test(
    test_id: str,
    payload: AnalyseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.query(TestRecord).filter(or_(TestRecord.id == test_id, TestRecord.evidence_id == test_id)).first()
    if not tr:
        raise HTTPException(status_code=404, detail="Test record not found.")
    if not can_access_test_record(current_user, tr):
        raise HTTPException(status_code=403, detail="Access denied.")

    originals = [i for i in tr.images if i.image_role == "ORIGINAL"]
    if not originals:
        raise HTTPException(status_code=400, detail="Capture an original image before analysis.")
    orig = sorted(originals, key=lambda x: x.created_at, reverse=True)[0]
    orig_bgr = _decode_image_bytes(resolve_storage_path(orig.storage_path).read_bytes())

    # Ensure we have a quality report
    quality_report = orig.quality_report or assess_image_quality(orig_bgr)

    # Reuse latest calibration unless new manual corners supplied
    latest_cal = sorted(tr.calibrations, key=lambda x: x.created_at, reverse=True)[0] if tr.calibrations else None
    pv_dict = _profile_version_to_dict(tr.profile_version)

    if latest_cal and not payload.manual_corners:
        cal_dict = serialize_calibration(latest_cal)
        if latest_cal.calibrated_image_id:
            cal_img_rec = db.query(CapturedImage).filter(CapturedImage.id == latest_cal.calibrated_image_id).first()
            working_bgr = _decode_image_bytes(resolve_storage_path(cal_img_rec.storage_path).read_bytes()) if cal_img_rec else orig_bgr
            source_img_id = cal_img_rec.id if cal_img_rec else orig.id
        else:
            working_bgr = orig_bgr
            source_img_id = orig.id
    else:
        ref_patches = pv_dict["reference_patches"] if pv_dict else []
        cal_res = calibrate_image(orig_bgr, ref_patches, manual_corners=payload.manual_corners)
        cal_img_id = None
        if cal_res.get("calibrated_bgr") is not None:
            cal_png = _encode_png(cal_res["calibrated_bgr"])
            cal_path = save_image_bytes(settings.storage_path, tr.id, "CALIBRATED", cal_png, ext=".png")
            ch, cw = cal_res["calibrated_bgr"].shape[:2]
            cal_img = CapturedImage(
                test_record_id=tr.id,
                image_role="CALIBRATED",
                storage_path=cal_path,
                original_filename=f"calibrated_{tr.evidence_id}.png",
                mime_type="image/png",
                file_size_bytes=len(cal_png),
                width_px=cw,
                height_px=ch,
                sha256_hash=sha256_bytes(cal_png),
                capture_source="DERIVED_CALIBRATION",
                is_immutable=False,
            )
            db.add(cal_img)
            db.flush()
            cal_img_id = cal_img.id
            working_bgr = cal_res["calibrated_bgr"]
            source_img_id = cal_img.id
        else:
            working_bgr = orig_bgr
            source_img_id = orig.id

        latest_cal = ImageCalibration(
            test_record_id=tr.id,
            original_image_id=orig.id,
            calibrated_image_id=cal_img_id,
            detection_mode=cal_res["detection_mode"],
            card_detected=cal_res["card_detected"],
            card_corners=cal_res["card_corners"],
            patches_detected_count=cal_res["patches_detected_count"],
            patches_expected_count=cal_res["patches_expected_count"],
            observed_patches=cal_res["observed_patches"],
            mean_delta_e_before=cal_res["mean_delta_e_before"],
            mean_delta_e_after=cal_res["mean_delta_e_after"],
            max_delta_e_after=cal_res["max_delta_e_after"],
            calibration_quality=cal_res["calibration_quality"],
            illumination_summary=cal_res["illumination_summary"],
            correction_matrix=cal_res["correction_matrix"],
            warnings=cal_res["warnings"],
        )
        db.add(latest_cal)
        db.flush()
        cal_dict = serialize_calibration(latest_cal)

    # ROI extraction
    if payload.bbox:
        bbox = payload.bbox.model_dump()
        sel_mode = payload.selection_mode.upper() if payload.selection_mode.upper() in {"AUTO", "MANUAL"} else "MANUAL"
    else:
        bbox = suggest_reaction_roi(working_bgr, latest_cal.card_corners if latest_cal else None)
        sel_mode = "AUTO"

    roi_feats = extract_roi_color_features(working_bgr, bbox)
    crop_png = _encode_png(roi_feats["crop_bgr"])
    crop_path = save_image_bytes(settings.storage_path, tr.id, "ROI_CROP", crop_png, ext=".png")
    rh, rw = roi_feats["crop_bgr"].shape[:2]
    crop_img = CapturedImage(
        test_record_id=tr.id,
        image_role="ROI_CROP",
        storage_path=crop_path,
        original_filename=f"roi_{tr.evidence_id}.png",
        mime_type="image/png",
        file_size_bytes=len(crop_png),
        width_px=rw,
        height_px=rh,
        sha256_hash=sha256_bytes(crop_png),
        capture_source="DERIVED_ROI",
        is_immutable=False,
    )
    db.add(crop_img)
    db.flush()

    reg_rec = ReactionRegion(
        test_record_id=tr.id,
        source_image_id=source_img_id,
        roi_crop_image_id=crop_img.id,
        selection_mode=sel_mode,
        bbox_x=bbox["x"],
        bbox_y=bbox["y"],
        bbox_w=bbox["w"],
        bbox_h=bbox["h"],
        background_removed_ratio=roi_feats["background_removed_ratio"],
        region_quality_status=roi_feats["region_quality_status"],
        sampled_rgb=roi_feats["sampled_rgb"],
        sampled_lab=roi_feats["sampled_lab"],
        std_lab=roi_feats["std_lab"],
        pixel_count_used=roi_feats["pixel_count_used"],
    )
    db.add(reg_rec)
    db.flush()

    # Classify using modular perceptual colorimetric engine
    cls_res = classify_reaction(
        measured_lab=roi_feats["sampled_lab"],
        measured_rgb=roi_feats["sampled_rgb"],
        quality_report=quality_report,
        calibration_report=cal_dict,
        region_report=roi_feats,
        profile_version_info=pv_dict,
    )

    # Mark previous analyses as historical (never overwrite)
    for prev in tr.analysis_results:
        prev.is_latest = False

    ana_rec = AnalysisResult(
        test_record_id=tr.id,
        calibration_id=latest_cal.id if latest_cal else None,
        region_id=reg_rec.id,
        profile_version_id=tr.profile_version_id,
        algorithm_version=cls_res["algorithm_version"],
        classifier_mode=cls_res["classifier_mode"],
        outcome=cls_res["outcome"],
        confidence_score=cls_res["confidence_score"],
        uncertainty_score=cls_res["uncertainty_score"],
        image_quality_status=cls_res["image_quality_status"],
        calibration_status=cls_res["calibration_status"],
        measured_lab=cls_res["measured_lab"],
        measured_rgb=cls_res["measured_rgb"],
        reference_comparisons=cls_res["reference_comparisons"],
        decision_rationale=cls_res["decision_rationale"],
        scientific_disclaimer=cls_res["scientific_disclaimer"],
        is_latest=True,
    )
    db.add(ana_rec)
    db.flush()

    for w in cls_res["warnings"]:
        db.add(AnalysisWarning(
            analysis_result_id=ana_rec.id,
            code=w["code"],
            severity=w["severity"],
            message=w["message"],
            remediation=w.get("remediation"),
        ))

    tr.machine_outcome = ana_rec.outcome
    tr.workflow_step = max(tr.workflow_step, 6)
    if tr.status == "DRAFT":
        tr.status = "ANALYSED"

    append_audit_event(
        db,
        action="ANALYSIS_EXECUTED",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
        actor=current_user,
        details={
            "outcome": ana_rec.outcome,
            "classifier_mode": ana_rec.classifier_mode,
            "confidence_score": ana_rec.confidence_score,
            "calibration_status": ana_rec.calibration_status,
            "image_quality_status": ana_rec.image_quality_status,
        },
        commit=True,
    )
    db.refresh(ana_rec)
    return {
        "calibration": serialize_calibration(latest_cal),
        "region": serialize_region(reg_rec),
        "analysis": serialize_analysis(ana_rec),
    }


@router.post("/tests/{test_id}/submit")
def submit_test(
    test_id: str,
    payload: SubmitTestRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.query(TestRecord).filter(or_(TestRecord.id == test_id, TestRecord.evidence_id == test_id)).first()
    if not tr:
        raise HTTPException(status_code=404, detail="Test record not found.")
    if tr.officer_id != current_user.id and current_user.role.code != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Only the assigned officer can submit this record.")

    tr.officer_observations = payload.officer_observations
    tr.officer_disagreed = payload.officer_disagreed
    tr.workflow_step = 7

    if payload.save_as_draft:
        tr.status = "DRAFT"
        db.commit()
        return serialize_test_detail(tr)

    originals = [i for i in tr.images if i.image_role == "ORIGINAL"]
    if not originals:
        raise HTTPException(status_code=400, detail="An original captured image is required before submitting evidence.")

    now = datetime.now(timezone.utc)
    tr.status = "SUBMITTED"
    tr.submitted_at = now

    needs_review = (
        payload.request_manual_review
        or payload.officer_disagreed
        or tr.machine_outcome in {"INCONCLUSIVE", "MANUAL REVIEW REQUIRED", "INVALID IMAGE", "POSITIVE", None}
    )
    tr.review_status = "PENDING_REVIEW" if needs_review else "SUBMITTED"

    manifest = build_and_sign_manifest(
        db, tr, actor=current_user, ip_address=request.client.host if request.client else None
    )

    if needs_review:
        existing_open = [r for r in tr.reviews if r.status in {"SUBMITTED", "PENDING_REVIEW", "UNDER_REVIEW"}]
        if not existing_open:
            db.add(ReviewRecord(test_record_id=tr.id, status="PENDING_REVIEW"))

    append_audit_event(
        db,
        action="TEST_SUBMITTED",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
        actor=current_user,
        ip_address=request.client.host if request.client else None,
        details={
            "machine_outcome": tr.machine_outcome,
            "officer_disagreed": tr.officer_disagreed,
            "review_status": tr.review_status,
            "manifest_sha256": manifest.manifest_sha256,
        },
    )

    notify_supervisors_and_reviewers(
        db,
        unit_id=tr.unit_id,
        event_type="MANUAL_REVIEW_REQUESTED" if payload.request_manual_review else "NEW_TEST_SUBMITTED",
        severity="WARNING" if tr.machine_outcome in {"INCONCLUSIVE", "MANUAL REVIEW REQUIRED", "POSITIVE"} else "INFO",
        title=f"New test submitted: {tr.evidence_id}",
        message=(
            f"Officer {current_user.operator_id} submitted case {tr.case.case_number} "
            f"with presumptive outcome: {tr.machine_outcome or 'UNANALYSED'}."
        ),
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
    )
    create_notification(
        db,
        current_user.id,
        event_type="EVIDENCE_UPLOADED",
        severity="SUCCESS",
        title=f"Evidence signed: {tr.evidence_id}",
        message=f"Canonical evidence manifest signed with Ed25519 key {manifest.signature.signing_key_id}.",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
    )

    db.commit()
    db.refresh(tr)
    return serialize_test_detail(tr)


@router.post("/sync/upload")
def sync_offline_record(
    payload: SyncPayloadRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Idempotent offline-to-server synchronization endpoint.

    Prevents duplicate evidence records using client_idempotency_key.
    Signs the manifest ONLY after the server receives and verifies the image bytes.
    """
    existing_job = db.query(SyncJob).filter(SyncJob.client_idempotency_key == payload.client_idempotency_key).first()
    if existing_job and existing_job.status == "COMPLETED" and existing_job.test_record_id:
        tr = db.query(TestRecord).filter(TestRecord.id == existing_job.test_record_id).first()
        if tr:
            return {
                "sync_status": "ALREADY_SYNCED",
                "deduplicated": True,
                "sync_job_id": existing_job.id,
                "test": serialize_test_detail(tr),
            }

    job = existing_job or SyncJob(
        client_idempotency_key=payload.client_idempotency_key,
        user_id=current_user.id,
        status="SYNCING",
        attempts=1,
        payload_summary={"location": payload.case_data.location_name, "kit_id": payload.kit_id},
    )
    if existing_job:
        job.attempts += 1
        job.status = "SYNCING"
    db.add(job)
    db.flush()

    try:
        case = create_case(payload.case_data, request, current_user, db)
        test_req = TestCreateRequest(
            case_id=case["id"],
            kit_id=payload.kit_id,
            kit_batch_number=payload.kit_batch_number,
            kit_manufacturer=payload.kit_manufacturer,
            kit_expiry_date=payload.kit_expiry_date,
            client_idempotency_key=payload.client_idempotency_key,
            client_captured_at=payload.client_captured_at,
            client_timezone=payload.client_timezone,
            device_metadata=payload.device_metadata,
        )
        tr_dict = create_test(test_req, request, current_user, db)
        tr = db.query(TestRecord).filter(TestRecord.id == tr_dict["id"]).first()

        if payload.image_base64:
            raw_b64 = payload.image_base64.split(",")[-1]
            img_bytes = base64.b64decode(raw_b64)
            bgr = _decode_image_bytes(img_bytes)
            h, w = bgr.shape[:2]
            mime = payload.image_mime_type or "image/jpeg"
            ext = ".png" if "png" in mime else ".jpg"
            saved_path = save_image_bytes(settings.storage_path, tr.id, "ORIGINAL", img_bytes, ext=ext)
            quality = assess_image_quality(bgr)
            db.add(CapturedImage(
                test_record_id=tr.id,
                image_role="ORIGINAL",
                storage_path=saved_path,
                original_filename=payload.image_filename or "offline_capture.jpg",
                mime_type=mime,
                file_size_bytes=len(img_bytes),
                width_px=w,
                height_px=h,
                sha256_hash=sha256_bytes(img_bytes),
                capture_source="CAMERA",
                is_immutable=True,
                quality_score=quality["quality_score"],
                quality_status=quality["status"],
                quality_report=quality,
                captured_at=payload.client_captured_at or datetime.now(timezone.utc),
            ))
            db.flush()
            db.refresh(tr)

            if payload.auto_analyse_and_submit:
                analyse_test(tr.id, AnalyseRequest(), current_user, db)
                submit_test(
                    tr.id,
                    SubmitTestRequest(
                        officer_observations=payload.officer_observations,
                        request_manual_review=payload.request_manual_review,
                    ),
                    request,
                    current_user,
                    db,
                )

        tr.sync_status = "SYNCED"
        job.test_record_id = tr.id
        job.status = "COMPLETED"
        job.completed_at = datetime.now(timezone.utc)
        job.error_message = None

        create_notification(
            db,
            current_user.id,
            event_type="SYNC_COMPLETED",
            severity="SUCCESS",
            title=f"Offline record synced: {tr.evidence_id}",
            message="Record uploaded, analyzed, and signed by the central evidence server.",
            resource_type="EVIDENCE",
            resource_id=tr.evidence_id,
        )
        append_audit_event(
            db,
            action="OFFLINE_RECORD_SYNCED",
            resource_type="EVIDENCE",
            resource_id=tr.evidence_id,
            actor=current_user,
            details={"idempotency_key": payload.client_idempotency_key, "attempts": job.attempts},
            commit=True,
        )
        db.refresh(tr)
        return {
            "sync_status": "SYNC_COMPLETED",
            "deduplicated": False,
            "sync_job_id": job.id,
            "test": serialize_test_detail(tr),
        }
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=500, detail=f"Offline sync failed: {str(exc)[:200]}")


@router.get("/images/{image_id}")
def serve_image(
    image_id: str,
    token: Optional[str] = Query(None, description="Optional short-lived bearer token for <img> tags"),
    db: Session = Depends(get_db),
    request: Request = None,
):
    """Serve stored evidence images with strict access control."""
    from app.core.security import decode_access_token

    raw_token = None
    auth_header = request.headers.get("authorization") if request else None
    if auth_header and auth_header.lower().startswith("bearer "):
        raw_token = auth_header.split(" ", 1)[1].strip()
    elif token:
        raw_token = token

    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required to view evidence image.")
    try:
        payload = decode_access_token(raw_token)
        user = db.query(User).filter(User.id == payload.get("sub"), User.is_deleted.is_(False)).first()
        if not user or user.status != "ACTIVE":
            raise HTTPException(status_code=401, detail="Unauthorized.")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")

    img = db.query(CapturedImage).filter(CapturedImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found.")
    if not can_access_test_record(user, img.test_record):
        raise HTTPException(status_code=403, detail="Access denied to this evidence image.")

    p = resolve_storage_path(img.storage_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Image file missing from storage.")
    return FileResponse(str(p), media_type=img.mime_type)
