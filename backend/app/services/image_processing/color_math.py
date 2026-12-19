"""Exact sRGB <-> Linear RGB <-> XYZ <-> CIELAB (D65) conversions, CIELCH, McCamy CCT,
and CIEDE2000 (ΔE00) perceptual colour difference.

References:
- IEC 61966-2-1 (sRGB transfer function, D65 reference white)
- Sharma, Wu, Dalal (2005), "The CIEDE2000 Color-Difference Formula"
- McCamy (1992), Correlated Color Temperature approximation from CIE 1931 xy
"""

import math
from typing import Dict, Tuple

import numpy as np


# D65 standard illuminant reference white (CIE 1931 2-degree observer)
_XN, _YN, _ZN = 95.047, 100.000, 108.883

# sRGB <-> XYZ (D65) 3x3 linear transformation matrices
_SRGB_TO_XYZ = np.array([
    [0.4124564, 0.3575761, 0.1804375],
    [0.2126729, 0.7151522, 0.0721750],
    [0.0193339, 0.1191920, 0.9503041],
], dtype=np.float64)

_XYZ_TO_SRGB = np.array([
    [3.2404542, -1.5371385, -0.4985314],
    [-0.9692660, 1.8760108, 0.0415560],
    [0.0556434, -0.2040259, 1.0572252],
], dtype=np.float64)


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * (c ** (1.0 / 2.4)) - 0.055)


def rgb_to_xyz(r: float, g: float, b: float) -> Tuple[float, float, float]:
    lin = srgb_to_linear(np.array([r, g, b], dtype=np.float64) / 255.0)
    xyz = (_SRGB_TO_XYZ @ lin) * 100.0
    return (float(xyz[0]), float(xyz[1]), float(xyz[2]))


def rgb_to_lab(r: float, g: float, b: float) -> Tuple[float, float, float]:
    """Convert single 8-bit sRGB (0..255) colour to CIE L*a*b* (D65)."""
    x, y, z = rgb_to_xyz(r, g, b)

    def _f(t: float) -> float:
        delta = 6.0 / 29.0
        if t > delta ** 3:
            return t ** (1.0 / 3.0)
        return (t / (3.0 * delta ** 2)) + (4.0 / 29.0)

    fx, fy, fz = _f(x / _XN), _f(y / _YN), _f(z / _ZN)
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b_lab = 200.0 * (fy - fz)
    return (round(float(L), 3), round(float(a), 3), round(float(b_lab), 3))


def lab_to_rgb(L: float, a: float, b_lab: float) -> Tuple[float, float, float]:
    """Inverse CIE L*a*b* (D65) -> 8-bit sRGB [0..255]. Clipped to sRGB gamut."""
    fy = (L + 16.0) / 116.0
    fx = fy + (a / 500.0)
    fz = fy - (b_lab / 200.0)
    delta = 6.0 / 29.0

    def _finv(t: float) -> float:
        return (t ** 3) if t > delta else 3.0 * (delta ** 2) * (t - 4.0 / 29.0)

    xyz = np.array([_XN * _finv(fx), _YN * _finv(fy), _ZN * _finv(fz)], dtype=np.float64) / 100.0
    lin = np.clip(_XYZ_TO_SRGB @ xyz, 0.0, 1.0)
    srgb = np.clip(linear_to_srgb(lin) * 255.0, 0.0, 255.0)
    return (round(float(srgb[0]), 2), round(float(srgb[1]), 2), round(float(srgb[2]), 2))


def lab_to_lch(L: float, a: float, b_lab: float) -> Dict[str, float]:
    """Convert CIELAB to polar CIELCH (Lightness, Chroma, Hue angle in degrees)."""
    C = math.hypot(a, b_lab)
    h = math.degrees(math.atan2(b_lab, a))
    if h < 0.0:
        h += 360.0
    return {"L": round(float(L), 3), "C": round(float(C), 3), "h_deg": round(float(h), 2)}


