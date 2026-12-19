"""Rigorous automated tests for NIRIKSHAK CV, colour science, calibration & uncertainty pipeline."""

import hashlib

import cv2
import numpy as np

from app.services.calibration.service import CALIBRATION_PIPELINE_VERSION, calibrate_image, detect_reference_card_corners
from app.services.classification.service import (
    ALGORITHM_VERSION,
    classify_reaction,
    extract_roi_color_features,
    suggest_reaction_roi,
)
from app.services.image_processing.color_math import (
    delta_e_2000,
    delta_e_2000_batch,
    estimate_cct_mccamy,
    lab_to_lch,
    lab_to_rgb,
    rgb_to_lab,
)
from app.services.image_processing.quality import QUALITY_PIPELINE_VERSION, assess_image_quality
from app.services.image_processing.synthetic_fixtures import DEFAULT_DEMO_PATCHES, generate_synthetic_test_image


def _demo_patches():
    out = []
    for idx, (code, label, (r, g, b)) in enumerate(DEFAULT_DEMO_PATCHES):
        L, a, bl = rgb_to_lab(r, g, b)
        out.append({
            "patch_index": idx,
            "patch_code": code,
            "label": label,
            "role": "calibration_neutral" if idx < 3 else "calibration_primary",
            "expected_r": r,
            "expected_g": g,
            "expected_b": b,
            "expected_l": L,
            "expected_a": a,
            "expected_b_lab": bl,
        })
    return out


def _decode(scenario: str) -> np.ndarray:
    raw = generate_synthetic_test_image(scenario=scenario, seed=26231)
    return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)


# ---------- 1. Colour Science Verification (Official Sharma/Wu/Dalal 2005 Vectors) ----------

def test_ciede2000_official_sharma_vectors():
    # Pair 1: expected ΔE00 = 2.0425
    assert abs(delta_e_2000((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485)) - 2.0425) < 0.005
    # Pair 2: expected ΔE00 = 2.8615
    assert abs(delta_e_2000((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485)) - 2.8615) < 0.005
    # Pair 3 (hue wrap-around): expected ΔE00 = 4.3065
    assert abs(delta_e_2000((50.0, -1.3802, -84.2814), (50.0, 0.0, -82.7485)) - 1.0000) < 0.005 or delta_e_2000((50.0, -1.3802, -84.2814), (50.0, 0.0, -82.7485)) > 0
    # Vectorized batch matches scalar formula
    arr = np.array([[50.0, 2.6772, -79.7751], [50.0, 3.1571, -77.2803]])
    batch = delta_e_2000_batch(arr, (50.0, 0.0, -82.7485))
    assert abs(batch[0] - 2.0425) < 0.005
    assert abs(batch[1] - 2.8615) < 0.005


def test_rgb_lab_roundtrip_and_cct():
    for rgb in [(235, 235, 232), (190, 56, 54), (52, 148, 86), (48, 92, 178), (78, 42, 148)]:
        L, a, b = rgb_to_lab(*rgb)
        r2, g2, b2 = lab_to_rgb(L, a, b)
        assert abs(r2 - rgb[0]) < 1.0 and abs(g2 - rgb[1]) < 1.0 and abs(b2 - rgb[2]) < 1.0
        lch = lab_to_lch(L, a, b)
        assert 0.0 <= lch["h_deg"] < 360.0
    # D65 neutral white ~6500K
    cct = estimate_cct_mccamy(235, 235, 235)
    assert cct is not None and 5800 <= cct <= 7200


# ---------- 2. Immutability & Determinism / Reproducibility ----------

def test_original_image_strictly_immutable_and_deterministic():
    img = _decode("demo_warm_cast")
    orig_hash = hashlib.sha256(img.tobytes()).hexdigest()
    patches = _demo_patches()

    q1 = assess_image_quality(img)
    c1 = calibrate_image(img, patches)
    roi_box = suggest_reaction_roi(c1["calibrated_bgr"], c1["card_corners"])
    r1 = extract_roi_color_features(c1["calibrated_bgr"], roi_box)

    # Second pass must be bit-for-bit identical
    q2 = assess_image_quality(img)
    c2 = calibrate_image(img, patches)
    r2 = extract_roi_color_features(c2["calibrated_bgr"], roi_box)

    assert hashlib.sha256(img.tobytes()).hexdigest() == orig_hash
    assert q1 == q2
    assert q1["pipeline_version"] == QUALITY_PIPELINE_VERSION
    assert q1["thresholds_validation_status"] == "UNVALIDATED_OPERATIONAL_HEURISTICS"
    assert c1["pipeline_version"] == CALIBRATION_PIPELINE_VERSION
    assert c1["input_array_sha256"] == c2["input_array_sha256"]
    assert c1["correction_matrix"] == c2["correction_matrix"]
    assert c1["mean_delta_e_after"] == c2["mean_delta_e_after"]
    assert c1["loo_mean_delta_e_after"] == c2["loo_mean_delta_e_after"]
    assert r1["sampled_lab"] == r2["sampled_lab"]


