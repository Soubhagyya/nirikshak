"""Idempotent demonstration dataset seeder for NIRIKSHAK.

Clearly labels all generated kits, profiles, and test records as SYNTHETIC DEMONSTRATION DATA.
DO NOT use these credentials or synthetic profiles in production deployments.
"""

import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np

from app.api.helpers import save_image_bytes
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models import (
    AnalysisResult,
    AnalysisWarning,
    CapturedImage,
    Case,
    ImageCalibration,
    KitProfile,
    KitProfileVersion,
    Notification,
    OrganisationalUnit,
    Permission,
    ReactionRegion,
    ReferenceColourPatch,
    ReviewRecord,
    Role,
    Sample,
    SyncJob,
    SystemConfig,
    TestRecord,
    TestingKit,
    User,
)
from app.services.audit.service import append_audit_event
from app.services.calibration.service import calibrate_image
from app.services.classification.service import (
    classify_reaction,
    extract_roi_color_features,
    suggest_reaction_roi,
)
from app.services.cryptography.service import key_manager, sha256_bytes
from app.services.evidence.service import build_and_sign_manifest
from app.services.image_processing.color_math import rgb_to_lab
from app.services.image_processing.quality import assess_image_quality
from app.services.image_processing.synthetic_fixtures import (
    DEFAULT_DEMO_PATCHES,
    generate_synthetic_test_image,
)

DEMO_PERMISSIONS = [
    ("tests:create", "Field Testing", "Create and run field drug tests"),
    ("tests:read_own", "Field Testing", "View own test records"),
    ("tests:read_unit", "Evidence", "View unit-level test records"),
    ("tests:read_all", "Evidence", "View all test records"),
    ("evidence:verify", "Evidence", "Verify evidence signatures and hashes"),
    ("evidence:export", "Evidence", "Export evidence ZIP and PDF packages"),
    ("reviews:manage", "Reviews", "Annotate and decide submitted reviews"),
    ("analytics:view", "Analytics", "View operational analytics and reports"),
    ("audit:view", "Security", "View and verify hash-chained audit logs"),
    ("admin:users", "Administration", "Manage operators and roles"),
    ("admin:kits", "Administration", "Configure kits and profile versions"),
    ("admin:config", "Administration", "Manage units, keys, and retention policies"),
]

ROLE_MATRIX = {
    "FIELD_OFFICER": {
        "name": "Field Officer",
        "desc": "Conducts field tests, captures images, saves drafts, submits evidence.",
        "perms": ["tests:create", "tests:read_own", "evidence:verify"],
    },
    "SUPERVISOR": {
        "name": "Supervisor",
        "desc": "Oversees unit operations, reviews submissions, generates reports.",
        "perms": ["tests:create", "tests:read_own", "tests:read_unit", "evidence:verify", "evidence:export", "reviews:manage", "analytics:view", "audit:view"],
    },
    "FORENSIC_REVIEWER": {
        "name": "Forensic Reviewer",
        "desc": "Examines imagery, calibration metrics, uncertainty, and records expert decisions.",
        "perms": ["tests:read_all", "evidence:verify", "evidence:export", "reviews:manage", "analytics:view", "audit:view"],
    },
    "SYSTEM_ADMINISTRATOR": {
        "name": "System Administrator",
        "desc": "Manages users, kits, profiles, organisational units, signing keys, and policies.",
        "perms": [p[0] for p in DEMO_PERMISSIONS],
    },
}


