"""Analytics, Reporting (CSV/PDF), Geo Overview, Notifications & Hash-Chained Audit Trail Routes."""

import csv
import io
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    AnalysisResult,
    AuditLog,
    Case,
    ImageCalibration,
    Notification,
    SyncJob,
    TestRecord,
    User,
)
from app.permissions.deps import (
    ROLE_ADMIN,
    ROLE_FIELD_OFFICER,
    ROLE_FORENSIC_REVIEWER,
    ROLE_SUPERVISOR,
    get_current_user,
    require_roles,
)
from app.services.audit.service import verify_audit_chain
from app.services.reporting.pdf_service import generate_analytics_pdf

router = APIRouter(tags=["Analytics, Notifications & Audit"])


def _scoped_tests_query(db: Session, user: User, unit_id: Optional[str] = None, kit_id: Optional[str] = None, date_from: Optional[date] = None, date_to: Optional[date] = None):
    q = db.query(TestRecord).join(Case, TestRecord.case_id == Case.id)
    if user.role.code == ROLE_FIELD_OFFICER:
        q = q.filter(TestRecord.officer_id == user.id)
    elif user.role.code == ROLE_SUPERVISOR and user.unit_id and not unit_id:
        q = q.filter(or_(TestRecord.unit_id == user.unit_id, TestRecord.officer_id == user.id))
    if unit_id:
        q = q.filter(TestRecord.unit_id == unit_id)
    if kit_id:
        q = q.filter(TestRecord.kit_id == kit_id)
    if date_from:
        q = q.filter(Case.testing_date >= date_from)
    if date_to:
        q = q.filter(Case.testing_date <= date_to)
    return q


