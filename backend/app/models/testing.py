from datetime import date, datetime
from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.identity import gen_id, utcnow


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    case_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    reference_number: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    officer_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    unit_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organisational_units.id"), nullable=True, index=True)
    testing_date: Mapped[date] = mapped_column(Date, nullable=False)
    testing_time: Mapped[str] = mapped_column(String(20), nullable=False)
    location_name: Mapped[str] = mapped_column(String(220), nullable=False)
    location_source: Mapped[str] = mapped_column(String(30), default="GPS", nullable=False)  # GPS | MANUAL_ANNOTATED
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_permission_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    location_acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo_record: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    officer = relationship("User", foreign_keys=[officer_id], lazy="selectin")
    unit = relationship("OrganisationalUnit", foreign_keys=[unit_id], lazy="selectin")
    samples: Mapped[list["Sample"]] = relationship(back_populates="case", lazy="selectin")
    test_records: Mapped[list["TestRecord"]] = relationship(back_populates="case")


class Sample(Base):
    __tablename__ = "samples"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id"), nullable=False, index=True)
    sample_reference_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    physical_form: Mapped[str | None] = mapped_column(String(60), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    case: Mapped["Case"] = relationship(back_populates="samples")


class TestRecord(Base):
    __tablename__ = "test_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    evidence_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    client_idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True, index=True)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id"), nullable=False, index=True)
    sample_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("samples.id"), nullable=True)
    officer_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    unit_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organisational_units.id"), nullable=True, index=True)
    device_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("devices.id"), nullable=True)

    kit_id: Mapped[str] = mapped_column(String(36), ForeignKey("testing_kits.id"), nullable=False, index=True)
    kit_batch_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    kit_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    kit_manufacturer: Mapped[str | None] = mapped_column(String(140), nullable=True)
    profile_version_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("kit_profile_versions.id"), nullable=True)

    record_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    workflow_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="DRAFT", nullable=False, index=True)
    review_status: Mapped[str] = mapped_column(String(40), default="NOT_SUBMITTED", nullable=False, index=True)
    sync_status: Mapped[str] = mapped_column(String(30), default="SYNCED", nullable=False, index=True)

    machine_outcome: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    human_reviewed_outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
    officer_observations: Mapped[str | None] = mapped_column(Text, nullable=True)
    officer_disagreed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Timestamp & device metadata (explicitly noted as device-supplied, not independently trusted)
    client_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    server_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    client_timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    device_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    location_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    is_demo_record: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    case: Mapped["Case"] = relationship(back_populates="test_records", lazy="selectin")
    sample: Mapped["Sample | None"] = relationship(lazy="selectin")
    officer = relationship("User", foreign_keys=[officer_id], lazy="selectin")
    unit = relationship("OrganisationalUnit", foreign_keys=[unit_id], lazy="selectin")
    kit = relationship("TestingKit", foreign_keys=[kit_id], lazy="selectin")
    profile_version = relationship("KitProfileVersion", foreign_keys=[profile_version_id], lazy="selectin")
    images: Mapped[list["CapturedImage"]] = relationship(back_populates="test_record", lazy="selectin")
    calibrations: Mapped[list["ImageCalibration"]] = relationship(back_populates="test_record", lazy="selectin")
    regions: Mapped[list["ReactionRegion"]] = relationship(back_populates="test_record", lazy="selectin")
    analysis_results: Mapped[list["AnalysisResult"]] = relationship(back_populates="test_record", lazy="selectin")
    manifests: Mapped[list["EvidenceManifest"]] = relationship(back_populates="test_record", lazy="selectin")
    reviews: Mapped[list["ReviewRecord"]] = relationship(back_populates="test_record", lazy="selectin")


