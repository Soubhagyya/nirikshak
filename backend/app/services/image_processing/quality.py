"""OpenCV multi-metric image-quality assessment for field-test photographs.

SCIENTIFIC HONESTY NOTE:
  All numeric thresholds in DEFAULT_QUALITY_CONFIG are configurable operational heuristics
  intended for software quality gating. They have NOT been empirically validated across
  production smartphone camera sensors and should be tuned using a representative labelled
  dataset before operational enforcement deployment.
"""

from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from app.services.image_processing.color_math import estimate_cct_mccamy

QUALITY_PIPELINE_VERSION = "nirikshak-qc-v2.0.0"

DEFAULT_QUALITY_CONFIG: Dict[str, float] = {
    "min_width_px": 480,
    "min_height_px": 360,
    "blur_laplacian_critical": 35.0,
    "blur_laplacian_warn": 75.0,
    "blur_tenengrad_critical": 140.0,
    "overexposed_ratio_critical": 0.28,
    "overexposed_ratio_warn": 0.14,
    "mean_brightness_critical_high": 228.0,
    "mean_brightness_warn_high": 205.0,
    "underexposed_ratio_critical": 0.45,
    "mean_brightness_critical_low": 38.0,
    "mean_brightness_warn_low": 65.0,
    "per_channel_clip_warn": 0.12,
    "glare_ratio_warn": 0.22,
    "channel_imbalance_warn": 0.16,
    "spatial_gradient_warn": 0.22,
    "noise_sigma_warn": 14.0,
    "std_brightness_critical": 14.0,
    "dynamic_range_p98_p2_warn": 48.0,
}


def _estimate_noise_sigma_immerkaer(gray: np.ndarray) -> float:
    """Fast Laplacian-based additive Gaussian noise estimate (Immerkær 1996)."""
    h, w = gray.shape[:2]
    if h < 16 or w < 16:
        return 0.0
    kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)
    conv = cv2.filter2D(gray.astype(np.float64), cv2.CV_64F, kernel)
    sigma = np.sum(np.abs(conv)) * (np.sqrt(0.5 * np.pi) / (6.0 * (w - 2) * (h - 2)))
    return float(sigma)


def _compute_tenengrad(gray: np.ndarray) -> float:
    gx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
    return float(np.mean(gx * gx + gy * gy))


