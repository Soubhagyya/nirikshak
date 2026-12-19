"""Comprehensive automated test suite for NIRIKSHAK backend, CV pipeline & cryptography."""

import base64
import io
import zipfile

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models import AuditLog, TestRecord
from app.seed import run_seed
from app.services.audit.service import verify_audit_chain
from app.services.calibration.service import calibrate_image
from app.services.classification.service import classify_reaction, extract_roi_color_features
from app.services.cryptography.service import key_manager, sha256_bytes
from app.services.image_processing.color_math import delta_e_2000, rgb_to_lab
from app.services.image_processing.quality import assess_image_quality
from app.services.image_processing.synthetic_fixtures import DEFAULT_DEMO_PATCHES, generate_synthetic_test_image


@pytest.fixture(scope="module")
def client():
    run_seed()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, operator_id: str, password: str = "Nirikshak@2026") -> dict:
    r = client.post("/api/auth/login", json={"identifier": operator_id, "password": password})
    assert r.status_code == 200, r.text
    data = r.json()
    return {"headers": {"Authorization": f"Bearer {data['access_token']}"}, "data": data}


# ---------- Scientific & CV Unit Tests ----------

def test_ciede2000_exact_properties():
    lab1 = rgb_to_lab(78, 42, 148)
    assert delta_e_2000(lab1, lab1) == 0.0
    lab2 = rgb_to_lab(214, 198, 128)
    assert delta_e_2000(lab1, lab2) > 40.0


def test_image_quality_blocks_blurry_and_overexposed():
    blurry = cv2.imdecode(np.frombuffer(generate_synthetic_test_image("demo_blurry"), np.uint8), cv2.IMREAD_COLOR)
    q_blur = assess_image_quality(blurry)
    assert q_blur["status"] == "FAIL"
    assert q_blur["is_blocking"] is True
    assert any(w["code"] == "SEVERE_BLUR" for w in q_blur["warnings"])

    over = cv2.imdecode(np.frombuffer(generate_synthetic_test_image("demo_overexposed"), np.uint8), cv2.IMREAD_COLOR)
    q_over = assess_image_quality(over)
    assert q_over["is_blocking"] is True
    assert any(w["code"] == "OVEREXPOSED" for w in q_over["warnings"])


def test_calibration_reduces_warm_cast_delta_e():
    patches = []
    for idx, (code, label, (r, g, b)) in enumerate(DEFAULT_DEMO_PATCHES):
        L, a, bl = rgb_to_lab(r, g, b)
        patches.append({
            "patch_code": code, "label": label, "role": "calibration_primary",
            "expected_r": r, "expected_g": g, "expected_b": b,
            "expected_l": L, "expected_a": a, "expected_b_lab": bl,
        })
    img = cv2.imdecode(np.frombuffer(generate_synthetic_test_image("demo_warm_cast"), np.uint8), cv2.IMREAD_COLOR)
    cal = calibrate_image(img, patches)
    assert cal["card_detected"] is True
    assert cal["mean_delta_e_after"] < cal["mean_delta_e_before"]
    assert cal["calibration_quality"] in {"GOOD", "ACCEPTABLE"}


def test_missing_card_never_forces_binary_outcome():
    patches = []
    for code, label, (r, g, b) in DEFAULT_DEMO_PATCHES:
        L, a, bl = rgb_to_lab(r, g, b)
        patches.append({
            "patch_code": code, "label": label, "role": "calibration_primary",
            "expected_r": r, "expected_g": g, "expected_b": b,
            "expected_l": L, "expected_a": a, "expected_b_lab": bl,
        })
    img = cv2.imdecode(np.frombuffer(generate_synthetic_test_image("demo_missing_card"), np.uint8), cv2.IMREAD_COLOR)
    q = assess_image_quality(img)
    cal = calibrate_image(img, patches)
    assert cal["card_detected"] is False
    roi = extract_roi_color_features(img, {"x": 0.56, "y": 0.34, "w": 0.18, "h": 0.24})
    res = classify_reaction(roi["sampled_lab"], roi["sampled_rgb"], q, cal, roi, {"validation_status": "DEMO_SYNTHETIC", "classification_parameters": {"outcome_reference_lab": [{"outcome": "POSITIVE", "lab": {"L": 25, "a": 35, "b": -50}, "max_delta_e": 18.0}]}})
    assert res["outcome"] == "INCONCLUSIVE"


# ---------- End-to-End API, Auth, RBAC & Crypto Tests ----------

def test_health_and_auth_refresh_rotation(client):
    assert client.get("/api/health").status_code == 200
    auth = _login(client, "NCB-OFF-101")
    rt = auth["data"]["refresh_token"]
    r2 = client.post("/api/auth/refresh", json={"refresh_token": rt})
    assert r2.status_code == 200
    # Replaying rotated token must be rejected!
    r_replay = client.post("/api/auth/refresh", json={"refresh_token": rt})
    assert r_replay.status_code == 401


def test_rbac_blocks_field_officer_from_admin(client):
    off = _login(client, "NCB-OFF-101")
    assert client.get("/api/admin/users", headers=off["headers"]).status_code == 403
    adm = _login(client, "NCB-ADM-001")
    assert client.get("/api/admin/users", headers=adm["headers"]).status_code == 200