class CapturedImage(Base):
    __tablename__ = "captured_images"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    test_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("test_records.id"), nullable=False, index=True)
    image_role: Mapped[str] = mapped_column(String(30), nullable=False)  # ORIGINAL | CALIBRATED | ROI_CROP
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width_px: Mapped[int] = mapped_column(Integer, nullable=False)
    height_px: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    capture_source: Mapped[str] = mapped_column(String(30), default="CAMERA", nullable=False)  # CAMERA | GALLERY | SYNTHETIC_DEMO
    is_immutable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    quality_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    test_record: Mapped["TestRecord"] = relationship(back_populates="images")


class ImageCalibration(Base):
    __tablename__ = "image_calibrations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    test_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("test_records.id"), nullable=False, index=True)
    original_image_id: Mapped[str] = mapped_column(String(36), ForeignKey("captured_images.id"), nullable=False)
    calibrated_image_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("captured_images.id"), nullable=True)
    detection_mode: Mapped[str] = mapped_column(String(30), default="AUTO", nullable=False)  # AUTO | MANUAL_CORNERS
    card_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    card_corners: Mapped[list | None] = mapped_column(JSON, nullable=True)
    patches_detected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    patches_expected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    observed_patches: Mapped[list | None] = mapped_column(JSON, nullable=True)
    mean_delta_e_before: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_delta_e_after: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_delta_e_after: Mapped[float | None] = mapped_column(Float, nullable=True)
    calibration_quality: Mapped[str] = mapped_column(String(30), default="FAILED", nullable=False)  # GOOD | ACCEPTABLE | POOR | FAILED
    illumination_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    correction_matrix: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    warnings: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    test_record: Mapped["TestRecord"] = relationship(back_populates="calibrations")


class ReactionRegion(Base):
    __tablename__ = "reaction_regions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    test_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("test_records.id"), nullable=False, index=True)
    source_image_id: Mapped[str] = mapped_column(String(36), ForeignKey("captured_images.id"), nullable=False)
    roi_crop_image_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("captured_images.id"), nullable=True)
    selection_mode: Mapped[str] = mapped_column(String(30), default="AUTO", nullable=False)  # AUTO | MANUAL
    bbox_x: Mapped[float] = mapped_column(Float, nullable=False)  # normalized 0..1
    bbox_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_w: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_h: Mapped[float] = mapped_column(Float, nullable=False)
    background_removed_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    region_quality_status: Mapped[str] = mapped_column(String(30), default="GOOD", nullable=False)
    sampled_rgb: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    sampled_lab: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    std_lab: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    pixel_count_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    test_record: Mapped["TestRecord"] = relationship(back_populates="regions")


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    test_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("test_records.id"), nullable=False, index=True)
    calibration_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("image_calibrations.id"), nullable=True)
    region_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("reaction_regions.id"), nullable=True)
    profile_version_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("kit_profile_versions.id"), nullable=True)
    algorithm_version: Mapped[str] = mapped_column(String(60), default="nirikshak-colorimetric-v1.0.0", nullable=False)
    classifier_mode: Mapped[str] = mapped_column(String(40), default="DEMONSTRATION_SYNTHETIC", nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    image_quality_status: Mapped[str] = mapped_column(String(30), nullable=False)
    calibration_status: Mapped[str] = mapped_column(String(30), nullable=False)
    measured_lab: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    measured_rgb: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reference_comparisons: Mapped[list | None] = mapped_column(JSON, nullable=True)
    decision_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    scientific_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    is_latest: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    test_record: Mapped["TestRecord"] = relationship(back_populates="analysis_results")
    warnings: Mapped[list["AnalysisWarning"]] = relationship(back_populates="analysis_result", lazy="selectin")


class AnalysisWarning(Base):
    __tablename__ = "analysis_warnings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    analysis_result_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("analysis_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # INFO | WARNING | CRITICAL
    message: Mapped[str] = mapped_column(Text, nullable=False)
    remediation: Mapped[str | None] = mapped_column(Text, nullable=True)

    analysis_result: Mapped["AnalysisResult"] = relationship(back_populates="warnings")


Index("ix_test_records_status_created", TestRecord.status, TestRecord.created_at)