@router.get("/analytics/overview")
def analytics_overview(
    unit_id: Optional[str] = Query(None),
    kit_id: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    records = _scoped_tests_query(db, current_user, unit_id, kit_id, date_from, date_to).all()
    today = datetime.now(timezone.utc).date()

    positive = sum(1 for r in records if r.machine_outcome == "POSITIVE")
    negative = sum(1 for r in records if r.machine_outcome == "NEGATIVE")
    inconclusive = sum(1 for r in records if r.machine_outcome in {"INCONCLUSIVE", "MANUAL REVIEW REQUIRED"})
    invalid_img = sum(1 for r in records if r.machine_outcome == "INVALID IMAGE")
    pending_reviews = sum(1 for r in records if r.review_status in {"PENDING_REVIEW", "UNDER_REVIEW"})
    tests_today = sum(1 for r in records if r.case and r.case.testing_date == today)
    drafts = sum(1 for r in records if r.status == "DRAFT")
    pending_sync = sum(1 for r in records if r.sync_status != "SYNCED")
    signed = sum(1 for r in records if any(m.is_current and m.signature for m in r.manifests))

    chain_status = verify_audit_chain(db)
    last_sync_job = (
        db.query(SyncJob)
        .filter(SyncJob.user_id == current_user.id, SyncJob.status == "COMPLETED")
        .order_by(desc(SyncJob.completed_at))
        .first()
    )

    by_unit_map: Dict[str, Dict[str, Any]] = {}
    for r in records:
        uname = r.unit.name if r.unit else "Unassigned"
        if uname not in by_unit_map:
            by_unit_map[uname] = {"unit_name": uname, "unit_code": r.unit.code if r.unit else "N/A", "count": 0, "inconclusive": 0, "pending": 0}
        by_unit_map[uname]["count"] += 1
        if r.machine_outcome in {"INCONCLUSIVE", "MANUAL REVIEW REQUIRED"}:
            by_unit_map[uname]["inconclusive"] += 1
        if r.review_status in {"PENDING_REVIEW", "UNDER_REVIEW"}:
            by_unit_map[uname]["pending"] += 1

    return {
        "total_tests": len(records),
        "tests_today": tests_today,
        "draft_tests": drafts,
        "positive_count": positive,
        "negative_count": negative,
        "inconclusive_count": inconclusive,
        "invalid_image_count": invalid_img,
        "pending_reviews": pending_reviews,
        "pending_sync_count": pending_sync,
        "verified_count": signed if chain_status["status"] == "VERIFIED" else 0,
        "integrity_failures": 0 if chain_status["status"] == "VERIFIED" else 1,
        "audit_chain_status": chain_status["status"],
        "last_synced_at": last_sync_job.completed_at.isoformat() if (last_sync_job and last_sync_job.completed_at) else None,
        "by_unit": list(by_unit_map.values()),
    }


@router.get("/analytics/trends")
def analytics_trends(
    days: int = Query(30, ge=7, le=180),
    unit_id: Optional[str] = Query(None),
    kit_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    date_from = datetime.now(timezone.utc).date() - timedelta(days=days)
    records = _scoped_tests_query(db, current_user, unit_id, kit_id, date_from, None).all()

    daily: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"date": "", "total": 0, "positive": 0, "negative": 0, "inconclusive": 0, "manual_review": 0, "cal_failures": 0, "img_failures": 0}
    )
    officer_counts: Counter = Counter()
    unit_counts: Counter = Counter()
    kit_counts: Counter = Counter()

    for r in records:
        dkey = r.case.testing_date.isoformat() if r.case else r.created_at.date().isoformat()
        row = daily[dkey]
        row["date"] = dkey
        row["total"] += 1
        if r.machine_outcome == "POSITIVE":
            row["positive"] += 1
        elif r.machine_outcome == "NEGATIVE":
            row["negative"] += 1
        elif r.machine_outcome == "INCONCLUSIVE":
            row["inconclusive"] += 1
        elif r.machine_outcome == "MANUAL REVIEW REQUIRED":
            row["manual_review"] += 1
        elif r.machine_outcome == "INVALID IMAGE":
            row["img_failures"] += 1

        if any(c.calibration_quality in {"POOR", "FAILED"} for c in r.calibrations):
            row["cal_failures"] += 1

        officer_counts[f"{r.officer.operator_id} · {r.officer.full_name}"] += 1
        unit_counts[r.unit.name if r.unit else "Unassigned"] += 1
        kit_counts[r.kit.name if r.kit else "Unknown"] += 1

    sync_jobs = db.query(SyncJob).all()
    sync_status_counts = Counter(j.status for j in sync_jobs)

    timeline = sorted(daily.values(), key=lambda x: x["date"])
    return {
        "timeline": timeline,
        "by_officer": [{"officer": k, "tests": v} for k, v in officer_counts.most_common(12)],
        "by_unit": [{"unit": k, "tests": v} for k, v in unit_counts.most_common(10)],
        "by_kit": [{"kit": k, "tests": v} for k, v in kit_counts.most_common(10)],
        "sync_performance": [{"status": k, "count": v} for k, v in sync_status_counts.items()],
    }