def run_seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        key_manager.register_active_key(db)

        if db.query(User).filter(User.operator_id == "NCB-ADM-001").first():
            print("NIRIKSHAK demo dataset already seeded — skipping.")
            return

        # 1. Permissions & Roles
        perm_map = {}
        for code, cat, desc in DEMO_PERMISSIONS:
            p = Permission(code=code, category=cat, description=desc)
            db.add(p)
            perm_map[code] = p
        db.flush()

        role_map = {}
        for rcode, cfg in ROLE_MATRIX.items():
            r = Role(code=rcode, name=cfg["name"], description=cfg["desc"])
            r.permissions = [perm_map[pc] for pc in cfg["perms"]]
            db.add(r)
            role_map[rcode] = r
        db.flush()

        # 2. Organisational Units (3 zones)
        units_data = [
            ("NCB-DEL", "Delhi Zonal Unit (DZU)", "North Zone", "New Delhi", "Delhi"),
            ("NCB-MUM", "Mumbai Zonal Unit (MZU)", "West Zone", "Mumbai", "Maharashtra"),
            ("NCB-BLR", "Bengaluru Zonal Unit (BZU)", "South Zone", "Bengaluru", "Karnataka"),
            ("NCB-HQ", "NCB Headquarters — Digital Forensics", "Central HQ", "New Delhi", "Delhi"),
        ]
        unit_map = {}
        for code, name, zone, city, state in units_data:
            u = OrganisationalUnit(code=code, name=name, zone=zone, city=city, state=state)
            db.add(u)
            unit_map[code] = u
        db.flush()

        # 3. Demo Users (6 across all 4 roles)
        users_data = [
            ("NCB-OFF-101", "arjun.mehta@ncb-demo.gov.in", "Insp. Arjun Mehta", "FIELD_OFFICER", "NCB-DEL", "Field Inspector", "DL-4019"),
            ("NCB-OFF-102", "priya.nair@ncb-demo.gov.in", "SI Priya Nair", "FIELD_OFFICER", "NCB-MUM", "Sub-Inspector", "MH-2188"),
            ("NCB-OFF-103", "rohan.deshmukh@ncb-demo.gov.in", "Insp. Rohan Deshmukh", "FIELD_OFFICER", "NCB-BLR", "Field Inspector", "KA-1104"),
            ("NCB-SUP-201", "vikram.rao@ncb-demo.gov.in", "Zonal Dir. Vikram Rao", "SUPERVISOR", "NCB-DEL", "Zonal Supervisor", "HQ-0092"),
            ("NCB-REV-301", "ananya.iyer@ncb-demo.gov.in", "Dr. Ananya Iyer", "FORENSIC_REVIEWER", "NCB-HQ", "Senior Forensic Analyst", "CFSL-882"),
            ("NCB-ADM-001", "admin@ncb-demo.gov.in", "Karan Malhotra", "SYSTEM_ADMINISTRATOR", "NCB-HQ", "Platform Administrator", "ADM-0001"),
        ]
        user_map = {}
        for op_id, email, name, rcode, ucode, desig, badge in users_data:
            usr = User(
                operator_id=op_id,
                email=email,
                full_name=name,
                password_hash=hash_password("Nirikshak@2026"),
                role_id=role_map[rcode].id,
                unit_id=unit_map[ucode].id,
                designation=desig,
                badge_number=badge,
                status="ACTIVE",
            )
            db.add(usr)
            user_map[op_id] = usr
        db.flush()

        # 4. System Config
        db.add(SystemConfig(
            key="retention_policy",
            value={"evidence_retention_days": 2555, "audit_retention_days": 3650, "allow_gallery_import": True, "require_reference_card": True},
            description="Evidence and audit trail retention settings (7 years default forensic archive).",
            updated_by=user_map["NCB-ADM-001"].id,
        ))
        db.add(SystemConfig(
            key="deployment_mode",
            value={"demo_mode": True, "synthetic_banner": True, "auto_sync_interval_sec": 45},
            description="Prototype demonstration mode settings.",
            updated_by=user_map["NCB-ADM-001"].id,
        ))

        # 5. Demo Testing Kits & Versioned Synthetic Profiles
        demo_pos_lab = rgb_to_lab(78, 42, 148)
        demo_neg_lab = rgb_to_lab(214, 198, 128)

        kits_spec = [
            ("KIT-MRQ-DEMO", "Marquis-Type Reagent Pouch (DEMO)", "DemoForensics India", "Presumptive Colourimetric Panel A", "SYN-BATCH-26A", True, True),
            ("KIT-SCT-DEMO", "Scott-Type Reagent Pouch (DEMO)", "DemoForensics India", "Presumptive Colourimetric Panel B", "SYN-BATCH-26B", True, True),
            ("KIT-MEQ-DEMO", "Mecke-Type Reagent Ampoule (DEMO)", "DemoLab Synthetic", "Presumptive Colourimetric Panel C", "SYN-BATCH-26C", True, True),
            ("KIT-UNV-DEMO", "Unconfigured Legacy Kit (No Profile)", "Generic Field Kit", "Manual Visual Only", "LEG-2025-09", True, False),
        ]
        kit_map = {}
        pv_map = {}
        for kcode, kname, mfg, fam, batch, is_demo, has_profile in kits_spec:
            k = TestingKit(
                kit_code=kcode,
                name=kname,
                manufacturer=mfg,
                reagent_family=fam,
                description="DEMONSTRATION catalogue entry representing an existing field colorimetric kit (no new hardware).",
                target_class_note="Synthetic demonstration only — NOT calibrated to real controlled substances.",
                default_batch_number=batch,
                is_demo_kit=is_demo,
                is_active=True,
            )
            db.add(k)
            db.flush()
            kit_map[kcode] = k

            if has_profile:
                prof = KitProfile(
                    profile_code=f"PROF-{kcode}",
                    kit_id=k.id,
                    name=f"{kname} — Synthetic Reference v1",
                    description="Clearly labelled synthetic CIELAB demonstration boundaries for software pipeline verification.",
                    is_demo_profile=True,
                )
                db.add(prof)
                db.flush()

                pv = KitProfileVersion(
                    profile_id=prof.id,
                    version_number=1,
                    version_label="v1.0-DEMO",
                    validation_status="DEMO_SYNTHETIC",
                    approval_status="DEMO_APPROVED",
                    approved_by=user_map["NCB-ADM-001"].id,
                    validation_doc_note="SYNTHETIC DEMONSTRATION PROFILE ONLY. No laboratory validation study attached.",
                    effective_date=date(2026, 1, 1),
                    supported_outcomes=["POSITIVE", "NEGATIVE", "INCONCLUSIVE", "INVALID IMAGE", "MANUAL REVIEW REQUIRED"],
                    calibration_requirements={"card_layout": "2x3_STANDARD_6PATCH", "min_patches": 6, "max_mean_delta_e_after": 12.0},
                    classification_parameters={
                        "min_ambiguity_margin_de": 6.0,
                        "min_confidence_for_auto": 0.55,
                        "outcome_reference_lab": [
                            {
                                "outcome": "POSITIVE",
                                "description": "DEMO synthetic deep violet-indigo test cluster (illustrative only).",
                                "lab": {"L": demo_pos_lab[0], "a": demo_pos_lab[1], "b": demo_pos_lab[2]},
                                "rgb": {"r": 78, "g": 42, "b": 148},
                                "max_delta_e": 18.0,
                            },
                            {
                                "outcome": "NEGATIVE",
                                "description": "DEMO synthetic pale straw-amber baseline cluster (illustrative only).",
                                "lab": {"L": demo_neg_lab[0], "a": demo_neg_lab[1], "b": demo_neg_lab[2]},
                                "rgb": {"r": 214, "g": 198, "b": 128},
                                "max_delta_e": 18.0,
                            },
                        ],
                    },
                    reference_card_spec={"rows": 3, "cols": 2, "border": "dark_fiducial_frame"},
                )
                db.add(pv)
                db.flush()

                for idx, (pcode, plabel, (r, g, b)) in enumerate(DEFAULT_DEMO_PATCHES):
                    L, a, b_lab = rgb_to_lab(r, g, b)
                    db.add(ReferenceColourPatch(
                        profile_version_id=pv.id,
                        patch_index=idx,
                        patch_code=pcode,
                        label=plabel,
                        role="calibration_neutral" if idx < 3 else "calibration_primary",
                        expected_r=r,
                        expected_g=g,
                        expected_b=b,
                        expected_l=L,
                        expected_a=a,
                        expected_b_lab=b_lab,
                        delta_e_tolerance=8.5,
                    ))

                prof.active_version_id = pv.id
                pv_map[kcode] = pv

        db.flush()

        # 6. Seed 22 realistic synthetic historical test records across India
        locations = [
            ("IGI Airport Cargo Terminal 3, New Delhi", 28.5562, 77.1000, "NCB-DEL", "NCB-OFF-101"),
            ("Anand Vihar ISBT Checkpost, Delhi", 28.6469, 77.3160, "NCB-DEL", "NCB-OFF-101"),
            ("Noida Sector 62 Transit Hub", 28.6279, 77.3649, "NCB-DEL", "NCB-OFF-101"),
            ("Nhava Sheva Container Port, Navi Mumbai", 18.9499, 72.9512, "NCB-MUM", "NCB-OFF-102"),
            ("Dadar Parcel Screening Centre, Mumbai", 19.0178, 72.8478, "NCB-MUM", "NCB-OFF-102"),
            ("Kempegowda Cargo Hub, Bengaluru", 13.1986, 77.7066, "NCB-BLR", "NCB-OFF-103"),
            ("Yeshwantpur Rail Freight Yard, Bengaluru", 13.0285, 77.5409, "NCB-BLR", "NCB-OFF-103"),
            ("Gurugram NH-48 Interception Point", 28.4595, 77.0266, "NCB-DEL", "NCB-OFF-101"),
        ]

        scenarios = [
            "demo_positive", "demo_negative", "demo_negative", "demo_positive",
            "demo_inconclusive", "demo_warm_cast", "demo_negative", "demo_ambiguous",
            "demo_positive", "demo_negative", "demo_blurry", "demo_negative",
            "demo_positive", "demo_inconclusive", "demo_negative", "demo_warm_cast",
            "demo_positive", "demo_negative", "demo_missing_card", "demo_negative",
            "demo_positive", "demo_inconclusive",
        ]

        rng = random.Random(26231)
        now = datetime.now(timezone.utc)

        for i, scenario in enumerate(scenarios):
            days_ago = int((len(scenarios) - i) * 1.15)
            test_dt = now - timedelta(days=days_ago, hours=rng.randint(1, 9))
            loc_name, lat, lon, ucode, off_id = locations[i % len(locations)]
            officer = user_map[off_id]
            unit = unit_map[ucode]

            kit_code = ["KIT-MRQ-DEMO", "KIT-SCT-DEMO", "KIT-MEQ-DEMO"][i % 3]
            if i == 17:
                kit_code = "KIT-UNV-DEMO"
            kit = kit_map[kit_code]
            pv = pv_map.get(kit_code)

            case_no = f"NCB-CS-{test_dt.strftime('%Y%m%d')}-D{i + 1:03d}"
            evd_id = f"EVD-{test_dt.strftime('%Y%m%d')}-DEMO{i + 1:04d}"

            case = Case(
                case_number=case_no,
                reference_number=f"DEMO-REF-{202600 + i}",
                officer_id=officer.id,
                unit_id=unit.id,
                testing_date=test_dt.date(),
                testing_time=test_dt.strftime("%H:%M"),
                location_name=loc_name,
                location_source="GPS" if i % 6 != 4 else "MANUAL_ANNOTATED",
                latitude=round(lat + rng.uniform(-0.02, 0.02), 5) if i % 6 != 4 else None,
                longitude=round(lon + rng.uniform(-0.02, 0.02), 5) if i % 6 != 4 else None,
                gps_accuracy_m=round(rng.uniform(4.2, 22.5), 1) if i % 6 != 4 else None,
                gps_permission_status="GRANTED" if i % 6 != 4 else "UNAVAILABLE",
                location_acquired_at=test_dt if i % 6 != 4 else None,
                notes="Synthetic demonstration case record generated for SIH 2026 prototype walkthrough.",
                is_demo_record=True,
                created_at=test_dt,
            )
            db.add(case)
            db.flush()

            sample = Sample(
                case_id=case.id,
                sample_reference_id=f"SMP-DEMO-{1001 + i}",
                description="Synthetic test fixture specimen (no actual substance).",
                physical_form=["Powder (Synthetic)", "Crystalline (Synthetic)", "Liquid Vial (Synthetic)"][i % 3],
                collected_at=test_dt,
            )
            db.add(sample)
            db.flush()

            tr = TestRecord(
                evidence_id=evd_id,
                case_id=case.id,
                sample_id=sample.id,
                officer_id=officer.id,
                unit_id=unit.id,
                kit_id=kit.id,
                kit_batch_number=kit.default_batch_number,
                kit_manufacturer=kit.manufacturer,
                kit_expiry_date=date(2027, 6, 30),
                profile_version_id=pv.id if pv else None,
                workflow_step=7,
                status="SUBMITTED",
                review_status="PENDING_REVIEW",
                sync_status="SYNCED",
                client_captured_at=test_dt,
                server_received_at=test_dt + timedelta(seconds=rng.randint(2, 18)),
                client_timezone="Asia/Kolkata",
                app_version=settings.APP_VERSION,
                device_metadata={"platform": "Android Field Tablet (Demo)", "browser": "Chromium Mobile"},
                location_snapshot={
                    "location_name": loc_name,
                    "location_source": case.location_source,
                    "latitude": case.latitude,
                    "longitude": case.longitude,
                    "accuracy_m": case.gps_accuracy_m,
                },
                is_demo_record=True,
                submitted_at=test_dt + timedelta(minutes=2),
                created_at=test_dt,
            )
            db.add(tr)
            db.flush()

            # Generate real synthetic fixture image and run ACTUAL OpenCV pipeline!
            img_bytes = generate_synthetic_test_image(scenario=scenario, seed=26231 + i)
            img_path = save_image_bytes(settings.storage_path, tr.id, "ORIGINAL", img_bytes, ext=".jpg")
            bgr = cv2.imdecode(np.frombuffer(img_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
            h, w = bgr.shape[:2]
            quality = assess_image_quality(bgr)

            orig_img = CapturedImage(
                test_record_id=tr.id,
                image_role="ORIGINAL",
                storage_path=img_path,
                original_filename=f"{scenario}_{i + 1}.jpg",
                mime_type="image/jpeg",
                file_size_bytes=len(img_bytes),
                width_px=w,
                height_px=h,
                sha256_hash=sha256_bytes(img_bytes),
                capture_source="SYNTHETIC_DEMO",
                is_immutable=True,
                quality_score=quality["quality_score"],
                quality_status=quality["status"],
                quality_report=quality,
                captured_at=test_dt,
            )
            db.add(orig_img)
            db.flush()

            pv_dict = None
            ref_patches = []
            if pv:
                ref_patches = [
                    {
                        "patch_index": p.patch_index, "patch_code": p.patch_code, "label": p.label,
                        "role": p.role, "expected_r": p.expected_r, "expected_g": p.expected_g,
                        "expected_b": p.expected_b, "expected_l": p.expected_l, "expected_a": p.expected_a,
                        "expected_b_lab": p.expected_b_lab,
                    }
                    for p in pv.reference_patches
                ]
                pv_dict = {
                    "validation_status": pv.validation_status,
                    "classification_parameters": pv.classification_parameters,
                }

            cal_res = calibrate_image(bgr, ref_patches)
            cal_img_id = None
            working_bgr = bgr
            src_img_id = orig_img.id
            if cal_res.get("calibrated_bgr") is not None:
                ok, enc = cv2.imencode(".png", cal_res["calibrated_bgr"])
                if ok:
                    cal_png = enc.tobytes()
                    cpath = save_image_bytes(settings.storage_path, tr.id, "CALIBRATED", cal_png, ext=".png")
                    cimg = CapturedImage(
                        test_record_id=tr.id,
                        image_role="CALIBRATED",
                        storage_path=cpath,
                        original_filename=f"cal_{i + 1}.png",
                        mime_type="image/png",
                        file_size_bytes=len(cal_png),
                        width_px=w,
                        height_px=h,
                        sha256_hash=sha256_bytes(cal_png),
                        capture_source="DERIVED_CALIBRATION",
                        is_immutable=False,
                    )
                    db.add(cimg)
                    db.flush()
                    cal_img_id = cimg.id
                    working_bgr = cal_res["calibrated_bgr"]
                    src_img_id = cimg.id

            cal_rec = ImageCalibration(
                test_record_id=tr.id,
                original_image_id=orig_img.id,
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
            db.flush()

            bbox = suggest_reaction_roi(working_bgr, cal_res.get("card_corners"))
            roi_feats = extract_roi_color_features(working_bgr, bbox)
            ok, r_enc = cv2.imencode(".png", roi_feats["crop_bgr"])
            r_png = r_enc.tobytes()
            rpath = save_image_bytes(settings.storage_path, tr.id, "ROI_CROP", r_png, ext=".png")
            rimg = CapturedImage(
                test_record_id=tr.id,
                image_role="ROI_CROP",
                storage_path=rpath,
                original_filename=f"roi_{i + 1}.png",
                mime_type="image/png",
                file_size_bytes=len(r_png),
                width_px=roi_feats["crop_bgr"].shape[1],
                height_px=roi_feats["crop_bgr"].shape[0],
                sha256_hash=sha256_bytes(r_png),
                capture_source="DERIVED_ROI",
                is_immutable=False,
            )
            db.add(rimg)
            db.flush()

            reg_rec = ReactionRegion(
                test_record_id=tr.id,
                source_image_id=src_img_id,
                roi_crop_image_id=rimg.id,
                selection_mode="AUTO",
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

            cls_res = classify_reaction(
                measured_lab=roi_feats["sampled_lab"],
                measured_rgb=roi_feats["sampled_rgb"],
                quality_report=quality,
                calibration_report=cal_res,
                region_report=roi_feats,
                profile_version_info=pv_dict,
            )
            ana_rec = AnalysisResult(
                test_record_id=tr.id,
                calibration_id=cal_rec.id,
                region_id=reg_rec.id,
                profile_version_id=pv.id if pv else None,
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
            for w_obj in cls_res["warnings"]:
                db.add(AnalysisWarning(
                    analysis_result_id=ana_rec.id,
                    code=w_obj["code"],
                    severity=w_obj["severity"],
                    message=w_obj["message"],
                    remediation=w_obj.get("remediation"),
                ))

            tr.machine_outcome = ana_rec.outcome
            db.flush()
            db.refresh(tr)

            append_audit_event(
                db, action="CASE_CREATED", resource_type="CASE", resource_id=case.case_number,
                actor=officer, details={"location_source": case.location_source, "demo": True},
            )
            build_and_sign_manifest(db, tr, actor=officer)

            # Mix of pending, under-review, and reviewed records
            if i < 9:
                rev = ReviewRecord(
                    test_record_id=tr.id,
                    reviewer_id=user_map["NCB-REV-301"].id,
                    status="REVIEWED" if i < 6 else "CLOSED",
                    decision="INCONCLUSIVE_UPHELD" if ana_rec.outcome in {"INCONCLUSIVE", "MANUAL REVIEW REQUIRED"} else "CONFIRMED_PRESUMPTIVE",
                    reviewed_outcome=ana_rec.outcome,
                    comments="Synthetic demonstration review completed. Calibration and SHA-256 integrity verified.",
                    reviewed_at=test_dt + timedelta(hours=3),
                    expert_annotations=[{
                        "author_operator_id": "NCB-REV-301",
                        "author_name": "Dr. Ananya Iyer",
                        "author_role": "FORENSIC_REVIEWER",
                        "type": "CALIBRATION_NOTE",
                        "comment": f"Checked residual ΔE00={cal_rec.mean_delta_e_after}. Acceptable for demo evaluation.",
                        "created_at": (test_dt + timedelta(hours=2)).isoformat(),
                    }],
                )
                tr.review_status = rev.status
                tr.human_reviewed_outcome = ana_rec.outcome
                db.add(rev)
            elif ana_rec.outcome in {"POSITIVE", "INCONCLUSIVE", "MANUAL REVIEW REQUIRED", "INVALID IMAGE"} or i % 2 == 0:
                tr.review_status = "PENDING_REVIEW"
                db.add(ReviewRecord(test_record_id=tr.id, status="PENDING_REVIEW"))

            # Sample sync job records for analytics
            if i % 4 == 0:
                db.add(SyncJob(
                    client_idempotency_key=f"demo-sync-key-{i}",
                    user_id=officer.id,
                    test_record_id=tr.id,
                    status="COMPLETED" if i != 16 else "FAILED",
                    attempts=1 if i != 16 else 3,
                    error_message="Simulated transient cellular timeout (retry queued)." if i == 16 else None,
                    completed_at=(test_dt + timedelta(minutes=1)) if i != 16 else None,
                ))

        # 7. Helpful starter notifications
        for uid, sev, title, msg in [
            (user_map["NCB-OFF-101"].id, "INFO", "Welcome to NIRIKSHAK Field Companion", "DEMO MODE is active. Use synthetic test fixtures or live camera to explore the 7-step workflow."),
            (user_map["NCB-SUP-201"].id, "WARNING", "Pending forensic reviews awaiting action", "Several submitted demonstration tests require supervisor or forensic reviewer sign-off."),
            (user_map["NCB-REV-301"].id, "WARNING", "Inconclusive & low-quality captures flagged", "Inspect CIELAB ΔE00 calibration reports for pending cases in the Review Queue."),
            (user_map["NCB-ADM-001"].id, "INFO", "Ed25519 signing key registered", f"Active key ID: {settings.SIGNING_KEY_ID} (DEMO key — replace with HSM in production)."),
        ]:
            db.add(Notification(user_id=uid, event_type="SYSTEM_ALERT", severity=sev, title=title, message=msg))

        db.commit()
        print("SUCCESS: Seeded NIRIKSHAK demo database with 6 users, 4 units, 4 kits, and 22 synthetic signed evidence records.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
