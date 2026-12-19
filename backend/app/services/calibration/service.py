"""Reference colour card detection, homography rectification, linear-light colour calibration,
and Leave-One-Out (LOO) cross-validation ΔE00 reporting.

IMMUTABILITY & REPRODUCIBILITY:
- Never modifies the input image buffer in place; copies input immediately and records SHA-256.
- Performs colour correction in **linear sRGB** (physically additive/multiplicative light space),
  then encodes back to sRGB for the separate calibrated analysis copy.
- Records exact pipeline version, homography matrix, matrix condition number, orientation rotation,
  in-sample ΔE00, AND Leave-One-Out (out-of-sample) ΔE00 for scientific honesty.
"""

import hashlib
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.services.image_processing.color_math import (
    delta_e_2000,
    estimate_cct_mccamy,
    linear_to_srgb,
    rgb_to_lab,
    srgb_to_linear,
)

CALIBRATION_PIPELINE_VERSION = "nirikshak-calibration-v2.0.0"

DEFAULT_CALIBRATION_CONFIG: Dict[str, Any] = {
    "ridge_alpha_linear": 0.02,
    "ridge_alpha_bias": 0.008,
    "max_matrix_condition_number": 35.0,
    "max_abs_gain": 3.2,
    "von_kries_gain_bounds": [0.4, 2.5],
    "delta_e_good_mean": 4.5,
    "delta_e_good_max": 8.5,
    "delta_e_acceptable_mean": 9.0,
    "delta_e_acceptable_max": 16.0,
    "delta_e_poor_mean": 18.0,
    "validation_note": "Heuristic prototype thresholds — calibrate empirically on target reference card stock.",
}