@router.get("/analytics/outcomes")
def analytics_outcomes(
    unit_id: Optional[str] = Query(None),
    kit_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    records = _scoped_tests_query(db, current_user, unit_id, kit_id).all()
    outcome_counts = Counter((r.machine_outcome or "UNANALYSED") for r in records)
    cal_counts = Counter()
    quality_counts = Counter()
    for r in records:
        if r.calibrations:
            cal_counts[r.calibrations[-1].calibration_quality] += 1
        origs = [i for i in r.images if i.image_role == "ORIGINAL"]
        if origs:
            quality_counts[origs[-1].quality_status or "UNKNOWN"] += 1
    return {
        "outcomes": [{"name": k, "value": v} for k, v in outcome_counts.items()],
        "calibration_quality": [{"name": k, "value": v} for k, v in cal_counts.items()],
        "image_quality": [{"name": k, "value": v} for k, v in quality_counts.items()],
    }


@router.get("/analytics/geo")
def analytics_geo_markers(
    unit_id: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    current_user: User = Depends(require_roles([ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER, ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    """Authorized geographic test markers (never exposes sensitive case notes)."""
    q = _scoped_tests_query(db, current_user, unit_id=unit_id)
    if outcome:
        q = q.filter(TestRecord.machine_outcome == outcome)
    markers = []
    for r in q.all():
        if r.case and r.case.latitude is not None and r.case.longitude is not None:
            markers.append({
                "evidence_id": r.evidence_id,
                "case_number": r.case.case_number,
                "location_name": r.case.location_name,
                "location_source": r.case.location_source,
                "latitude": r.case.latitude,
                "longitude": r.case.longitude,
                "accuracy_m": r.case.gps_accuracy_m,
                "outcome": r.machine_outcome or "UNANALYSED",
                "unit_name": r.unit.name if r.unit else "Unassigned",
                "testing_date": r.case.testing_date.isoformat(),
                "is_demo_record": r.is_demo_record,
            })
    return {"items": markers}


@router.get("/reports/export-csv")
def export_records_csv(
    unit_id: Optional[str] = Query(None),
    current_user: User = Depends(require_roles([ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER, ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    records = _scoped_tests_query(db, current_user, unit_id=unit_id).order_by(desc(TestRecord.created_at)).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Evidence ID", "Case Number", "Testing Date", "Officer ID", "Unit",
        "Kit Code", "Batch", "Location", "Location Source", "Machine Outcome",
        "Human Reviewed Outcome", "Review Status", "Sync Status", "Demo Record",
    ])
    for r in records:
        writer.writerow([
            r.evidence_id,
            r.case.case_number if r.case else "",
            r.case.testing_date.isoformat() if r.case else "",
            r.officer.operator_id if r.officer else "",
            r.unit.code if r.unit else "",
            r.kit.kit_code if r.kit else "",
            r.kit_batch_number or "",
            r.case.location_name if r.case else "",
            r.case.location_source if r.case else "",
            r.machine_outcome or "",
            r.human_reviewed_outcome or "",
            r.review_status,
            r.sync_status,
            "YES" if r.is_demo_record else "NO",
        ])
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="nirikshak_records_export.csv"'},
    )


@router.get("/reports/analytics-pdf")
def export_analytics_pdf(
    period_label: str = Query("Last 30 Days (Demo Aggregate)"),
    unit_id: Optional[str] = Query(None),
    current_user: User = Depends(require_roles([ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER, ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    summary = analytics_overview(unit_id=unit_id, kit_id=None, date_from=None, date_to=None, current_user=current_user, db=db)
    pdf_bytes = generate_analytics_pdf(summary, period_label)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="nirikshak_analytics_report.pdf"'},
    )


# ---------- Notifications ----------

@router.get("/notifications")
def list_notifications(
    unread_only: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.user_id == current_user.id)
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    items = q.order_by(desc(Notification.created_at)).limit(50).all()
    unread_count = db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).count()
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "event_type": n.event_type,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "resource_type": n.resource_type,
                "resource_id": n.resource_id,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in items
        ],
    }


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if notification_id == "all":
        db.query(Notification).filter(Notification.user_id == current_user.id).update({"is_read": True})
        db.commit()
        return {"message": "All notifications marked as read."}
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


# ---------- Audit Trail ----------

@router.get("/audit")
def list_audit_logs(
    action: Optional[str] = Query(None),
    resource_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=200),
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER])),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action)
    if resource_id:
        q = q.filter(AuditLog.resource_id.ilike(f"%{resource_id.strip()}%"))
    total = q.count()
    items = q.order_by(desc(AuditLog.sequence_number)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "sequence_number": a.sequence_number,
                "event_id": a.event_id,
                "actor_operator_id": a.actor_operator_id,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "details": a.details,
                "ip_address": a.ip_address,
                "occurred_at": a.occurred_at.isoformat(),
                "previous_hash": a.previous_hash,
                "entry_hash": a.entry_hash,
            }
            for a in items
        ],
    }


@router.post("/audit/verify")
def verify_full_audit_chain(
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER])),
    db: Session = Depends(get_db),
):
    return verify_audit_chain(db)