def test_full_field_test_workflow_sign_verify_export(client):
    off = _login(client, "NCB-OFF-101")
    h = off["headers"]

    # 1. Case registration
    c_resp = client.post("/api/cases", headers=h, json={
        "location_name": "Pytest Field Checkpost",
        "location_source": "GPS",
        "latitude": 28.6139,
        "longitude": 77.2090,
        "gps_accuracy_m": 8.2,
        "sample_reference_id": "SMP-PYTEST-01",
    })
    assert c_resp.status_code == 201
    case_id = c_resp.json()["id"]

    # 2. Create test with first kit
    kits = client.get("/api/kits", headers=h).json()["items"]
    kit = next(k for k in kits if k["kit_code"] == "KIT-MRQ-DEMO")
    t_resp = client.post("/api/tests", headers=h, json={"case_id": case_id, "kit_id": kit["id"]})
    assert t_resp.status_code == 201
    test_id = t_resp.json()["id"]
    evidence_id = t_resp.json()["evidence_id"]

    # 3. Upload synthetic image & verify exact SHA-256 hash
    img_bytes = generate_synthetic_test_image("demo_positive")
    expected_sha = sha256_bytes(img_bytes)
    cap_resp = client.post(
        f"/api/tests/{test_id}/capture",
        headers=h,
        files={"file": ("test.jpg", img_bytes, "image/jpeg")},
        data={"capture_source": "SYNTHETIC_DEMO"},
    )
    assert cap_resp.status_code == 200
    assert cap_resp.json()["image"]["sha256_hash"] == expected_sha

    # 4. Calibrate & 5-6. Analyse
    cal_resp = client.post(f"/api/tests/{test_id}/calibrate", headers=h, json={})
    assert cal_resp.status_code == 200
    assert cal_resp.json()["calibration"]["card_detected"] is True

    ana_resp = client.post(f"/api/tests/{test_id}/analyse", headers=h, json={})
    assert ana_resp.status_code == 200
    assert ana_resp.json()["analysis"]["outcome"] == "POSITIVE"
    assert ana_resp.json()["analysis"]["classifier_mode"] == "DEMONSTRATION_SYNTHETIC"

    # 7. Submit & sign
    sub_resp = client.post(f"/api/tests/{test_id}/submit", headers=h, json={"officer_observations": "Automated test"})
    assert sub_resp.status_code == 200
    assert sub_resp.json()["status"] == "SUBMITTED"
    assert sub_resp.json()["manifest"]["signature"]["algorithm"] == "Ed25519"

    # Verify clean record -> VERIFIED
    ver_ok = client.post(f"/api/evidence/{evidence_id}/verify")
    assert ver_ok.status_code == 200
    assert ver_ok.json()["overall_status"] == "VERIFIED"

    # Non-destructive tamper simulation -> IMAGE HASH MISMATCH / SIGNATURE INVALID
    ver_img_tamper = client.post(f"/api/evidence/{evidence_id}/verify?simulate_tamper=image_byte")
    assert ver_img_tamper.json()["overall_status"] == "IMAGE HASH MISMATCH"
    ver_man_tamper = client.post(f"/api/evidence/{evidence_id}/verify?simulate_tamper=manifest_field")
    assert ver_man_tamper.json()["overall_status"] == "SIGNATURE INVALID"

    # Export ZIP & independently verify package
    adm = _login(client, "NCB-ADM-001")
    exp = client.get(f"/api/evidence/{evidence_id}/export", headers=adm["headers"])
    assert exp.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(exp.content))
    assert "manifest.json" in zf.namelist()
    assert "signature.json" in zf.namelist()

    pkg_ver = client.post(
        "/api/evidence/verify-package",
        files={"file": ("pkg.zip", exp.content, "application/zip")},
    )
    assert pkg_ver.status_code == 200
    assert pkg_ver.json()["overall_status"] == "VERIFIED"

    # PDF generation works
    pdf = client.get(f"/api/evidence/{evidence_id}/report-pdf", headers=adm["headers"])
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"


def test_offline_sync_idempotency_prevents_duplicates(client):
    off = _login(client, "NCB-OFF-101")
    kits = client.get("/api/kits", headers=off["headers"]).json()["items"]
    img_b64 = base64.b64encode(generate_synthetic_test_image("demo_negative")).decode("ascii")
    payload = {
        "client_idempotency_key": "pytest-idemp-sync-001",
        "case_data": {
            "location_name": "Offline Sync Test Point",
            "location_source": "MANUAL_ANNOTATED",
            "sample_reference_id": "SMP-SYNC-001",
        },
        "kit_id": kits[0]["id"],
        "image_base64": img_b64,
        "auto_analyse_and_submit": True,
    }
    r1 = client.post("/api/sync/upload", headers=off["headers"], json=payload)
    assert r1.status_code == 200
    evd1 = r1.json()["test"]["evidence_id"]

    # Retry same idempotency key -> must deduplicate!
    r2 = client.post("/api/sync/upload", headers=off["headers"], json=payload)
    assert r2.status_code == 200
    assert r2.json()["deduplicated"] is True
    assert r2.json()["test"]["evidence_id"] == evd1


def test_audit_hash_chain_intact_and_invalid_upload_rejected(client):
    off = _login(client, "NCB-OFF-101")
    db = SessionLocal()
    try:
        assert verify_audit_chain(db)["status"] == "VERIFIED"
    finally:
        db.close()

    # Reject non-image upload
    c = client.post("/api/cases", headers=off["headers"], json={
        "location_name": "Upload Security Test",
        "sample_reference_id": "SMP-SEC-01",
    }).json()
    kits = client.get("/api/kits", headers=off["headers"]).json()["items"]
    t = client.post("/api/tests", headers=off["headers"], json={"case_id": c["id"], "kit_id": kits[0]["id"]}).json()
    bad = client.post(
        f"/api/tests/{t['id']}/capture",
        headers=off["headers"],
        files={"file": ("evil.txt", b"not an image", "text/plain")},
    )
    assert bad.status_code == 400
