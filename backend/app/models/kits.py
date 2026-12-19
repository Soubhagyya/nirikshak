from datetime import date, datetime
from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.identity import gen_id, utcnow


class TestingKit(Base):
    __tablename__ = "testing_kits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    kit_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(140), nullable=True)
    reagent_family: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_class_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_batch_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    is_demo_kit: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    profiles: Mapped[list["KitProfile"]] = relationship(back_populates="kit", lazy="selectin")


class KitProfile(Base):
    __tablename__ = "kit_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    profile_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    kit_id: Mapped[str] = mapped_column(String(36), ForeignKey("testing_kits.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo_profile: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    active_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    kit: Mapped["TestingKit"] = relationship(back_populates="profiles")
    versions: Mapped[list["KitProfileVersion"]] = relationship(
        back_populates="profile", order_by="KitProfileVersion.version_number.desc()", lazy="selectin"
    )


class KitProfileVersion(Base):
    __tablename__ = "kit_profile_versions"
    __table_args__ = (
        UniqueConstraint("profile_id", "version_number", name="uq_profile_version_num"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("kit_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version_label: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(40), default="DEMO_SYNTHETIC", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(30), default="DEMO_APPROVED", nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    validation_doc_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    effective_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)

    supported_outcomes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    calibration_requirements: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    classification_parameters: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    permitted_roi_spec: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    reference_card_spec: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["KitProfile"] = relationship(back_populates="versions")
    reference_patches: Mapped[list["ReferenceColourPatch"]] = relationship(
        back_populates="profile_version", order_by="ReferenceColourPatch.patch_index", lazy="selectin"
    )


class ReferenceColourPatch(Base):
    __tablename__ = "reference_colour_patches"
    __table_args__ = (
        UniqueConstraint("profile_version_id", "patch_code", name="uq_patch_code_per_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    profile_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("kit_profile_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patch_index: Mapped[int] = mapped_column(Integer, nullable=False)
    patch_code: Mapped[str] = mapped_column(String(40), nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)  # calibration_neutral | calibration_primary | outcome_reference
    expected_r: Mapped[float] = mapped_column(Float, nullable=False)
    expected_g: Mapped[float] = mapped_column(Float, nullable=False)
    expected_b: Mapped[float] = mapped_column(Float, nullable=False)
    expected_l: Mapped[float] = mapped_column(Float, nullable=False)
    expected_a: Mapped[float] = mapped_column(Float, nullable=False)
    expected_b_lab: Mapped[float] = mapped_column(Float, nullable=False)
    delta_e_tolerance: Mapped[float | None] = mapped_column(Float, nullable=True)

    profile_version: Mapped["KitProfileVersion"] = relationship(back_populates="reference_patches")
