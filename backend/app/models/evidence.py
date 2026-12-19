from datetime import datetime
from sqlalchemy import (
    Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.identity import gen_id, utcnow


class TrustedSigningKey(Base):
    __tablename__ = "trusted_signing_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    key_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    algorithm: Mapped[str] = mapped_column(String(30), default="Ed25519", nullable=False)
    public_key_pem: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)  # ACTIVE | ROTATED | REVOKED
    is_demo_key: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvidenceManifest(Base):
    __tablename__ = "evidence_manifests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    test_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("test_records.id"), nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    record_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payload_version: Mapped[str] = mapped_column(String(20), default="1.0", nullable=False)
    canonical_payload: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    image_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    test_record: Mapped["TestRecord"] = relationship(back_populates="manifests")
    signature: Mapped["DigitalSignature | None"] = relationship(back_populates="manifest", uselist=False, lazy="selectin")


class DigitalSignature(Base):
    __tablename__ = "digital_signatures"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    manifest_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_manifests.id"), unique=True, nullable=False)
    signing_key_id: Mapped[str] = mapped_column(String(80), ForeignKey("trusted_signing_keys.key_id"), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(30), default="Ed25519", nullable=False)
    signature_b64: Mapped[str] = mapped_column(Text, nullable=False)
    signed_payload_version: Mapped[str] = mapped_column(String(20), default="1.0", nullable=False)
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    manifest: Mapped["EvidenceManifest"] = relationship(back_populates="signature")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    sequence_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    actor_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    actor_operator_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    previous_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class ReviewRecord(Base):
    __tablename__ = "review_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    test_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("test_records.id"), nullable=False, index=True)
    reviewer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(40), default="PENDING_REVIEW", nullable=False, index=True)
    # SUBMITTED | PENDING_REVIEW | UNDER_REVIEW | REVIEWED | CLOSED
    decision: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # CONFIRMED_PRESUMPTIVE | RECAPTURE_REQUESTED | INCONCLUSIVE_UPHELD | ESCALATED_LAB | ANNOTATION_REJECTED | ANNOTATION_APPROVED
    reviewed_outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    expert_annotations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    test_record: Mapped["TestRecord"] = relationship(back_populates="reviews")
    reviewer = relationship("User", foreign_keys=[reviewer_id], lazy="selectin")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="INFO", nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SyncJob(Base):
    __tablename__ = "sync_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    client_idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    test_record_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("test_records.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="SYNCING", nullable=False)  # SYNCING | COMPLETED | FAILED
    attempts: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExportRecord(Base):
    __tablename__ = "export_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    export_type: Mapped[str] = mapped_column(String(40), nullable=False)  # EVIDENCE_ZIP | CSV_RECORDS | PDF_REPORT | EVIDENCE_PDF
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    requested_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(220), nullable=False)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    filters_applied: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SystemConfig(Base):
    __tablename__ = "system_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    value: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


Index("ix_audit_resource", AuditLog.resource_type, AuditLog.resource_id)
