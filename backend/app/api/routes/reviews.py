"""Supervisor & Forensic Reviewer workflow routes."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.api.helpers import create_notification, serialize_test_summary
from app.core.database import get_db
from app.models import ReviewRecord, TestRecord, User
from app.permissions.deps import (
    ROLE_ADMIN,
    ROLE_FORENSIC_REVIEWER,
    ROLE_SUPERVISOR,
    get_current_user,
    require_roles,
)
from app.services.audit.service import append_audit_event

router = APIRouter(prefix="/reviews", tags=["Reviews & Forensic Examination"])


class ReviewCommentRequest(BaseModel):
    comment: str = Field(..., min_length=2, max_length=2000)
    annotation_type: str = "EXPERT_ANNOTATION"  # EXPERT_ANNOTATION | QUALITY_NOTE | CALIBRATION_NOTE


class ReviewDecisionRequest(BaseModel):
    decision: str = Field(
        ...,
        description="CONFIRMED_PRESUMPTIVE | RECAPTURE_REQUESTED | INCONCLUSIVE_UPHELD | ESCALATED_LAB | ANNOTATION_APPROVED | ANNOTATION_REJECTED",
    )
    reviewed_outcome: Optional[str] = None
    comments: Optional[str] = None
    close_review: bool = False


def _serialize_review(r: ReviewRecord) -> dict:
    tr = r.test_record
    return {
        "id": r.id,
        "status": r.status,
        "decision": r.decision,
        "reviewed_outcome": r.reviewed_outcome,
        "comments": r.comments,
        "expert_annotations": r.expert_annotations or [],
        "reviewer_id": r.reviewer_id,
        "reviewer_name": r.reviewer.full_name if r.reviewer else None,
        "reviewer_operator_id": r.reviewer.operator_id if r.reviewer else None,
        "assigned_at": r.assigned_at.isoformat(),
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        "test": serialize_test_summary(tr) if tr else None,
    }


@router.get("")
def list_reviews(
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    current_user: User = Depends(require_roles([ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER, ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    q = db.query(ReviewRecord).join(TestRecord, ReviewRecord.test_record_id == TestRecord.id)
    if current_user.role.code == ROLE_SUPERVISOR and current_user.unit_id:
        q = q.filter(or_(TestRecord.unit_id == current_user.unit_id, TestRecord.officer_id == current_user.id))
    if status:
        q = q.filter(ReviewRecord.status == status)
    total = q.count()
    items = q.order_by(desc(ReviewRecord.assigned_at)).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_serialize_review(r) for r in items]}


@router.post("/{review_id}/comment")
def add_review_comment(
    review_id: str,
    payload: ReviewCommentRequest,
    current_user: User = Depends(require_roles([ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER, ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    r = db.query(ReviewRecord).filter(ReviewRecord.id == review_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Review record not found.")

    if r.status == "PENDING_REVIEW":
        r.status = "UNDER_REVIEW"
    if not r.reviewer_id:
        r.reviewer_id = current_user.id

    annotations = list(r.expert_annotations or [])
    entry = {
        "author_operator_id": current_user.operator_id,
        "author_name": current_user.full_name,
        "author_role": current_user.role.code,
        "type": payload.annotation_type,
        "comment": payload.comment.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    annotations.append(entry)
    r.expert_annotations = annotations
    r.test_record.review_status = r.status

    append_audit_event(
        db,
        action="REVIEW_ANNOTATION_ADDED",
        resource_type="EVIDENCE",
        resource_id=r.test_record.evidence_id,
        actor=current_user,
        details={"annotation_type": payload.annotation_type, "review_id": r.id},
    )
    create_notification(
        db,
        r.test_record.officer_id,
        event_type="RECORD_ANNOTATED",
        severity="INFO",
        title=f"Review annotation on {r.test_record.evidence_id}",
        message=f"{current_user.full_name} added an annotation: {payload.comment[:120]}",
        resource_type="EVIDENCE",
        resource_id=r.test_record.evidence_id,
    )
    db.commit()
    db.refresh(r)
    return _serialize_review(r)


@router.post("/{review_id}/decision")
def record_review_decision(
    review_id: str,
    payload: ReviewDecisionRequest,
    current_user: User = Depends(require_roles([ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER, ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    allowed = {
        "CONFIRMED_PRESUMPTIVE",
        "RECAPTURE_REQUESTED",
        "INCONCLUSIVE_UPHELD",
        "ESCALATED_LAB",
        "ANNOTATION_APPROVED",
        "ANNOTATION_REJECTED",
    }
    if payload.decision not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid decision. Must be one of {sorted(allowed)}")

    r = db.query(ReviewRecord).filter(ReviewRecord.id == review_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Review record not found.")

    now = datetime.now(timezone.utc)
    r.reviewer_id = current_user.id
    r.decision = payload.decision
    r.comments = payload.comments
    r.reviewed_at = now
    r.status = "CLOSED" if payload.close_review else "REVIEWED"

    # Never silently overwrite original machine_outcome! Record separately in human_reviewed_outcome.
    tr = r.test_record
    if payload.reviewed_outcome:
        tr.human_reviewed_outcome = payload.reviewed_outcome
    elif payload.decision == "INCONCLUSIVE_UPHELD":
        tr.human_reviewed_outcome = "INCONCLUSIVE"
    elif payload.decision == "ESCALATED_LAB":
        tr.human_reviewed_outcome = "ESCALATED FOR LAB CONFIRMATION"
    elif payload.decision == "RECAPTURE_REQUESTED":
        tr.human_reviewed_outcome = "RECAPTURE REQUESTED"

    tr.review_status = r.status

    append_audit_event(
        db,
        action="REVIEW_DECISION_RECORDED",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
        actor=current_user,
        details={
            "decision": payload.decision,
            "human_reviewed_outcome": tr.human_reviewed_outcome,
            "original_machine_outcome": tr.machine_outcome,
            "review_status": r.status,
        },
    )
    create_notification(
        db,
        tr.officer_id,
        event_type="REVIEW_COMPLETED",
        severity="WARNING" if payload.decision == "RECAPTURE_REQUESTED" else "SUCCESS",
        title=f"Review completed: {tr.evidence_id}",
        message=f"Decision: {payload.decision} by {current_user.full_name}.",
        resource_type="EVIDENCE",
        resource_id=tr.evidence_id,
    )
    db.commit()
    db.refresh(r)
    return _serialize_review(r)
