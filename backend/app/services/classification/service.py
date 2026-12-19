"""Modular colorimetric ROI detection, robust feature extraction, and configurable
classification engine with explicit decomposed uncertainty handling.

SCIENTIFIC SAFEGUARDS:
- Never invents drug-specific colour thresholds.
- Clearly distinguishes unvalidated demonstration heuristics from validated reference profiles.
- Never converts INCONCLUSIVE, INVALID IMAGE, or low-confidence results into POSITIVE/NEGATIVE.
- Preserves exact algorithm version, config provenance, CIELAB/CIELCH measurements, and rationale.
"""

from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from app.services.image_processing.color_math import (
    delta_e_2000,
    delta_e_2000_batch,
    lab_to_lch,
    rgb_array_to_lab_array,
)

SCIENTIFIC_DISCLAIMER = (
    "Presumptive field-test result only. Laboratory confirmatory testing is required. "
    "This system supports visual interpretation alongside existing colorimetric kits and "
    "does not independently identify any chemical substance."
)

ALGORITHM_VERSION = "nirikshak-colorimetric-v2.0.0"


def suggest_reaction_roi(
    bgr_img: np.ndarray,
    card_corners: Optional[List[List[float]]] = None,
) -> Dict[str, float]:
    """Suggest a normalized bounding box (x, y, w, h) for the test reaction zone.

    Uses multi-cue scoring (saturation OR local perceptual contrast against pouch background
    plus circularity/compactness) so even pale amber/low-saturation reactions are localized.
    """
    src = bgr_img.copy()
    h, w = src.shape[:2]
    hsv = cv2.cvtColor(src, cv2.COLOR_BGR2HSV)
    mask = np.ones((h, w), dtype=np.uint8) * 255

    if card_corners and len(card_corners) == 4:
        pts = np.array([[p[0] * w, p[1] * h] for p in card_corners], dtype=np.int32)
        x, y, cw, ch = cv2.boundingRect(pts)
        pad = int(0.05 * w)
        cv2.rectangle(mask, (max(0, x - pad), max(0, y - pad)), (min(w, x + cw + pad), min(h, y + ch + pad)), 0, -1)
    else:
        mask[:, : int(w * 0.35)] = 0

    # Restrict away from outer frame edges
    border = np.zeros((h, w), dtype=np.uint8)
    border[int(h * 0.14):int(h * 0.86), int(w * 0.10):int(w * 0.92)] = 255
    valid = (mask > 0) & (border > 0)

    # Cue 1: Moderate/high colour saturation (finds saturated wells cleanly without merging pouch body)
    sat_mask = ((hsv[:, :, 1] > 42) & (hsv[:, :, 2] > 28) & (hsv[:, :, 2] < 245) & valid).astype(np.uint8) * 255
    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    sat_mask = cv2.morphologyEx(sat_mask, cv2.MORPH_OPEN, k_open)
    sat_mask = cv2.morphologyEx(sat_mask, cv2.MORPH_CLOSE, k_open)

    def _pick_best_contour(binary_mask: np.ndarray):
        contours, _ = cv2.findContours(binary_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best_box = None
        best_sc = -1.0
        for cnt in contours:
            area = float(cv2.contourArea(cnt))
            if area < (0.008 * w * h) or area > (0.14 * w * h):
                continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            aspect = bw / max(bh, 1.0)
            if aspect < 0.5 or aspect > 1.9:
                continue
            peri = max(cv2.arcLength(cnt, True), 1.0)
            circularity = min(1.0, (4.0 * np.pi * area) / (peri * peri))
            # Strongly favour compact circular wells over elongated bars or merged boxes
            if circularity < 0.42:
                continue
            sc = (area / (w * h)) * 120.0 * (0.25 + 0.75 * (circularity ** 1.5))
            if sc > best_sc:
                best_sc = sc
                best_box = (bx, by, bw, bh)
        return best_box

    best = _pick_best_contour(sat_mask)

    # Cue 2 fallback: local perceptual contrast (catches very pale/low-saturation wells)
    if best is None:
        rgb_small = cv2.cvtColor(src, cv2.COLOR_BGR2RGB)
        lab_full = rgb_array_to_lab_array(rgb_small)
        bg_pixels = lab_full[valid]
        if len(bg_pixels) > 200:
            bg_med = np.median(bg_pixels, axis=0)
            dist_bg = np.linalg.norm(lab_full - bg_med, axis=2)
            contrast_mask = ((dist_bg > 22.0) & (lab_full[:, :, 0] > 10.0) & (lab_full[:, :, 0] < 92.0) & valid).astype(np.uint8) * 255
            contrast_mask = cv2.morphologyEx(contrast_mask, cv2.MORPH_OPEN, k_open)
            contrast_mask = cv2.morphologyEx(contrast_mask, cv2.MORPH_CLOSE, k_open)
            best = _pick_best_contour(contrast_mask)

    if best:
        bx, by, bw, bh = best
        # Shrink inward toward core reaction liquid to exclude outer meniscus / white ring
        ix = bx + bw * 0.22
        iy = by + bh * 0.22
        iw = bw * 0.56
        ih = bh * 0.56
        return {
            "x": round(max(0.0, ix / w), 4),
            "y": round(max(0.0, iy / h), 4),
            "w": round(max(0.06, min(0.45, iw / w)), 4),
            "h": round(max(0.06, min(0.45, ih / h)), 4),
        }

    return {"x": 0.61, "y": 0.42, "w": 0.14, "h": 0.19}


def extract_roi_color_features(
    bgr_img: np.ndarray,
    bbox: Dict[str, float],
) -> Dict[str, Any]:
    """Crop ROI immutably, suppress glare/shadow/background pixels in CIELAB,
    and report median + trimmed-mean perceptual features plus homogeneity metrics.
    """
    src = bgr_img.copy()
    h, w = src.shape[:2]
    x0 = max(0, min(w - 4, int(bbox["x"] * w)))
    y0 = max(0, min(h - 4, int(bbox["y"] * h)))
    x1 = max(x0 + 4, min(w, int((bbox["x"] + bbox["w"]) * w)))
    y1 = max(y0 + 4, min(h, int((bbox["y"] + bbox["h"]) * h)))

    crop_bgr = src[y0:y1, x0:x1].copy()
    crop_rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
    flat_rgb = crop_rgb.reshape(-1, 3).astype(np.float64)
    flat_lab = rgb_array_to_lab_array(flat_rgb)

    total_pixels = len(flat_lab)
    chroma = np.hypot(flat_lab[:, 1], flat_lab[:, 2])
    glare_mask = (flat_lab[:, 0] > 94.0) & (chroma < 8.0)
    shadow_mask = flat_lab[:, 0] < 6.0
    glare_ratio_roi = float(np.mean(glare_mask))
    shadow_ratio_roi = float(np.mean(shadow_mask))

    valid_mask = (~glare_mask) & (~shadow_mask)
    if valid_mask.sum() < max(16, int(0.15 * total_pixels)):
        valid_mask = np.ones(total_pixels, dtype=bool)

    filtered_lab = flat_lab[valid_mask]
    filtered_rgb = flat_rgb[valid_mask]

    # Robust CIEDE2000 outlier suppression around initial median
    med_lab_init = tuple(float(v) for v in np.median(filtered_lab, axis=0))
    de_from_med = delta_e_2000_batch(filtered_lab, med_lab_init)
    q75, q25 = np.percentile(de_from_med, [75, 25])
    iqr = max(float(q75 - q25), 1.8)
    inlier_mask = de_from_med <= (float(np.median(de_from_med)) + 1.8 * iqr)
    if inlier_mask.sum() >= max(16, int(0.25 * len(filtered_lab))):
        final_lab = filtered_lab[inlier_mask]
        final_rgb = filtered_rgb[inlier_mask]
        final_de = de_from_med[inlier_mask]
    else:
        final_lab = filtered_lab
        final_rgb = filtered_rgb
        final_de = de_from_med

    med_final_rgb = np.median(final_rgb, axis=0)
    med_final_lab = np.median(final_lab, axis=0)
    std_final_lab = np.std(final_lab, axis=0)
    p90_spread_de = float(np.percentile(final_de, 90)) if len(final_de) > 0 else 0.0
    mean_std = float(np.mean(std_final_lab))

    if mean_std <= 6.5 and glare_ratio_roi < 0.08:
        region_quality = "GOOD"
    elif mean_std <= 13.5 and glare_ratio_roi < 0.22:
        region_quality = "MODERATE_VARIANCE"
    else:
        region_quality = "NOISY_BACKGROUND"

    removed_ratio = round(1.0 - (len(final_lab) / max(total_pixels, 1)), 4)

    return {
        "crop_bgr": crop_bgr,
        "sampled_rgb": {
            "r": round(float(med_final_rgb[0]), 2),
            "g": round(float(med_final_rgb[1]), 2),
            "b": round(float(med_final_rgb[2]), 2),
        },
        "sampled_lab": {
            "L": round(float(med_final_lab[0]), 3),
            "a": round(float(med_final_lab[1]), 3),
            "b": round(float(med_final_lab[2]), 3),
        },
        "sampled_lch": lab_to_lch(float(med_final_lab[0]), float(med_final_lab[1]), float(med_final_lab[2])),
        "std_lab": {
            "L": round(float(std_final_lab[0]), 3),
            "a": round(float(std_final_lab[1]), 3),
            "b": round(float(std_final_lab[2]), 3),
        },
        "p90_spread_delta_e": round(p90_spread_de, 3),
        "glare_ratio_roi": round(glare_ratio_roi, 4),
        "shadow_ratio_roi": round(shadow_ratio_roi, 4),
        "pixel_count_used": int(len(final_lab)),
        "total_pixels": int(total_pixels),
        "background_removed_ratio": removed_ratio,
        "region_quality_status": region_quality,
    }


def classify_reaction(
    measured_lab: Dict[str, float],
    measured_rgb: Dict[str, float],
    quality_report: Dict[str, Any],
    calibration_report: Dict[str, Any],
    region_report: Dict[str, Any],
    profile_version_info: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Configurable perceptual colorimetric analysis engine with decomposed uncertainty budget.

    Never forces binary outcomes when quality, calibration, profile validation,
    or boundary margins are insufficient.
    """
    warnings: List[Dict[str, str]] = [dict(w) for w in quality_report.get("warnings", [])]
    warnings.extend(dict(w) for w in calibration_report.get("warnings", []))

    img_status = quality_report.get("status", "FAIL")
    cal_status = calibration_report.get("calibration_quality", "FAILED")

    if not profile_version_info:
        classifier_mode = "NO_PROFILE_MANUAL"
        thresholds_source = "NO_PROFILE_ASSIGNED"
    elif profile_version_info.get("validation_status") == "VALIDATED_APPROVED":
        classifier_mode = "VALIDATED_PROFILE"
        thresholds_source = "EXTERNALLY_VALIDATED_PROFILE"
    else:
        classifier_mode = "DEMONSTRATION_SYNTHETIC"
        thresholds_source = "UNVALIDATED_SYNTHETIC_DEMO_HEURISTICS"

    # Rule 1: Blocking image quality -> INVALID IMAGE
    if quality_report.get("is_blocking", False) or img_status == "FAIL":
        return {
            "outcome": "INVALID IMAGE",
            "classifier_mode": classifier_mode,
            "thresholds_source": thresholds_source,
            "algorithm_version": ALGORITHM_VERSION,
            "confidence_score": None,
            "uncertainty_score": 1.0,
            "uncertainty_components": {
                "image_quality_term": 1.0,
                "calibration_residual_term": None,
                "roi_homogeneity_term": None,
                "boundary_proximity_term": None,
                "category_ambiguity_term": None,
                "note": "Score is blocked because primary image quality failed minimum capture checks.",
            },
            "image_quality_status": img_status,
            "calibration_status": cal_status,
            "measured_lab": measured_lab,
            "measured_rgb": measured_rgb,
            "reference_comparisons": [],
            "decision_rationale": (
                "Automated classification blocked due to insufficient image quality "
                "(e.g., severe blur, extreme exposure, or low resolution). Recapture required."
            ),
            "scientific_disclaimer": SCIENTIFIC_DISCLAIMER,
            "warnings": warnings,
        }

    # Rule 2: Missing/failed calibration -> INCONCLUSIVE
    if not calibration_report.get("card_detected") or cal_status == "FAILED":
        warnings.append({
            "code": "CALIBRATION_REQUIRED",
            "severity": "CRITICAL",
            "message": "Reference colour card calibration failed or was missing.",
            "remediation": "Manually align the 4 card corners or recapture with the reference card inside the frame.",
        })
        return {
            "outcome": "INCONCLUSIVE",
            "classifier_mode": classifier_mode,
            "thresholds_source": thresholds_source,
            "algorithm_version": ALGORITHM_VERSION,
            "confidence_score": None,
            "uncertainty_score": 0.95,
            "uncertainty_components": {
                "image_quality_term": 0.1 if img_status == "PASS" else 0.35,
                "calibration_residual_term": 1.0,
                "roi_homogeneity_term": None,
                "boundary_proximity_term": None,
                "category_ambiguity_term": None,
                "note": "Uncompensated ambient illumination prevents reliable CIELAB comparison.",
            },
            "image_quality_status": img_status,
            "calibration_status": cal_status,
            "measured_lab": measured_lab,
            "measured_rgb": measured_rgb,
            "reference_comparisons": [],
            "decision_rationale": (
                "Perceptual colour classification cannot proceed safely because the reference colour card "
                "was not reliably detected or calibration residual ΔE00 exceeded safe tolerance. "
                "Result is preserved as INCONCLUSIVE."
            ),
            "scientific_disclaimer": SCIENTIFIC_DISCLAIMER,
            "warnings": warnings,
        }

    # Rule 3: No configured profile or target clusters
    params = (profile_version_info or {}).get("classification_parameters", {})
    outcome_refs = params.get("outcome_reference_lab", [])
    if not profile_version_info or not outcome_refs:
        warnings.append({
            "code": "NO_VALIDATED_CLASSIFICATION_PROFILE",
            "severity": "WARNING",
            "message": "No automated colorimetric reference boundaries are configured for this kit.",
            "remediation": "Submit captured colour measurements for manual forensic review.",
        })
        return {
            "outcome": "MANUAL REVIEW REQUIRED",
            "classifier_mode": classifier_mode,
            "thresholds_source": thresholds_source,
            "algorithm_version": ALGORITHM_VERSION,
            "confidence_score": None,
            "uncertainty_score": 0.9,
            "uncertainty_components": {
                "image_quality_term": 0.1 if img_status == "PASS" else 0.3,
                "calibration_residual_term": 0.15 if cal_status == "GOOD" else 0.35,
                "roi_homogeneity_term": None,
                "boundary_proximity_term": 1.0,
                "category_ambiguity_term": 1.0,
                "note": "No decision boundaries configured for the selected kit profile.",
            },
            "image_quality_status": img_status,
            "calibration_status": cal_status,
            "measured_lab": measured_lab,
            "measured_rgb": measured_rgb,
            "reference_comparisons": [],
            "decision_rationale": (
                "Colour measurements were extracted and calibrated, but no approved reference decision "
                "profile is assigned to this kit. Manual review is required."
            ),
            "scientific_disclaimer": SCIENTIFIC_DISCLAIMER,
            "warnings": warnings,
        }

    if classifier_mode == "DEMONSTRATION_SYNTHETIC":
        warnings.append({
            "code": "DEMO_SYNTHETIC_PROFILE",
            "severity": "INFO",
            "message": (
                "Classification uses a SYNTHETIC DEMONSTRATION profile for prototype evaluation only. "
                "It is NOT scientifically validated against real field reagents."
            ),
            "remediation": "Replace with formally validated laboratory reference profiles prior to field use.",
        })

    # Compute CIEDE2000 (ΔE00) distance to each configured outcome cluster
    obs_lab_tuple = (measured_lab["L"], measured_lab["a"], measured_lab["b"])
    comparisons: List[Dict[str, Any]] = []
    for ref in outcome_refs:
        ref_lab = ref["lab"]
        ref_tuple = (float(ref_lab["L"]), float(ref_lab["a"]), float(ref_lab["b"]))
        de00 = delta_e_2000(obs_lab_tuple, ref_tuple)
        max_de = float(ref.get("max_delta_e", 18.0))
        comparisons.append({
            "outcome_label": ref["outcome"],
            "description": ref.get("description", ""),
            "reference_lab": ref_lab,
            "reference_rgb": ref.get("rgb"),
            "delta_e_2000": de00,
            "max_delta_e_threshold": max_de,
            "within_boundary": de00 <= max_de,
        })

    comparisons.sort(key=lambda c: c["delta_e_2000"])
    best = comparisons[0]
    second = comparisons[1] if len(comparisons) > 1 else None

    min_margin = float(params.get("min_ambiguity_margin_de", 5.0))
    min_confidence = float(params.get("min_confidence_for_auto", 0.55))
    margin = round((second["delta_e_2000"] - best["delta_e_2000"]), 3) if second else 30.0

    # Decomposed heuristic uncertainty budget (0 = low uncertainty, 1 = high uncertainty)
    # Explicitly NOT a calibrated Bayesian probability!
    eff_cal_de = calibration_report.get("loo_mean_delta_e_after")
    if eff_cal_de is None:
        eff_cal_de = calibration_report.get("mean_delta_e_after") or 0.0
    cal_u = min(1.0, float(eff_cal_de) / 18.0)

    roi_spread = float(region_report.get("p90_spread_delta_e") or 0.0)
    roi_u = min(1.0, roi_spread / 20.0)
    if region_report.get("glare_ratio_roi", 0.0) > 0.12:
        roi_u = min(1.0, roi_u + 0.25)

    boundary_u = min(1.0, best["delta_e_2000"] / max(best["max_delta_e_threshold"] * 1.25, 1.0))
    ambiguity_u = max(0.0, min(1.0, 1.0 - (margin / max(min_margin * 2.5, 1.0))))
    img_u = 0.05 if img_status == "PASS" else 0.25

    combined_u = round(max(0.04, min(0.98, 0.28 * boundary_u + 0.24 * ambiguity_u + 0.22 * cal_u + 0.14 * roi_u + 0.12 * img_u)), 3)
    confidence = round(max(0.02, 1.0 - combined_u), 3)

    if region_report.get("region_quality_status") == "NOISY_BACKGROUND":
        warnings.append({
            "code": "NOISY_ROI",
            "severity": "WARNING",
            "message": "High colour variance or glare inside the selected reaction region.",
            "remediation": "Tighten the ROI boundary around the uniform reaction zone.",
        })

    if not best["within_boundary"]:
        outcome = "INCONCLUSIVE"
        rationale = (
            f"Measured colour CIELAB({measured_lab['L']:.1f}, {measured_lab['a']:.1f}, {measured_lab['b']:.1f}) "
            f"lies outside all configured reference boundaries (nearest: {best['outcome_label']} at "
            f"ΔE00={best['delta_e_2000']:.2f} > limit {best['max_delta_e_threshold']:.1f}). "
            f"Preserved as INCONCLUSIVE."
        )
    elif second and margin < min_margin:
        outcome = "MANUAL REVIEW REQUIRED"
        rationale = (
            f"Ambiguous intermediate reaction: distance to {best['outcome_label']} (ΔE00={best['delta_e_2000']:.2f}) "
            f"and {second['outcome_label']} (ΔE00={second['delta_e_2000']:.2f}) differ by only ΔE00={margin:.2f} "
            f"(< required margin {min_margin:.1f}). Manual forensic review required."
        )
    elif cal_status == "POOR" or region_report.get("region_quality_status") == "NOISY_BACKGROUND" or confidence < min_confidence:
        outcome = "MANUAL REVIEW REQUIRED"
        rationale = (
            f"Nearest profile match is {best['outcome_label']} (ΔE00={best['delta_e_2000']:.2f}), "
            f"but calibration quality ({cal_status}), ROI homogeneity ({region_report.get('region_quality_status', 'UNKNOWN')}), "
            f"or composite score ({confidence:.2f}) is below automated reporting safety floor ({min_confidence:.2f}). "
            f"Manual review required."
        )
    else:
        outcome = best["outcome_label"]
        rationale = (
            f"Calibrated ROI CIELAB({measured_lab['L']:.1f}, {measured_lab['a']:.1f}, {measured_lab['b']:.1f}) "
            f"matched the configured '{classifier_mode}' reference profile '{outcome}' with "
            f"ΔE00={best['delta_e_2000']:.2f} (limit ≤ {best['max_delta_e_threshold']:.1f}) and "
            f"separation margin ΔE00={margin:.2f} from the next nearest category."
        )

    return {
        "outcome": outcome,
        "classifier_mode": classifier_mode,
        "thresholds_source": thresholds_source,
        "algorithm_version": ALGORITHM_VERSION,
        "confidence_score": confidence,
        "uncertainty_score": combined_u,
        "uncertainty_components": {
            "image_quality_term": round(img_u, 3),
            "calibration_residual_term": round(cal_u, 3),
            "roi_homogeneity_term": round(roi_u, 3),
            "boundary_proximity_term": round(boundary_u, 3),
            "category_ambiguity_term": round(ambiguity_u, 3),
            "note": "Composite heuristic uncertainty index (NOT a calibrated statistical probability).",
        },
        "image_quality_status": img_status,
        "calibration_status": cal_status,
        "measured_lab": measured_lab,
        "measured_rgb": measured_rgb,
        "reference_comparisons": comparisons,
        "decision_rationale": rationale,
        "scientific_disclaimer": SCIENTIFIC_DISCLAIMER,
        "warnings": warnings,
    }