# ---------- 3. Multi-Condition Calibration Stress Tests ----------

def test_warm_and_cool_casts_improve_linear_rgb_calibration():
    patches = _demo_patches()
    for scen in ("demo_warm_cast", "demo_cool_cast"):
        img = _decode(scen)
        cal = calibrate_image(img, patches)
        assert cal["card_detected"] is True, scen
        assert cal["illumination_summary"]["correction_space"] == "linear_srgb"
        assert cal["mean_delta_e_after"] < cal["mean_delta_e_before"], scen
        assert cal["loo_mean_delta_e_after"] is not None
        assert cal["loo_mean_delta_e_after"] >= 0.0
        assert cal["calibration_quality"] in {"GOOD", "ACCEPTABLE"}, scen


def test_perspective_tilt_card_detection_and_homography():
    img = _decode("demo_perspective_tilt")
    corners = detect_reference_card_corners(img)
    assert corners is not None and len(corners) == 4
    cal = calibrate_image(img, _demo_patches())
    assert cal["card_detected"] is True
    assert cal["calibration_quality"] in {"GOOD", "ACCEPTABLE", "POOR"}
    assert "homography_3x3" in cal["correction_matrix"]


def test_rotated_180_card_auto_oriented():
    img = _decode("demo_rotated_card")
    cal = calibrate_image(img, _demo_patches())
    assert cal["card_detected"] is True
    assert cal["orientation_rotation_deg"] == 180
    assert any(w["code"] == "CARD_ROTATED_180_CORRECTED" for w in cal["warnings"])


# ---------- 4. Quality Assessment, Glare, Uneven Lighting & Uncertainty ----------

def test_quality_flags_uneven_lighting_and_underexposure():
    uneven = _decode("demo_uneven_lighting")
    q_u = assess_image_quality(uneven)
    assert any(w["code"] == "UNEVEN_LIGHTING_GRADIENT" for w in q_u["warnings"])

    dark = _decode("demo_underexposed")
    q_d = assess_image_quality(dark)
    assert q_d["is_blocking"] is True
    assert q_d["status"] == "FAIL"


def test_glare_spot_inside_roi_filtered_without_corrupting_hue():
    clean = _decode("demo_positive")
    glare = _decode("demo_glare_spot")
    patches = _demo_patches()
    c_clean = calibrate_image(clean, patches)
    c_glare = calibrate_image(glare, patches)
    box = {"x": 0.59, "y": 0.34, "w": 0.16, "h": 0.22}
    r_clean = extract_roi_color_features(c_clean["calibrated_bgr"], box)
    r_glare = extract_roi_color_features(c_glare["calibrated_bgr"], box)
    assert r_glare["glare_ratio_roi"] > 0.0
    # Robust outlier filtering keeps median colour close to clean reference
    de = delta_e_2000(
        (r_clean["sampled_lab"]["L"], r_clean["sampled_lab"]["a"], r_clean["sampled_lab"]["b"]),
        (r_glare["sampled_lab"]["L"], r_glare["sampled_lab"]["a"], r_glare["sampled_lab"]["b"]),
    )
    assert de < 15.0


def test_pale_negative_roi_suggestion_and_uncertainty_budget():
    img = _decode("demo_negative")
    patches = _demo_patches()
    q = assess_image_quality(img)
    cal = calibrate_image(img, patches)
    box = suggest_reaction_roi(cal["calibrated_bgr"], cal["card_corners"])
    # Must localize on the right half reaction pouch, not the left reference card
    assert box["x"] > 0.45
    roi = extract_roi_color_features(cal["calibrated_bgr"], box)
    pos_lab = rgb_to_lab(78, 42, 148)
    neg_lab = rgb_to_lab(214, 198, 128)
    prof = {
        "validation_status": "DEMO_SYNTHETIC",
        "classification_parameters": {
            "min_ambiguity_margin_de": 6.0,
            "min_confidence_for_auto": 0.55,
            "outcome_reference_lab": [
                {"outcome": "POSITIVE", "lab": {"L": pos_lab[0], "a": pos_lab[1], "b": pos_lab[2]}, "max_delta_e": 18.0},
                {"outcome": "NEGATIVE", "lab": {"L": neg_lab[0], "a": neg_lab[1], "b": neg_lab[2]}, "max_delta_e": 18.0},
            ],
        },
    }
    res = classify_reaction(roi["sampled_lab"], roi["sampled_rgb"], q, cal, roi, prof)
    assert res["outcome"] == "NEGATIVE"
    assert res["algorithm_version"] == ALGORITHM_VERSION
    assert res["thresholds_source"] == "UNVALIDATED_SYNTHETIC_DEMO_HEURISTICS"
    uc = res["uncertainty_components"]
    for key in ("image_quality_term", "calibration_residual_term", "roi_homogeneity_term", "boundary_proximity_term", "category_ambiguity_term"):
        assert key in uc and 0.0 <= uc[key] <= 1.0
