"""Testing Kits, Versioned Profiles & Administrator Management Routes."""

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.helpers import serialize_user
from app.core.database import get_db
from app.core.security import hash_password
from app.models import (
    KitProfile,
    KitProfileVersion,
    OrganisationalUnit,
    Permission,
    ReferenceColourPatch,
    Role,
    SystemConfig,
    TestingKit,
    TrustedSigningKey,
    User,
)
from app.permissions.deps import ROLE_ADMIN, get_current_user, require_roles
from app.services.audit.service import append_audit_event
from app.services.image_processing.color_math import rgb_to_lab

router = APIRouter(tags=["Kits, Profiles & Administration"])


def _serialize_patch(p: ReferenceColourPatch) -> dict:
    return {
        "id": p.id,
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


def _serialize_profile_version(pv: KitProfileVersion) -> dict:
    return {
        "id": pv.id,
        "profile_id": pv.profile_id,
        "version_number": pv.version_number,
        "version_label": pv.version_label,
        "validation_status": pv.validation_status,
        "approval_status": pv.approval_status,
        "validation_doc_note": pv.validation_doc_note,
        "effective_date": pv.effective_date.isoformat(),
        "supported_outcomes": pv.supported_outcomes or [],
        "calibration_requirements": pv.calibration_requirements or {},
        "classification_parameters": pv.classification_parameters or {},
        "reference_card_spec": pv.reference_card_spec or {},
        "reference_patches": [_serialize_patch(p) for p in pv.reference_patches],
        "created_at": pv.created_at.isoformat(),
    }


def _serialize_kit(k: TestingKit) -> dict:
    profiles = []
    for prof in k.profiles:
        active_ver = None
        if prof.active_version_id:
            active_ver = next((v for v in prof.versions if v.id == prof.active_version_id), None)
        if not active_ver and prof.versions:
            active_ver = prof.versions[0]
        profiles.append({
            "id": prof.id,
            "profile_code": prof.profile_code,
            "name": prof.name,
            "description": prof.description,
            "is_demo_profile": prof.is_demo_profile,
            "active_version_id": active_ver.id if active_ver else None,
            "active_version": _serialize_profile_version(active_ver) if active_ver else None,
            "version_count": len(prof.versions),
            "versions": [_serialize_profile_version(v) for v in prof.versions],
        })
    return {
        "id": k.id,
        "kit_code": k.kit_code,
        "name": k.name,
        "manufacturer": k.manufacturer,
        "reagent_family": k.reagent_family,
        "description": k.description,
        "target_class_note": k.target_class_note,
        "default_batch_number": k.default_batch_number,
        "is_demo_kit": k.is_demo_kit,
        "is_active": k.is_active,
        "profiles": profiles,
    }


# ---------- Public/Authenticated Kit Catalogue ----------

@router.get("/kits")
def list_kits(
    include_inactive: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(TestingKit).filter(TestingKit.is_deleted.is_(False))
    if not include_inactive or current_user.role.code != ROLE_ADMIN:
        q = q.filter(TestingKit.is_active.is_(True))
    kits = q.order_by(TestingKit.name.asc()).all()
    return {"items": [_serialize_kit(k) for k in kits]}


@router.get("/kits/{kit_id}/profiles")
def get_kit_profiles(
    kit_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kit = db.query(TestingKit).filter(TestingKit.id == kit_id, TestingKit.is_deleted.is_(False)).first()
    if not kit:
        raise HTTPException(status_code=404, detail="Testing kit not found.")
    return _serialize_kit(kit)


# ---------- Admin: Kit & Profile Versioning ----------

class CreateKitRequest(BaseModel):
    kit_code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=140)
    manufacturer: Optional[str] = None
    reagent_family: str = Field(..., min_length=2, max_length=100)
    description: Optional[str] = None
    target_class_note: Optional[str] = None
    default_batch_number: Optional[str] = None
    is_demo_kit: bool = True


class PatchInput(BaseModel):
    patch_code: str
    label: str
    role: str = "calibration_primary"
    expected_r: float
    expected_g: float
    expected_b: float
    delta_e_tolerance: Optional[float] = 8.0


class CreateProfileVersionRequest(BaseModel):
    kit_id: str
    profile_code: Optional[str] = None
    profile_name: Optional[str] = None
    description: Optional[str] = None
    validation_status: str = "DEMO_SYNTHETIC"
    validation_doc_note: Optional[str] = None
    effective_date: Optional[date] = None
    supported_outcomes: List[str] = ["POSITIVE", "NEGATIVE", "INCONCLUSIVE", "INVALID IMAGE", "MANUAL REVIEW REQUIRED"]
    classification_parameters: Dict[str, Any] = {}
    calibration_requirements: Dict[str, Any] = {"min_patches": 6, "max_mean_delta_e": 12.0}
    patches: List[PatchInput] = []


@router.post("/admin/kits", status_code=status.HTTP_201_CREATED)
def admin_create_kit(
    payload: CreateKitRequest,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    if db.query(TestingKit).filter(TestingKit.kit_code == payload.kit_code).first():
        raise HTTPException(status_code=409, detail="Kit code already exists.")
    kit = TestingKit(**payload.model_dump())
    db.add(kit)
    append_audit_event(
        db, action="KIT_CREATED", resource_type="KIT", resource_id=kit.kit_code, actor=current_user,
        details={"name": kit.name, "is_demo_kit": kit.is_demo_kit}, commit=True,
    )
    db.refresh(kit)
    return _serialize_kit(kit)


@router.post("/admin/profiles", status_code=status.HTTP_201_CREATED)
def admin_create_profile_version(
    payload: CreateProfileVersionRequest,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    kit = db.query(TestingKit).filter(TestingKit.id == payload.kit_id, TestingKit.is_deleted.is_(False)).first()
    if not kit:
        raise HTTPException(status_code=404, detail="Testing kit not found.")

    prof_code = payload.profile_code or f"PROF-{kit.kit_code}"
    prof = db.query(KitProfile).filter(KitProfile.profile_code == prof_code).first()
    if not prof:
        prof = KitProfile(
            profile_code=prof_code,
            kit_id=kit.id,
            name=payload.profile_name or f"{kit.name} Profile",
            description=payload.description,
            is_demo_profile=(payload.validation_status != "VALIDATED_APPROVED"),
        )
        db.add(prof)
        db.flush()

    next_num = (max([v.version_number for v in prof.versions]) + 1) if prof.versions else 1
    pv = KitProfileVersion(
        profile_id=prof.id,
        version_number=next_num,
        version_label=f"v{next_num}.0",
        validation_status=payload.validation_status,
        approval_status="APPROVED" if payload.validation_status == "VALIDATED_APPROVED" else "DEMO_APPROVED",
        approved_by=current_user.id,
        validation_doc_note=payload.validation_doc_note,
        effective_date=payload.effective_date or date.today(),
        supported_outcomes=payload.supported_outcomes,
        calibration_requirements=payload.calibration_requirements,
        classification_parameters=payload.classification_parameters,
    )
    db.add(pv)
    db.flush()

    for idx, p in enumerate(payload.patches):
        L, a, b_lab = rgb_to_lab(p.expected_r, p.expected_g, p.expected_b)
        db.add(ReferenceColourPatch(
            profile_version_id=pv.id,
            patch_index=idx,
            patch_code=p.patch_code,
            label=p.label,
            role=p.role,
            expected_r=p.expected_r,
            expected_g=p.expected_g,
            expected_b=p.expected_b,
            expected_l=L,
            expected_a=a,
            expected_b_lab=b_lab,
            delta_e_tolerance=p.delta_e_tolerance,
        ))

    prof.active_version_id = pv.id
    append_audit_event(
        db,
        action="KIT_PROFILE_VERSION_CREATED",
        resource_type="KIT_PROFILE",
        resource_id=f"{prof.profile_code}:{pv.version_label}",
        actor=current_user,
        details={"validation_status": pv.validation_status, "kit_code": kit.kit_code},
        commit=True,
    )
    db.refresh(pv)
    return _serialize_profile_version(pv)


@router.patch("/admin/profiles/{profile_id}")
def admin_update_profile_metadata(
    profile_id: str,
    payload: Dict[str, Any],
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    prof = db.query(KitProfile).filter(KitProfile.id == profile_id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Kit profile not found.")
    if "name" in payload:
        prof.name = str(payload["name"])
    if "description" in payload:
        prof.description = str(payload["description"])
    if "active_version_id" in payload:
        ver = db.query(KitProfileVersion).filter(
            KitProfileVersion.id == payload["active_version_id"],
            KitProfileVersion.profile_id == prof.id,
        ).first()
        if not ver:
            raise HTTPException(status_code=400, detail="Version does not belong to this profile.")
        prof.active_version_id = ver.id
    append_audit_event(
        db, action="KIT_PROFILE_UPDATED", resource_type="KIT_PROFILE", resource_id=prof.profile_code,
        actor=current_user, details=payload, commit=True,
    )
    db.refresh(prof)
    return {"id": prof.id, "profile_code": prof.profile_code, "active_version_id": prof.active_version_id}


# ---------- Admin: Users, Roles, Units, Config, Keys ----------

class CreateUserRequest(BaseModel):
    operator_id: str = Field(..., min_length=3, max_length=40)
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=140)
    password: str = Field(..., min_length=8)
    role_code: str
    unit_id: Optional[str] = None
    badge_number: Optional[str] = None
    designation: Optional[str] = None
    phone: Optional[str] = None


class UpdateUserRequest(BaseModel):
    full_name: Optional[str] = None
    status: Optional[str] = None  # ACTIVE | SUSPENDED | DISABLED
    role_code: Optional[str] = None
    unit_id: Optional[str] = None
    designation: Optional[str] = None


class CreateUnitRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=160)
    zone: str
    city: str
    state: str


@router.get("/admin/users")
def list_users(
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    users = db.query(User).filter(User.is_deleted.is_(False)).order_by(User.created_at.desc()).all()
    return {"items": [serialize_user(u) for u in users]}


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    if db.query(User).filter((User.operator_id == payload.operator_id) | (User.email == payload.email)).first():
        raise HTTPException(status_code=409, detail="Operator ID or email already exists.")
    role = db.query(Role).filter(Role.code == payload.role_code).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role code.")
    u = User(
        operator_id=payload.operator_id.strip().upper(),
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        unit_id=payload.unit_id,
        badge_number=payload.badge_number,
        designation=payload.designation,
        phone=payload.phone,
        status="ACTIVE",
    )
    db.add(u)
    append_audit_event(
        db, action="USER_CREATED", resource_type="USER", resource_id=u.operator_id, actor=current_user,
        details={"role": role.code, "email": u.email}, commit=True,
    )
    db.refresh(u)
    return serialize_user(u)


@router.patch("/admin/users/{user_id}")
def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == user_id, User.is_deleted.is_(False)).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.full_name:
        u.full_name = payload.full_name
    if payload.status in {"ACTIVE", "SUSPENDED", "DISABLED"}:
        u.status = payload.status
        if payload.status == "ACTIVE":
            u.failed_login_attempts = 0
            u.locked_until = None
    if payload.role_code:
        r = db.query(Role).filter(Role.code == payload.role_code).first()
        if not r:
            raise HTTPException(status_code=400, detail="Invalid role code.")
        u.role_id = r.id
    if payload.unit_id is not None:
        u.unit_id = payload.unit_id or None
    if payload.designation is not None:
        u.designation = payload.designation
    append_audit_event(
        db, action="USER_UPDATED", resource_type="USER", resource_id=u.operator_id, actor=current_user,
        details=payload.model_dump(exclude_none=True), commit=True,
    )
    db.refresh(u)
    return serialize_user(u)


@router.get("/admin/roles")
def list_roles(
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    roles = db.query(Role).all()
    perms = db.query(Permission).all()
    return {
        "roles": [
            {
                "id": r.id,
                "code": r.code,
                "name": r.name,
                "description": r.description,
                "permissions": [p.code for p in r.permissions],
            }
            for r in roles
        ],
        "permissions": [
            {"id": p.id, "code": p.code, "category": p.category, "description": p.description}
            for p in perms
        ],
    }


@router.get("/units")
def list_units(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    units = db.query(OrganisationalUnit).filter(OrganisationalUnit.is_deleted.is_(False)).all()
    return {
        "items": [
            {
                "id": u.id, "code": u.code, "name": u.name, "zone": u.zone,
                "city": u.city, "state": u.state, "is_active": u.is_active,
            }
            for u in units
        ]
    }


@router.post("/admin/units", status_code=status.HTTP_201_CREATED)
def create_unit(
    payload: CreateUnitRequest,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    if db.query(OrganisationalUnit).filter(OrganisationalUnit.code == payload.code).first():
        raise HTTPException(status_code=409, detail="Unit code already exists.")
    u = OrganisationalUnit(**payload.model_dump())
    db.add(u)
    append_audit_event(
        db, action="UNIT_CREATED", resource_type="UNIT", resource_id=u.code, actor=current_user,
        details={"name": u.name}, commit=True,
    )
    db.refresh(u)
    return {"id": u.id, "code": u.code, "name": u.name, "zone": u.zone, "city": u.city, "state": u.state}


@router.get("/admin/configs")
def get_system_configs(
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    configs = db.query(SystemConfig).all()
    return {
        "items": [
            {"key": c.key, "value": c.value, "description": c.description, "updated_at": c.updated_at.isoformat()}
            for c in configs
        ]
    }


@router.put("/admin/configs/{key}")
def update_system_config(
    key: str,
    payload: Dict[str, Any],
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    c = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if not c:
        c = SystemConfig(key=key, value=payload.get("value", {}), description=payload.get("description"), updated_by=current_user.id)
        db.add(c)
    else:
        c.value = payload.get("value", c.value)
        if "description" in payload:
            c.description = payload["description"]
        c.updated_by = current_user.id
    append_audit_event(
        db, action="SYSTEM_CONFIG_UPDATED", resource_type="CONFIG", resource_id=key, actor=current_user,
        details={"value": c.value}, commit=True,
    )
    db.refresh(c)
    return {"key": c.key, "value": c.value, "description": c.description}


@router.get("/admin/keys")
def list_admin_keys(
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    keys = db.query(TrustedSigningKey).order_by(desc(TrustedSigningKey.created_at)).all()
    return {
        "items": [
            {
                "id": k.id, "key_id": k.key_id, "algorithm": k.algorithm,
                "fingerprint_sha256": k.fingerprint_sha256, "public_key_pem": k.public_key_pem,
                "status": k.status, "is_demo_key": k.is_demo_key, "description": k.description,
                "valid_from": k.valid_from.isoformat(),
            }
            for k in keys
        ]
    }
