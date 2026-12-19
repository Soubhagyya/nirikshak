"""Synthetic colorimetric field-test image generator for demonstration & automated CV tests.

All generated images are visibly watermarked as SYNTHETIC DEMO FIXTURE so they can never
be misrepresented as real forensic evidence photographs.
"""

from typing import List, Tuple

import cv2
import numpy as np


# Standard 6-patch synthetic NIRIKSHAK demo reference colour card (sRGB)
DEFAULT_DEMO_PATCHES: List[Tuple[str, str, Tuple[int, int, int]]] = [
    ("WHT", "Reference White", (235, 235, 232)),
    ("GRY", "Neutral Grey 50%", (132, 134, 136)),
    ("BLK", "Reference Black", (36, 38, 42)),
    ("RED", "Reference Red", (190, 56, 54)),
    ("GRN", "Reference Green", (52, 148, 86)),
    ("BLU", "Reference Blue", (48, 92, 178)),
]

SUPPORTED_SCENARIOS = [
    "demo_positive",
    "demo_negative",
    "demo_inconclusive",
    "demo_ambiguous",
    "demo_warm_cast",
    "demo_cool_cast",
    "demo_perspective_tilt",
    "demo_glare_spot",
    "demo_uneven_lighting",
    "demo_low_contrast",
    "demo_rotated_card",
    "demo_blurry",
    "demo_overexposed",
    "demo_underexposed",
    "demo_missing_card",
]