def _array_digest(arr: np.ndarray) -> str:
    h = hashlib.sha256()
    h.update(str(arr.shape).encode("ascii"))
    h.update(str(arr.dtype).encode("ascii"))
    h.update(np.ascontiguousarray(arr).tobytes())
    return h.hexdigest()


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Order 4 corner points as [top-left, top-right, bottom-right, bottom-left]."""
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _quad_iou(q1: np.ndarray, q2: np.ndarray, h: int, w: int) -> float:
    m1 = np.zeros((h, w), dtype=np.uint8)
    m2 = np.zeros((h, w), dtype=np.uint8)
    cv2.fillConvexPoly(m1, q1.astype(np.int32), 1)
    cv2.fillConvexPoly(m2, q2.astype(np.int32), 1)
    inter = float(np.logical_and(m1, m2).sum())
    union = float(np.logical_or(m1, m2).sum())
    return inter / max(union, 1.0)


def _check_quad_angles(quad: np.ndarray) -> bool:
    """Reject degenerate/skewed slivers where interior corner angles stray too far from 90°."""
    for i in range(4):
        p_prev = quad[(i - 1) % 4]
        p_curr = quad[i]
        p_next = quad[(i + 1) % 4]
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        n1, n2 = float(np.linalg.norm(v1)), float(np.linalg.norm(v2))
        if n1 < 18.0 or n2 < 18.0:
            return False
        cos_ang = np.clip(float(np.dot(v1, v2) / (n1 * n2)), -1.0, 1.0)
        deg = float(np.degrees(np.arccos(cos_ang)))
        if deg < 42.0 or deg > 138.0:
            return False
    return True


def _score_candidate_quad(bgr_img: np.ndarray, quad: np.ndarray, img_area: float) -> Optional[float]:
    h, w = bgr_img.shape[:2]
    area = float(cv2.contourArea(quad))
    if area < 0.035 * img_area or area > 0.68 * img_area:
        return None
    if not _check_quad_angles(quad):
        return None

    qw = max(np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[2] - quad[3]))
    qh = max(np.linalg.norm(quad[3] - quad[0]), np.linalg.norm(quad[2] - quad[1]))
    if qh < 1e-3:
        return None
    aspect = qw / qh
    if not ((0.22 <= aspect <= 0.88) or (1.12 <= aspect <= 4.5)):
        return None

    x_min, y_min = quad[:, 0].min(), quad[:, 1].min()
    x_max, y_max = quad[:, 0].max(), quad[:, 1].max()
    if x_min < w * 0.01 and y_min < h * 0.01 and x_max > w * 0.99 and y_max > h * 0.99:
        return None

    # Canonical check warp (portrait 3x2 grid)
    dst_chk = np.array([[0, 0], [179, 0], [179, 269], [0, 269]], dtype=np.float32)
    H_chk = cv2.getPerspectiveTransform(quad, dst_chk)
    warp_chk = cv2.warpPerspective(bgr_img, H_chk, (180, 270))
    gray_chk = cv2.cvtColor(warp_chk, cv2.COLOR_BGR2GRAY)

    # Dark outer fiducial frame requirement (relative to overall scene brightness so dark/bright shots adapt!)
    scene_med = float(np.median(cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY)))
    border_pixels = np.concatenate([
        gray_chk[:6, :].ravel(),
        gray_chk[-6:, :].ravel(),
        gray_chk[:, :6].ravel(),
        gray_chk[:, -6:].ravel(),
    ])
    border_med = float(np.median(border_pixels))
    border_limit = max(92.0, scene_med * 0.52)
    if border_med > border_limit:
        return None

    # Verify multi-patch colour diversity across the 2x3 grid (rejects single-well pouches)
    cell_labs = []
    for r in range(3):
        for c in range(2):
            y0, y1 = int((r + 0.30) * 90), int((r + 0.70) * 90)
            x0, x1 = int((c + 0.30) * 90), int((c + 0.70) * 90)
            patch_bgr = warp_chk[y0:y1, x0:x1]
            med_bgr = np.median(patch_bgr.reshape(-1, 3), axis=0)
            cell_labs.append(rgb_to_lab(float(med_bgr[2]), float(med_bgr[1]), float(med_bgr[0])))

    L_vals = [c[0] for c in cell_labs]
    chromas = [float(np.hypot(c[1], c[2])) for c in cell_labs]
    high_chroma_count = sum(1 for ch in chromas if ch > 22.0)
    if (max(L_vals) - min(L_vals)) < 38.0 or high_chroma_count < 2:
        return None

    pairwise_dist = sum(
        float(np.linalg.norm(np.array(cell_labs[i]) - np.array(cell_labs[j])))
        for i in range(len(cell_labs)) for j in range(i + 1, len(cell_labs))
    )
    # Slight bonus for crisp darker border contrast
    border_contrast_bonus = max(0.0, (scene_med - border_med) * 0.4)
    return pairwise_dist + (area / img_area) * 120.0 + border_contrast_bonus


def detect_reference_card_corners(bgr_img: np.ndarray) -> Optional[List[List[float]]]:
    """Multi-strategy automatic detection of a dark-bordered reference colour card.

    Combines multi-threshold Canny edge detection and adaptive dark-frame thresholding,
    followed by sub-pixel corner refinement (`cv2.cornerSubPix`).
    """
    h, w = bgr_img.shape[:2]
    gray = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    img_area = float(w * h)

    edge_maps = [
        cv2.morphologyEx(cv2.Canny(blur, 35, 120), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))),
        cv2.morphologyEx(cv2.Canny(blur, 20, 75), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))),
        cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 8),
    ]

    candidates: List[Tuple[float, np.ndarray]] = []
    for emap in edge_maps:
        contours, _ = cv2.findContours(emap, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < 0.035 * img_area or area > 0.68 * img_area:
                continue
            peri = cv2.arcLength(cnt, True)
            for eps in (0.025, 0.04):
                approx = cv2.approxPolyDP(cnt, eps * peri, True)
                if len(approx) != 4 or not cv2.isContourConvex(approx):
                    continue
                quad = _order_quad_points(approx.reshape(4, 2).astype(np.float32))
                # Deduplicate overlapping detections
                if any(_quad_iou(quad, prev_q, h, w) > 0.85 for _, prev_q in candidates):
                    continue
                score = _score_candidate_quad(bgr_img, quad, img_area)
                if score is not None:
                    candidates.append((score, quad))
                    break

    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    best = candidates[0][1].copy()

    # Sub-pixel corner refinement for tighter homography
    try:
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 0.05)
        refined = cv2.cornerSubPix(gray, best.reshape(-1, 1, 2), (5, 5), (-1, -1), criteria)
        refined_pts = _order_quad_points(refined.reshape(4, 2).astype(np.float32))
        if np.max(np.linalg.norm(refined_pts - best, axis=1)) <= 6.0:
            best = refined_pts
    except Exception:
        pass

    return [[round(float(np.clip(p[0] / w, 0.0, 1.0)), 4), round(float(np.clip(p[1] / h, 0.0, 1.0)), 4)] for p in best]


def _extract_patch_samples(warped_bgr: np.ndarray, patch_count: int) -> List[Dict[str, float]]:
    """Sample inner 44% of each patch cell using robust median RGB to reject borders/glare."""
    wh, ww = warped_bgr.shape[:2]
    if patch_count == 6 and ww >= wh * 0.55 and ww <= wh * 1.15:
        rows, cols = 3, 2
    elif patch_count == 6 and ww > wh * 1.15:
        rows, cols = 2, 3
    else:
        rows, cols = patch_count, 1

    cell_h = wh / float(rows)
    cell_w = ww / float(cols)
    samples: List[Dict[str, float]] = []

    idx = 0
    for r in range(rows):
        for c in range(cols):
            if idx >= patch_count:
                break
            x0 = int((c + 0.28) * cell_w)
            x1 = int((c + 0.72) * cell_w)
            y0 = int((r + 0.28) * cell_h)
            y1 = int((r + 0.72) * cell_h)
            crop = warped_bgr[max(0, y0):min(wh, y1), max(0, x0):min(ww, x1)]
            if crop.size == 0:
                samples.append({"r": 128.0, "g": 128.0, "b": 128.0, "std_rgb": 0.0})
            else:
                flat_bgr = crop.reshape(-1, 3).astype(np.float64)
                med_bgr = np.median(flat_bgr, axis=0)
                # Exclude extreme specular pixel dots inside patch
                dists = np.linalg.norm(flat_bgr - med_bgr, axis=1)
                inliers = flat_bgr[dists <= (np.median(dists) + 2.0 * max(float(np.std(dists)), 2.5))]
                use = inliers if len(inliers) >= 9 else flat_bgr
                med_u = np.median(use, axis=0)
                std_u = float(np.mean(np.std(use, axis=0)))
                samples.append({
                    "r": round(float(med_u[2]), 2),
                    "g": round(float(med_u[1]), 2),
                    "b": round(float(med_u[0]), 2),
                    "std_rgb": round(std_u, 2),
                })
            idx += 1
    return samples


def _match_orientation(
    warped_bgr: np.ndarray,
    expected_rgb_arr: np.ndarray,
    patch_count: int,
) -> Tuple[np.ndarray, int, List[Dict[str, float]]]:
    """Check 0° and 180° orientation so an upside-down card does not invert patches."""
    best_deg = 0
    best_warped = warped_bgr
    best_samples = _extract_patch_samples(warped_bgr, patch_count)
    exp_norm = expected_rgb_arr / np.maximum(np.mean(expected_rgb_arr, axis=0), 1.0)

    def _err(samples: List[Dict[str, float]]) -> float:
        obs = np.array([[s["r"], s["g"], s["b"]] for s in samples], dtype=np.float64)
        obs_norm = obs / np.maximum(np.mean(obs, axis=0), 1.0)
        return float(np.mean(np.linalg.norm(obs_norm - exp_norm, axis=1)))

    best_err = _err(best_samples)
    rot180 = cv2.rotate(warped_bgr, cv2.ROTATE_180)
    s180 = _extract_patch_samples(rot180, patch_count)
    err180 = _err(s180)
    if err180 < best_err * 0.85:
        best_deg = 180
        best_warped = rot180
        best_samples = s180

    return best_warped, best_deg, best_samples


def _fit_linear_color_correction(
    obs_srgb: np.ndarray,
    exp_srgb: np.ndarray,
    cfg: Dict[str, Any],
) -> Tuple[np.ndarray, np.ndarray, str, float]:
    """Fit ridge-regularized 3x3 affine colour correction matrix in **linear sRGB** space.

    Falls back to bounded diagonal von-Kries white-balance scaling if the matrix is
    ill-conditioned or produces excessive channel gains.
    Returns (M_3x3, bias_3, method_name, condition_number).
    """
    obs_lin = srgb_to_linear(obs_srgb / 255.0)
    exp_lin = srgb_to_linear(exp_srgb / 255.0)
    n = obs_lin.shape[0]
    X = np.hstack([obs_lin, np.ones((n, 1), dtype=np.float64)])
    reg = np.diag([
        cfg["ridge_alpha_linear"],
        cfg["ridge_alpha_linear"],
        cfg["ridge_alpha_linear"],
        cfg["ridge_alpha_bias"],
    ])
    A = X.T @ X + reg
    cond = float(np.linalg.cond(A))
    theta = np.linalg.solve(A, X.T @ exp_lin)
    M = theta[:3, :]
    bias = theta[3, :]

    if (
        not np.all(np.isfinite(M))
        or cond > cfg["max_matrix_condition_number"]
        or np.any(np.abs(M) > cfg["max_abs_gain"])
    ):
        lo, hi = cfg["von_kries_gain_bounds"]
        gains = np.clip(
            np.mean(exp_lin, axis=0) / np.maximum(np.mean(obs_lin, axis=0), 1e-4),
            lo,
            hi,
        )
        return np.diag(gains), np.zeros(3, dtype=np.float64), "VON_KRIES_DIAGONAL_LINEAR", round(cond, 2)

    return M, bias, "AFFINE_3X3_LINEAR_SRGB", round(cond, 2)


def _apply_linear_correction(bgr_img: np.ndarray, M: np.ndarray, bias: np.ndarray) -> np.ndarray:
    """Apply affine transformation strictly in linear sRGB space and re-encode to sRGB uint8."""
    rgb = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB).astype(np.float64) / 255.0
    lin = srgb_to_linear(rgb)
    corrected_lin = np.clip(lin @ M + bias, 0.0, 1.0)
    corrected_srgb = (np.clip(linear_to_srgb(corrected_lin), 0.0, 1.0) * 255.0).round().astype(np.uint8)
    return cv2.cvtColor(corrected_srgb, cv2.COLOR_RGB2BGR)


def _leave_one_out_delta_e(
    obs_srgb: np.ndarray,
    exp_srgb: np.ndarray,
    exp_labs: List[Tuple[float, float, float]],
    cfg: Dict[str, Any],
) -> Optional[float]:
    """Leave-One-Out (LOO) cross-validation ΔE00 — measures true out-of-sample generalization."""
    n = obs_srgb.shape[0]
    if n < 5:
        return None
    loo_errors: List[float] = []
    for i in range(n):
        mask = np.ones(n, dtype=bool)
        mask[i] = False
        M_i, b_i, _, _ = _fit_linear_color_correction(obs_srgb[mask], exp_srgb[mask], cfg)
        pred_lin = np.clip(srgb_to_linear(obs_srgb[i : i + 1] / 255.0) @ M_i + b_i, 0.0, 1.0)
        pred_srgb = np.clip(linear_to_srgb(pred_lin)[0] * 255.0, 0.0, 255.0)
        pred_lab = rgb_to_lab(float(pred_srgb[0]), float(pred_srgb[1]), float(pred_srgb[2]))
        loo_errors.append(delta_e_2000(pred_lab, exp_labs[i]))
    return round(float(np.mean(loo_errors)), 3)


def _estimate_tilt_severity(src_pts: np.ndarray) -> str:
    top_w = float(np.linalg.norm(src_pts[1] - src_pts[0]))
    bot_w = float(np.linalg.norm(src_pts[2] - src_pts[3]))
    left_h = float(np.linalg.norm(src_pts[3] - src_pts[0]))
    right_h = float(np.linalg.norm(src_pts[2] - src_pts[1]))
    ratio = max(top_w / max(bot_w, 1.0), bot_w / max(top_w, 1.0), left_h / max(right_h, 1.0), right_h / max(left_h, 1.0))
    if ratio < 1.08:
        return "LOW"
    if ratio < 1.22:
        return "MODERATE"
    return "HIGH"


def calibrate_image(
    bgr_img: np.ndarray,
    reference_patches: List[Dict[str, Any]],
    manual_corners: Optional[List[List[float]]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run reproducible reference colour card calibration without mutating the original image."""
    cfg = {**DEFAULT_CALIBRATION_CONFIG, **(config or {})}
    # Immutable defensive copy + SHA-256 integrity guard
    src_bgr = bgr_img.copy()
    input_sha256 = _array_digest(src_bgr)
    h, w = src_bgr.shape[:2]
    warnings: List[Dict[str, str]] = []

    cal_patches = [p for p in reference_patches if p.get("role", "").startswith("calibration")]
    if not cal_patches:
        cal_patches = list(reference_patches)
    expected_count = len(cal_patches)

    if expected_count < 3:
        return {
            "pipeline_version": CALIBRATION_PIPELINE_VERSION,
            "input_array_sha256": input_sha256,
            "card_detected": False,
            "detection_mode": "MANUAL_CORNERS" if manual_corners else "AUTO",
            "card_corners": manual_corners,
            "patches_detected_count": 0,
            "patches_expected_count": expected_count,
            "observed_patches": [],
            "mean_delta_e_before": None,
            "mean_delta_e_after": None,
            "loo_mean_delta_e_after": None,
            "max_delta_e_after": None,
            "calibration_quality": "FAILED",
            "illumination_summary": {"status": "INSUFFICIENT_REFERENCE_PATCHES"},
            "correction_matrix": None,
            "warnings": [{
                "code": "PROFILE_PATCHES_MISSING",
                "severity": "CRITICAL",
                "message": "Reference profile does not define at least 3 calibration colour patches.",
                "remediation": "Configure a valid reference card profile before running calibration.",
            }],
            "calibrated_bgr": None,
        }

    if manual_corners and len(manual_corners) == 4:
        corners_norm = manual_corners
        detection_mode = "MANUAL_CORNERS"
    else:
        corners_norm = detect_reference_card_corners(src_bgr)
        detection_mode = "AUTO"

    if not corners_norm:
        return {
            "pipeline_version": CALIBRATION_PIPELINE_VERSION,
            "input_array_sha256": input_sha256,
            "card_detected": False,
            "detection_mode": detection_mode,
            "card_corners": None,
            "patches_detected_count": 0,
            "patches_expected_count": expected_count,
            "observed_patches": [],
            "mean_delta_e_before": None,
            "mean_delta_e_after": None,
            "loo_mean_delta_e_after": None,
            "max_delta_e_after": None,
            "calibration_quality": "FAILED",
            "illumination_summary": {"status": "CARD_NOT_DETECTED"},
            "correction_matrix": None,
            "warnings": [{
                "code": "REFERENCE_CARD_NOT_FOUND",
                "severity": "CRITICAL",
                "message": "Could not automatically locate the reference colour card in the frame.",
                "remediation": "Drag the 4 manual corner markers onto the card border or recapture with the card clearly visible.",
            }],
            "calibrated_bgr": None,
        }

    src_pts = _order_quad_points(np.array([[p[0] * w, p[1] * h] for p in corners_norm], dtype=np.float32))
    tilt_severity = _estimate_tilt_severity(src_pts)
    if tilt_severity == "HIGH":
        warnings.append({
            "code": "HIGH_PERSPECTIVE_TILT",
            "severity": "WARNING",
            "message": "Noticeable camera tilt detected relative to the reference card. Homography rectified, but specular shifts may occur.",
            "remediation": "Hold camera parallel to the card and reaction pouch during recapture.",
        })

    if expected_count == 6:
        est_w = np.linalg.norm(src_pts[1] - src_pts[0])
        est_h = np.linalg.norm(src_pts[3] - src_pts[0])
        dst_w, dst_h = (360, 240) if est_w > est_h * 1.15 else (240, 360)
    else:
        dst_w, dst_h = 160, 80 * expected_count

    dst_pts = np.array([[0, 0], [dst_w - 1, 0], [dst_w - 1, dst_h - 1], [0, dst_h - 1]], dtype=np.float32)
    H = cv2.getPerspectiveTransform(src_pts, dst_pts)
    warped = cv2.warpPerspective(src_bgr, H, (dst_w, dst_h), flags=cv2.INTER_LINEAR)

    exp_rgb_arr = np.array(
        [[p["expected_r"], p["expected_g"], p["expected_b"]] for p in cal_patches],
        dtype=np.float64,
    )
    exp_labs = [(float(p["expected_l"]), float(p["expected_a"]), float(p["expected_b_lab"])) for p in cal_patches]

    # Automatic 0° / 180° orientation detection
    warped_oriented, rot_deg, raw_samples = _match_orientation(warped, exp_rgb_arr, expected_count)
    if rot_deg == 180:
        warnings.append({
            "code": "CARD_ROTATED_180_CORRECTED",
            "severity": "INFO",
            "message": "Reference colour card appeared upside-down (180°) and was automatically re-oriented for patch matching.",
            "remediation": "Keep reference card upright for consistent framing.",
        })

    obs_rgb_arr = np.array([[s["r"], s["g"], s["b"]] for s in raw_samples], dtype=np.float64)

    # Fit correction in linear sRGB space
    M, bias, method_name, mat_cond = _fit_linear_color_correction(obs_rgb_arr, exp_rgb_arr, cfg)
    calibrated_bgr = _apply_linear_correction(src_bgr, M, bias)

    warped_after = cv2.warpPerspective(calibrated_bgr, H, (dst_w, dst_h), flags=cv2.INTER_LINEAR)
    if rot_deg == 180:
        warped_after = cv2.rotate(warped_after, cv2.ROTATE_180)
    after_samples = _extract_patch_samples(warped_after, expected_count)

    # Leave-one-out out-of-sample ΔE00 check
    loo_de = _leave_one_out_delta_e(obs_rgb_arr, exp_rgb_arr, exp_labs, cfg)

    observed_patch_report: List[Dict[str, Any]] = []
    de_before_list: List[float] = []
    de_after_list: List[float] = []
    for i, patch in enumerate(cal_patches):
        before_s = raw_samples[i]
        after_s = after_samples[i]
        before_lab = rgb_to_lab(before_s["r"], before_s["g"], before_s["b"])
        after_lab = rgb_to_lab(after_s["r"], after_s["g"], after_s["b"])
        de_b = delta_e_2000(before_lab, exp_labs[i])
        de_a = delta_e_2000(after_lab, exp_labs[i])
        de_before_list.append(de_b)
        de_after_list.append(de_a)
        observed_patch_report.append({
            "patch_code": patch["patch_code"],
            "label": patch["label"],
            "expected_rgb": {"r": patch["expected_r"], "g": patch["expected_g"], "b": patch["expected_b"]},
            "observed_rgb_before": {"r": before_s["r"], "g": before_s["g"], "b": before_s["b"]},
            "observed_rgb_after": {"r": after_s["r"], "g": after_s["g"], "b": after_s["b"]},
            "patch_noise_std_rgb": before_s.get("std_rgb", 0.0),
            "expected_lab": {"L": exp_labs[i][0], "a": exp_labs[i][1], "b": exp_labs[i][2]},
            "observed_lab_before": {"L": before_lab[0], "a": before_lab[1], "b": before_lab[2]},
            "observed_lab_after": {"L": after_lab[0], "a": after_lab[1], "b": after_lab[2]},
            "delta_e_before": de_b,
            "delta_e_after": de_a,
        })

    mean_de_before = round(float(np.mean(de_before_list)), 3)
    mean_de_after = round(float(np.mean(de_after_list)), 3)
    max_de_after = round(float(np.max(de_after_list)), 3)

    # Judge quality conservatively using the worse of in-sample mean and LOO error (if available)
    effective_de = max(mean_de_after, loo_de) if loo_de is not None else mean_de_after

    if method_name == "VON_KRIES_DIAGONAL_LINEAR":
        warnings.append({
            "code": "CALIBRATION_FALLBACK_VON_KRIES",
            "severity": "INFO",
            "message": f"Used bounded linear von-Kries white-balance fallback (matrix cond={mat_cond:.1f}) to prevent unstable colour extrapolation.",
            "remediation": "Improve lighting balance and verify card corner alignment.",
        })

    rgb_ratio = np.mean(exp_rgb_arr, axis=0) / np.maximum(np.mean(obs_rgb_arr, axis=0), 1.0)
    obs_mean = np.mean(obs_rgb_arr, axis=0)
    est_cct = estimate_cct_mccamy(float(obs_mean[0]), float(obs_mean[1]), float(obs_mean[2]))
    if rgb_ratio[0] > rgb_ratio[2] * 1.12:
        cast_label = "Cool / bluish ambient light compensated"
    elif rgb_ratio[2] > rgb_ratio[0] * 1.12:
        cast_label = "Warm / tungsten ambient cast compensated"
    else:
        cast_label = "Near-neutral illumination"

    if effective_de <= cfg["delta_e_good_mean"] and max_de_after <= cfg["delta_e_good_max"]:
        cal_quality = "GOOD"
    elif effective_de <= cfg["delta_e_acceptable_mean"] and max_de_after <= cfg["delta_e_acceptable_max"]:
        cal_quality = "ACCEPTABLE"
        warnings.append({
            "code": "CALIBRATION_MODERATE_ERROR",
            "severity": "WARNING",
            "message": f"Residual colour error after calibration is moderate (in-sample ΔE00={mean_de_after:.2f}, LOO ΔE00={loo_de if loo_de is not None else 'N/A'}).",
            "remediation": "Verify corner placement or recapture under even diffuse lighting.",
        })
    elif effective_de <= cfg["delta_e_poor_mean"]:
        cal_quality = "POOR"
        warnings.append({
            "code": "CALIBRATION_POOR_QUALITY",
            "severity": "WARNING",
            "message": f"High residual calibration error (ΔE00={mean_de_after:.2f}, LOO={loo_de if loo_de is not None else 'N/A'}, max={max_de_after:.2f}). Classification confidence reduced.",
            "remediation": "Check that all 4 corners tightly frame the reference colour card.",
        })
    else:
        cal_quality = "FAILED"
        warnings.append({
            "code": "CALIBRATION_FAILED",
            "severity": "CRITICAL",
            "message": f"Reference card verification failed (effective ΔE00={effective_de:.2f} exceeds safe tolerance).",
            "remediation": "Confirm correct reference card kit orientation and adjust corners manually, or recapture.",
        })

    # Verify original input buffer remained 100% immutable
    assert _array_digest(src_bgr) == input_sha256, "Immutability violation on source image buffer."
    ordered_norm = [[round(float(p[0] / w), 4), round(float(p[1] / h), 4)] for p in src_pts]

    return {
        "pipeline_version": CALIBRATION_PIPELINE_VERSION,
        "input_array_sha256": input_sha256,
        "card_detected": True,
        "detection_mode": detection_mode,
        "card_corners": ordered_norm,
        "orientation_rotation_deg": rot_deg,
        "tilt_severity": tilt_severity,
        "patches_detected_count": expected_count,
        "patches_expected_count": expected_count,
        "observed_patches": observed_patch_report,
        "mean_delta_e_before": mean_de_before,
        "mean_delta_e_after": mean_de_after,
        "loo_mean_delta_e_after": loo_de,
        "max_delta_e_after": max_de_after,
        "calibration_quality": cal_quality,
        "illumination_summary": {
            "cast_assessment": cast_label,
            "correction_space": "linear_srgb",
            "correction_method": method_name,
            "matrix_condition_number": mat_cond,
            "estimated_card_cct_kelvin": est_cct,
            "rgb_gain_factors": {
                "r": round(float(rgb_ratio[0]), 3),
                "g": round(float(rgb_ratio[1]), 3),
                "b": round(float(rgb_ratio[2]), 3),
            },
            "delta_e_improvement": round(max(0.0, mean_de_before - mean_de_after), 3),
            "loo_delta_e_after": loo_de,
            "homography_size": [dst_w, dst_h],
        },
        "correction_matrix": {
            "space": "linear_srgb",
            "method": method_name,
            "matrix_3x3": [[round(float(v), 5) for v in row] for row in M.tolist()],
            "bias_linear": [round(float(v), 5) for v in bias.tolist()],
            "homography_3x3": [[round(float(v), 6) for v in row] for row in H.tolist()],
        },
        "warnings": warnings,
        "calibrated_bgr": calibrated_bgr,
    }