def estimate_cct_mccamy(r: float, g: float, b: float) -> float | None:
    """Estimate approximate correlated colour temperature (Kelvin) using McCamy's cubic.

    Useful strictly as an ambient illumination cast diagnostic (not calibrated radiometry).
    """
    x, y, z = rgb_to_xyz(r, g, b)
    s = x + y + z
    if s <= 1e-6:
        return None
    xc = x / s
    yc = y / s
    denom = 0.1858 - yc
    if abs(denom) < 1e-6:
        return None
    n = (xc - 0.3320) / denom
    cct = 449.0 * (n ** 3) + 3525.0 * (n ** 2) + 6823.3 * n + 5520.33
    if not math.isfinite(cct) or cct < 1000.0 or cct > 40000.0:
        return None
    return round(float(cct), 0)


def rgb_array_to_lab_array(rgb_0_255: np.ndarray) -> np.ndarray:
    """Vectorized conversion of shape (..., 3) sRGB uint8/float [0..255] to CIELAB (D65)."""
    lin = srgb_to_linear(rgb_0_255.astype(np.float64) / 255.0)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) * 100.0 / _XN
    y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b) * 100.0 / _YN
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) * 100.0 / _ZN

    delta3 = (6.0 / 29.0) ** 3
    inv3delta2 = 1.0 / (3.0 * (6.0 / 29.0) ** 2)

    def _f(t: np.ndarray) -> np.ndarray:
        return np.where(t > delta3, np.cbrt(np.maximum(t, 0.0)), t * inv3delta2 + 4.0 / 29.0)

    fx, fy, fz = _f(x), _f(y), _f(z)
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b_lab = 200.0 * (fy - fz)
    return np.stack([L, a, b_lab], axis=-1)


def delta_e_76(lab1: Tuple[float, float, float], lab2: Tuple[float, float, float]) -> float:
    return math.sqrt(sum((c1 - c2) ** 2 for c1, c2 in zip(lab1, lab2)))