def assess_image_quality(
    bgr_img: np.ndarray,
    config: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Evaluate focus/blur, exposure, per-channel clipping, glare, lighting uniformity,
    sensor noise, resolution, dynamic range, and approximate CCT.

    Never mutates the input image array.
    """
    cfg = {**DEFAULT_QUALITY_CONFIG, **(config or {})}
    src = bgr_img.copy()
    h, w = src.shape[:2]
    gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(src, cv2.COLOR_BGR2HSV)

    # 1. Resolution check
    resolution_ok = w >= cfg["min_width_px"] and h >= cfg["min_height_px"]

    # 2. Scale-normalized multi-metric focus assessment (width=640)
    scale = 640.0 / max(w, 1)
    resized_gray = cv2.resize(gray, (640, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    laplacian_var = float(cv2.Laplacian(resized_gray, cv2.CV_64F).var())
    tenengrad = _compute_tenengrad(resized_gray)
    noise_sigma = _estimate_noise_sigma_immerkaer(resized_gray)

    # Blockwise focus uniformity (3x3 grid median vs global) to avoid background-text illusion
    rh, rw = resized_gray.shape[:2]
    tile_vars = []
    for r in range(3):
        for c in range(3):
            tile = resized_gray[r * (rh // 3):(r + 1) * (rh // 3), c * (rw // 3):(c + 1) * (rw // 3)]
            if tile.size > 0:
                tile_vars.append(float(cv2.Laplacian(tile, cv2.CV_64F).var()))
    focus_tile_median = float(np.median(tile_vars)) if tile_vars else laplacian_var

    # 3. Exposure, percentiles & per-channel clipping
    mean_brightness = float(np.mean(gray))
    std_brightness = float(np.std(gray))
    p2, p50, p98 = [float(v) for v in np.percentile(gray, [2, 50, 98])]
    dynamic_range = p98 - p2
    overexposed_ratio = float(np.mean(gray >= 248))
    underexposed_ratio = float(np.mean(gray <= 12))

    # Per-channel highlight clipping catches single-channel saturation (e.g. bright red/blue cast)
    channel_clip_high = {
        "b": round(float(np.mean(src[:, :, 0] >= 252)), 4),
        "g": round(float(np.mean(src[:, :, 1] >= 252)), 4),
        "r": round(float(np.mean(src[:, :, 2] >= 252)), 4),
    }
    max_ch_clip = max(channel_clip_high.values())

    # 4. Specular glare detection (high value + very low saturation)
    glare_mask = (hsv[:, :, 2] >= 245) & (hsv[:, :, 1] <= 24)
    glare_ratio = float(np.mean(glare_mask))

    # 5. Spatial illumination gradient (left vs right & top vs bottom mean luminance difference)
    left_lum = float(np.mean(gray[:, : max(1, w // 2)]))
    right_lum = float(np.mean(gray[:, max(1, w // 2):]))
    top_lum = float(np.mean(gray[: max(1, h // 2), :]))
    bot_lum = float(np.mean(gray[max(1, h // 2):, :]))
    horiz_grad = abs(left_lum - right_lum) / max(mean_brightness, 1.0)
    vert_grad = abs(top_lum - bot_lum) / max(mean_brightness, 1.0)
    spatial_gradient = float(max(horiz_grad, vert_grad))

    # 6. Colour cast & approximate McCamy CCT
    b_mean, g_mean, r_mean = [float(np.mean(src[:, :, i])) for i in range(3)]
    lum_avg = max((r_mean + g_mean + b_mean) / 3.0, 1.0)
    channel_imbalance = float(max(abs(r_mean - lum_avg), abs(g_mean - lum_avg), abs(b_mean - lum_avg)) / lum_avg)
    approx_cct = estimate_cct_mccamy(r_mean, g_mean, b_mean)

    warnings: List[Dict[str, str]] = []
    score = 100.0
    blocking = False

    if not resolution_ok:
        score -= 40.0
        blocking = True
        warnings.append({
            "code": "LOW_RESOLUTION",
            "severity": "CRITICAL",
            "message": f"Image resolution ({w}x{h}) is below minimum configured floor ({int(cfg['min_width_px'])}x{int(cfg['min_height_px'])}).",
            "remediation": "Recapture using the rear camera at full resolution without heavy compression.",
        })

    if laplacian_var < cfg["blur_laplacian_critical"] or tenengrad < cfg["blur_tenengrad_critical"]:
        score -= 45.0
        blocking = True
        warnings.append({
            "code": "SEVERE_BLUR",
            "severity": "CRITICAL",
            "message": f"Image appears severely blurred (Laplacian={laplacian_var:.1f}, Tenengrad={tenengrad:.1f}).",
            "remediation": "Steady the device, tap to focus on the reaction card, and recapture.",
        })
    elif laplacian_var < cfg["blur_laplacian_warn"]:
        score -= 15.0
        warnings.append({
            "code": "MODERATE_BLUR",
            "severity": "WARNING",
            "message": f"Image focus is soft (Laplacian={laplacian_var:.1f}, tile median={focus_tile_median:.1f}).",
            "remediation": "Hold the device steady 20–30 cm parallel to the test card.",
        })

    if overexposed_ratio > cfg["overexposed_ratio_critical"] or mean_brightness > cfg["mean_brightness_critical_high"]:
        score -= 40.0
        blocking = True
        warnings.append({
            "code": "OVEREXPOSED",
            "severity": "CRITICAL",
            "message": f"Image is overexposed (mean luminance {mean_brightness:.1f}, clipped {overexposed_ratio * 100:.1f}%).",
            "remediation": "Move out of direct sunlight or disable camera flash, then recapture.",
        })
    elif overexposed_ratio > cfg["overexposed_ratio_warn"] or mean_brightness > cfg["mean_brightness_warn_high"]:
        score -= 14.0
        warnings.append({
            "code": "HIGH_EXPOSURE",
            "severity": "WARNING",
            "message": f"Elevated brightness detected ({overexposed_ratio * 100:.1f}% near-white pixels).",
            "remediation": "Reduce harsh overhead lighting to avoid washout of colour patches.",
        })

    if max_ch_clip > cfg["per_channel_clip_warn"] and not blocking:
        score -= 10.0
        warnings.append({
            "code": "CHANNEL_CLIPPING",
            "severity": "WARNING",
            "message": f"Single-channel highlight saturation detected (R={channel_clip_high['r']*100:.1f}%, G={channel_clip_high['g']*100:.1f}%, B={channel_clip_high['b']*100:.1f}%).",
            "remediation": "Reduce light intensity; clipped channels cannot be accurately colour-calibrated.",
        })

    if underexposed_ratio > cfg["underexposed_ratio_critical"] or mean_brightness < cfg["mean_brightness_critical_low"]:
        score -= 40.0
        blocking = True
        warnings.append({
            "code": "UNDEREXPOSED",
            "severity": "CRITICAL",
            "message": f"Image is too dark for reliable colour measurement (mean luminance {mean_brightness:.1f}).",
            "remediation": "Move to diffuse even lighting and recapture.",
        })
    elif mean_brightness < cfg["mean_brightness_warn_low"]:
        score -= 15.0
        warnings.append({
            "code": "LOW_LIGHT",
            "severity": "WARNING",
            "message": f"Low ambient lighting detected (mean luminance {mean_brightness:.1f}).",
            "remediation": "Use diffuse neutral lighting; avoid casting shadows across the card.",
        })

    if glare_ratio > cfg["glare_ratio_warn"]:
        score -= 22.0
        warnings.append({
            "code": "HIGH_GLARE",
            "severity": "WARNING",
            "message": f"Possible specular glare detected ({glare_ratio * 100:.1f}% bright low-saturation pixels).",
            "remediation": "Tilt the camera 10–15° slightly to eliminate reflection over the pouch or patches.",
        })

    if spatial_gradient > cfg["spatial_gradient_warn"]:
        score -= 12.0
        warnings.append({
            "code": "UNEVEN_LIGHTING_GRADIENT",
            "severity": "WARNING",
            "message": f"Uneven illumination across the frame (gradient ratio {spatial_gradient:.2f}). Global card calibration may under-compensate local shadows.",
            "remediation": "Eliminate directional shadows so the card and reaction well share uniform light.",
        })

    if channel_imbalance > cfg["channel_imbalance_warn"]:
        score -= 10.0
        cct_note = f", est. ~{int(approx_cct)}K" if approx_cct else ""
        warnings.append({
            "code": "ILLUMINATION_COLOUR_CAST",
            "severity": "WARNING",
            "message": f"Strong ambient colour cast detected (RGB means: {r_mean:.0f}/{g_mean:.0f}/{b_mean:.0f}{cct_note}).",
            "remediation": "Linear-light reference card calibration will attempt to compensate for ambient tint.",
        })

    if noise_sigma > cfg["noise_sigma_warn"]:
        score -= 10.0
        warnings.append({
            "code": "ELEVATED_SENSOR_NOISE",
            "severity": "WARNING",
            "message": f"Elevated image noise detected (estimated σ={noise_sigma:.1f}).",
            "remediation": "Improve lighting to reduce camera ISO noise before recapture.",
        })

    if std_brightness < cfg["std_brightness_critical"]:
        score -= 25.0
        blocking = True
        warnings.append({
            "code": "LOW_CONTRAST",
            "severity": "CRITICAL",
            "message": "Image has extremely low contrast — target reaction card may not be visible.",
            "remediation": "Frame the test pouch and reference colour card clearly inside the alignment box.",
        })
    elif dynamic_range < cfg["dynamic_range_p98_p2_warn"]:
        score -= 12.0
        warnings.append({
            "code": "COMPRESSED_DYNAMIC_RANGE",
            "severity": "WARNING",
            "message": f"Narrow dynamic range detected (p98–p2={dynamic_range:.1f}).",
            "remediation": "Avoid haze or lens smudge; ensure clear lighting on the card.",
        })

    score = max(0.0, min(100.0, round(score, 1)))
    if blocking:
        status = "FAIL"
    elif any(w["severity"] == "WARNING" for w in warnings):
        status = "WARNING"
    else:
        status = "PASS"

    return {
        "pipeline_version": QUALITY_PIPELINE_VERSION,
        "thresholds_validation_status": "UNVALIDATED_OPERATIONAL_HEURISTICS",
        "status": status,
        "quality_score": score,
        "is_blocking": blocking,
        "metrics": {
            "width_px": int(w),
            "height_px": int(h),
            "sharpness_laplacian_var": round(laplacian_var, 2),
            "sharpness_tenengrad": round(tenengrad, 2),
            "focus_tile_median": round(focus_tile_median, 2),
            "estimated_noise_sigma": round(noise_sigma, 2),
            "mean_brightness": round(mean_brightness, 2),
            "median_brightness": round(p50, 2),
            "std_brightness": round(std_brightness, 2),
            "dynamic_range_p98_p2": round(dynamic_range, 2),
            "overexposed_ratio": round(overexposed_ratio, 4),
            "underexposed_ratio": round(underexposed_ratio, 4),
            "channel_clip_high": channel_clip_high,
            "glare_ratio": round(glare_ratio, 4),
            "spatial_lighting_gradient": round(spatial_gradient, 4),
            "channel_imbalance": round(channel_imbalance, 4),
            "estimated_cct_kelvin": approx_cct,
            "mean_rgb": {"r": round(r_mean, 1), "g": round(g_mean, 1), "b": round(b_mean, 1)},
        },
        "warnings": warnings,
    }
