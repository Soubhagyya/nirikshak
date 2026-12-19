"""Append-only SHA-256 hash-chained audit trail service."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.services.cryptography.service import canonicalize_json, sha256_text

GENESIS_HASH = "0" * 64


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def compute_audit_hash(
    sequence_number: int,
    event_id: str,
    actor_operator_id: Optional[str],
    action: str,
    resource_type: str,
    resource_id: str,
    occurred_at_iso: str,
    details: Dict[str, Any],
    previous_hash: str,
) -> str:
    material = {
        "sequence_number": sequence_number,
        "event_id": event_id,
        "actor_operator_id": actor_operator_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "occurred_at": occurred_at_iso,
        "details": details,
        "previous_hash": previous_hash,
    }
    return sha256_text(canonicalize_json(material))


def append_audit_event(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: str,
    actor: Optional[User] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    commit: bool = False,
) -> AuditLog:
    last = db.query(AuditLog).order_by(AuditLog.sequence_number.desc()).first()
    seq = (last.sequence_number + 1) if last else 1
    prev_hash = last.entry_hash if last else GENESIS_HASH

    now = datetime.now(timezone.utc)
    event_id = f"AUD-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:10].upper()}"
    safe_details = details or {}
    actor_op = actor.operator_id if actor else "SYSTEM"

    entry_hash = compute_audit_hash(
        sequence_number=seq,
        event_id=event_id,
        actor_operator_id=actor_op,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        occurred_at_iso=_iso_utc(now),
        details=safe_details,
        previous_hash=prev_hash,
    )

    log = AuditLog(
        sequence_number=seq,
        event_id=event_id,
        actor_id=actor.id if actor else None,
        actor_operator_id=actor_op,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=safe_details,
        ip_address=ip_address,
        occurred_at=now,
        previous_hash=prev_hash,
        entry_hash=entry_hash,
    )
    db.add(log)
    if commit:
        db.commit()
        db.refresh(log)
    else:
        db.flush()
    return log


def verify_audit_chain(db: Session, resource_id: Optional[str] = None) -> Dict[str, Any]:
    """Verify full append-only hash chain integrity (reordering, modification, deletion)."""
    entries: List[AuditLog] = db.query(AuditLog).order_by(AuditLog.sequence_number.asc()).all()
    if not entries:
        return {
            "status": "VERIFIED",
            "total_entries": 0,
            "checked_entries": 0,
            "broken_at_sequence": None,
            "issues": [],
            "message": "Audit chain is empty (genesis state).",
        }

    issues: List[Dict[str, Any]] = []
    expected_prev = GENESIS_HASH
    expected_seq = 1

    for entry in entries:
        if entry.sequence_number != expected_seq:
            issues.append({
                "sequence_number": entry.sequence_number,
                "event_id": entry.event_id,
                "issue": "SEQUENCE_GAP_OR_REORDER",
                "expected_sequence": expected_seq,
            })
        if entry.previous_hash != expected_prev:
            issues.append({
                "sequence_number": entry.sequence_number,
                "event_id": entry.event_id,
                "issue": "PREVIOUS_HASH_MISMATCH",
                "expected_previous_hash": expected_prev,
                "actual_previous_hash": entry.previous_hash,
            })

        recomputed = compute_audit_hash(
            sequence_number=entry.sequence_number,
            event_id=entry.event_id,
            actor_operator_id=entry.actor_operator_id,
            action=entry.action,
            resource_type=entry.resource_type,
            resource_id=entry.resource_id,
            occurred_at_iso=_iso_utc(entry.occurred_at),
            details=entry.details or {},
            previous_hash=entry.previous_hash,
        )
        if recomputed != entry.entry_hash:
            issues.append({
                "sequence_number": entry.sequence_number,
                "event_id": entry.event_id,
                "issue": "ENTRY_HASH_TAMPERED",
                "expected_hash": recomputed,
                "actual_hash": entry.entry_hash,
            })

        expected_prev = entry.entry_hash
        expected_seq = entry.sequence_number + 1

    resource_entries = (
        [e for e in entries if e.resource_id == resource_id] if resource_id else entries
    )

    if issues:
        relevant_issue = issues[0]
        return {
            "status": "AUDIT CHAIN BROKEN",
            "total_entries": len(entries),
            "checked_entries": len(entries),
            "resource_entry_count": len(resource_entries),
            "broken_at_sequence": relevant_issue["sequence_number"],
            "issues": issues[:20],
            "message": f"Integrity violation detected at audit sequence #{relevant_issue['sequence_number']}.",
        }

    return {
        "status": "VERIFIED",
        "total_entries": len(entries),
        "checked_entries": len(entries),
        "resource_entry_count": len(resource_entries),
        "broken_at_sequence": None,
        "head_hash": entries[-1].entry_hash,
        "issues": [],
        "message": f"All {len(entries)} hash-chained audit records verified intact.",
    }