def delta_e_2000(
    lab1: Tuple[float, float, float],
    lab2: Tuple[float, float, float],
    kL: float = 1.0,
    kC: float = 1.0,
    kH: float = 1.0,
) -> float:
    """CIEDE2000 (ΔE00) colour-difference implementation (Sharma, Wu, Dalal 2005)."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2

    C1 = math.sqrt(a1 * a1 + b1 * b1)
    C2 = math.sqrt(a2 * a2 + b2 * b2)
    C_bar = 0.5 * (C1 + C2)

    C_bar7 = C_bar ** 7
    G = 0.5 * (1.0 - math.sqrt(C_bar7 / (C_bar7 + 25.0 ** 7)))

    a1p = (1.0 + G) * a1
    a2p = (1.0 + G) * a2

    C1p = math.sqrt(a1p * a1p + b1 * b1)
    C2p = math.sqrt(a2p * a2p + b2 * b2)

    def _hp(a_p: float, b_v: float) -> float:
        if a_p == 0.0 and b_v == 0.0:
            return 0.0
        angle = math.degrees(math.atan2(b_v, a_p))
        return angle + 360.0 if angle < 0.0 else angle

    h1p = _hp(a1p, b1)
    h2p = _hp(a2p, b2)

    dLp = L2 - L1
    dCp = C2p - C1p

    if C1p * C2p == 0.0:
        dhp = 0.0
    else:
        diff = h2p - h1p
        if abs(diff) <= 180.0:
            dhp = diff
        elif diff > 180.0:
            dhp = diff - 360.0
        else:
            dhp = diff + 360.0

    dHp = 2.0 * math.sqrt(C1p * C2p) * math.sin(math.radians(0.5 * dhp))

    L_bar_p = 0.5 * (L1 + L2)
    C_bar_p = 0.5 * (C1p + C2p)

    if C1p * C2p == 0.0:
        h_bar_p = h1p + h2p
    else:
        if abs(h1p - h2p) <= 180.0:
            h_bar_p = 0.5 * (h1p + h2p)
        elif (h1p + h2p) < 360.0:
            h_bar_p = 0.5 * (h1p + h2p + 360.0)
        else:
            h_bar_p = 0.5 * (h1p + h2p - 360.0)

    T = (
        1.0
        - 0.17 * math.cos(math.radians(h_bar_p - 30.0))
        + 0.24 * math.cos(math.radians(2.0 * h_bar_p))
        + 0.32 * math.cos(math.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * math.cos(math.radians(4.0 * h_bar_p - 63.0))
    )

    dTheta = 30.0 * math.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    C_bar_p7 = C_bar_p ** 7
    RC = 2.0 * math.sqrt(C_bar_p7 / (C_bar_p7 + 25.0 ** 7))
    SL = 1.0 + (0.015 * ((L_bar_p - 50.0) ** 2)) / math.sqrt(20.0 + ((L_bar_p - 50.0) ** 2))
    SC = 1.0 + 0.045 * C_bar_p
    SH = 1.0 + 0.015 * C_bar_p * T
    RT = -math.sin(math.radians(2.0 * dTheta)) * RC

    tL = dLp / (kL * SL)
    tC = dCp / (kC * SC)
    tH = dHp / (kH * SH)

    de = math.sqrt(max(0.0, tL * tL + tC * tC + tH * tH + RT * tC * tH))
    return round(float(de), 4)


def delta_e_2000_batch(labs: np.ndarray, ref_lab: Tuple[float, float, float]) -> np.ndarray:
    """Vectorized CIEDE2000 distance of shape (N, 3) CIELAB array from a single reference tuple."""
    L1, a1, b1 = labs[:, 0], labs[:, 1], labs[:, 2]
    L2, a2, b2 = float(ref_lab[0]), float(ref_lab[1]), float(ref_lab[2])

    C1 = np.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    C_bar7 = ((C1 + C2) * 0.5) ** 7
    G = 0.5 * (1.0 - np.sqrt(C_bar7 / (C_bar7 + 25.0 ** 7)))

    a1p = (1.0 + G) * a1
    a2p = (1.0 + G) * a2
    C1p = np.hypot(a1p, b1)
    C2p = np.hypot(a2p, b2)

    h1p = np.degrees(np.arctan2(b1, a1p)) % 360.0
    h2p = np.where((a2p == 0.0) & (b2 == 0.0), 0.0, np.degrees(np.arctan2(b2, a2p)) % 360.0)

    dLp = L2 - L1
    dCp = C2p - C1p
    zero_c = (C1p * C2p) == 0.0
    diff = h2p - h1p
    dhp = np.where(zero_c, 0.0, np.where(np.abs(diff) <= 180.0, diff, np.where(diff > 180.0, diff - 360.0, diff + 360.0)))
    dHp = 2.0 * np.sqrt(C1p * C2p) * np.sin(np.radians(0.5 * dhp))

    L_bar_p = 0.5 * (L1 + L2)
    C_bar_p = 0.5 * (C1p + C2p)
    h_sum = h1p + h2p
    h_bar_p = np.where(
        zero_c,
        h_sum,
        np.where(np.abs(h1p - h2p) <= 180.0, 0.5 * h_sum, np.where(h_sum < 360.0, 0.5 * (h_sum + 360.0), 0.5 * (h_sum - 360.0))),
    )

    T = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar_p - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar_p))
        + 0.32 * np.cos(np.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar_p - 63.0))
    )
    dTheta = 30.0 * np.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    C_bar_p7 = C_bar_p ** 7
    RC = 2.0 * np.sqrt(C_bar_p7 / (C_bar_p7 + 25.0 ** 7))
    SL = 1.0 + (0.015 * ((L_bar_p - 50.0) ** 2)) / np.sqrt(20.0 + ((L_bar_p - 50.0) ** 2))
    SC = 1.0 + 0.045 * C_bar_p
    SH = 1.0 + 0.015 * C_bar_p * T
    RT = -np.sin(np.radians(2.0 * dTheta)) * RC

    tL = dLp / SL
    tC = dCp / SC
    tH = dHp / SH
    return np.sqrt(np.maximum(0.0, tL * tL + tC * tC + tH * tH + RT * tC * tH))