def generate_synthetic_test_image(
    scenario: str = "demo_positive",
    reaction_rgb: Tuple[int, int, int] | None = None,
    width: int = 960,
    height: int = 640,
    seed: int = 42,
) -> bytes:
    """Create a synthetic field-test image (JPEG bytes) covering normal & stress conditions."""
    rng = np.random.default_rng(seed)

    # Neutral matte laboratory table background
    bg = np.full((height, width, 3), (218, 224, 230), dtype=np.uint8)
    noise = rng.normal(0, 2.0, (height, width, 3))
    img = np.clip(bg.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    yy, xx = np.mgrid[0:height, 0:width]
    grad = ((xx / width) * 10.0 - 5.0 + (yy / height) * 6.0 - 3.0)[..., None]
    img = np.clip(img.astype(np.float32) + grad, 0, 255).astype(np.uint8)

    if reaction_rgb is None:
        if scenario == "demo_positive":
            reaction_rgb = (78, 42, 148)
        elif scenario == "demo_negative":
            reaction_rgb = (214, 198, 128)
        elif scenario == "demo_inconclusive":
            reaction_rgb = (84, 134, 132)
        elif scenario == "demo_ambiguous":
            reaction_rgb = (146, 118, 138)
        elif scenario in {"demo_warm_cast", "demo_cool_cast", "demo_perspective_tilt", "demo_glare_spot", "demo_uneven_lighting", "demo_low_contrast", "demo_rotated_card"}:
            reaction_rgb = (80, 44, 150)
        else:
            reaction_rgb = (78, 42, 148)

    # Draw reference colour card
    if scenario != "demo_missing_card":
        cx0, cy0, cx1, cy1 = 95, 110, 355, 500
        card_patches = list(reversed(DEFAULT_DEMO_PATCHES)) if scenario == "demo_rotated_card" else DEFAULT_DEMO_PATCHES

        cv2.rectangle(img, (cx0, cy0), (cx1, cy1), (22, 26, 34), thickness=-1)
        cv2.rectangle(img, (cx0 + 10, cy0 + 10), (cx1 - 10, cy1 - 10), (242, 244, 247), thickness=-1)

        inner_x0, inner_y0 = cx0 + 18, cy0 + 18
        inner_w = (cx1 - 18) - inner_x0
        inner_h = (cy1 - 18) - inner_y0
        rows, cols = 3, 2
        cw = inner_w / cols
        ch = inner_h / rows
        for idx, (_code, _label, (r, g, b)) in enumerate(card_patches):
            row = idx // cols
            col = idx % cols
            px0 = int(inner_x0 + col * cw + 6)
            py0 = int(inner_y0 + row * ch + 6)
            px1 = int(inner_x0 + (col + 1) * cw - 6)
            py1 = int(inner_y0 + (row + 1) * ch - 6)
            cv2.rectangle(img, (px0, py0), (px1, py1), (b, g, r), thickness=-1)
            cv2.rectangle(img, (px0, py0), (px1, py1), (60, 65, 75), thickness=1)

    # Draw simulated test kit pouch / reaction well
    px0, py0, px1, py1 = 500, 120, 820, 500
    cv2.rectangle(img, (px0, py0), (px1, py1), (200, 206, 214), thickness=-1)
    cv2.rectangle(img, (px0, py0), (px1, py1), (110, 122, 138), thickness=3)
    cv2.rectangle(img, (px0, py0), (px1, py0 + 52), (73, 44, 20), thickness=-1)
    cv2.putText(img, "DEMO REAGENT POUCH", (px0 + 26, py0 + 34), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

    center = (int((px0 + px1) / 2), int((py0 + py1) / 2) + 24)
    radius = 84
    cv2.circle(img, center, radius + 12, (238, 240, 243), thickness=-1)
    cv2.circle(img, center, radius + 12, (150, 160, 172), thickness=2)

    well_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.circle(well_mask, center, radius, 255, -1)
    rr, gg, bb = reaction_rgb
    well_color = np.array([bb, gg, rr], dtype=np.float32)
    well_noise = rng.normal(0, 3.6, (height, width, 3))
    well_layer = np.clip(well_color + well_noise, 0, 255).astype(np.uint8)
    img[well_mask > 0] = well_layer[well_mask > 0]

    # Specular glare spot directly over upper-right quadrant of reaction well (realistic blown-out core + soft halo)
    if scenario == "demo_glare_spot":
        halo = np.zeros((height, width), dtype=np.float32)
        cv2.circle(halo, (center[0] + 24, center[1] - 24), 30, 1.0, -1)
        halo = cv2.GaussianBlur(halo, (25, 25), 9.0)
        cv2.circle(halo, (center[0] + 24, center[1] - 24), 14, 1.0, -1)
        alpha = np.clip(halo[..., None] * 1.15, 0.0, 1.0)
        img = np.clip(img.astype(np.float32) * (1.0 - alpha) + 255.0 * alpha, 0, 255).astype(np.uint8)

    cv2.putText(img, "LOT: DEMO-2026-SYN", (px0 + 58, py1 - 24), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (55, 65, 80), 1)
    cv2.putText(
        img,
        "SYNTHETIC DEMO FIXTURE - NOT REAL EVIDENCE",
        (24, height - 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.58,
        (72, 82, 96),
        2,
    )

    # Apply scenario-specific optical degradations
    if scenario == "demo_warm_cast":
        # Simulated linear-light tungsten cast
        cast = np.array([0.62, 0.88, 1.24], dtype=np.float32)  # BGR multipliers
        img = np.clip(img.astype(np.float32) * cast, 0, 255).astype(np.uint8)
    elif scenario == "demo_cool_cast":
        cast = np.array([1.28, 1.02, 0.72], dtype=np.float32)  # Cool daylight/fluorescent shade
        img = np.clip(img.astype(np.float32) * cast, 0, 255).astype(np.uint8)
    elif scenario == "demo_perspective_tilt":
        src = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype=np.float32)
        dst = np.array([[52, 46], [width - 28, 18], [width - 66, height - 42], [18, height - 18]], dtype=np.float32)
        H = cv2.getPerspectiveTransform(src, dst)
        img = cv2.warpPerspective(img, H, (width, height), borderValue=(195, 200, 208))
    elif scenario == "demo_uneven_lighting":
        ramp = np.linspace(1.22, 0.48, width, dtype=np.float32)[None, :, None]
        img = np.clip(img.astype(np.float32) * ramp, 0, 255).astype(np.uint8)
    elif scenario == "demo_low_contrast":
        img = np.clip((img.astype(np.float32) - 128.0) * 0.28 + 132.0, 0, 255).astype(np.uint8)
    elif scenario == "demo_blurry":
        img = cv2.GaussianBlur(img, (29, 29), 9.0)
    elif scenario == "demo_overexposed":
        img = np.clip(img.astype(np.float32) * 1.65 + 70.0, 0, 255).astype(np.uint8)
    elif scenario == "demo_underexposed":
        img = np.clip(img.astype(np.float32) * 0.22, 0, 255).astype(np.uint8)

    ok, encoded = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not ok:
        raise RuntimeError("Failed to encode synthetic fixture image.")
    return encoded.tobytes()
