# Image Processing, Calibration & Classification Pipeline

## End-to-End Flow
`Original Immutable Image` → `Quality Assessment` → `Reference Card Detection (or Manual 4-Corner Homography)` → `Affine Colour Correction` → `Separate Calibrated Copy` → `ROI Extraction + CIELAB IQR Outlier Masking` → `CIEDE2000 (ΔE00) Profile Comparison` → `Uncertainty & Boundary Safeguard Checks` → `Outcome + Rationale + Warnings`

## Key Modules
- `app/services/image_processing/color_math.py`: Exact D65 sRGB↔CIELAB conversion and **CIEDE2000 (ΔE00)** (Sharma, Wu, Dalal 2005).
- `app/services/image_processing/quality.py`: Laplacian variance blur detection, over/underexposure clipping ratios, glare hotspot check, resolution floor, contrast check, RGB channel imbalance.
- `app/services/calibration/service.py`: Automatic contour/variance card detection + manual 4-corner homography warp, median inner-cell sampling across 6 patches, ridge-regularized 3×3 affine colour correction with von-Kries diagonal fallback, before/after ΔE00 report.
- `app/services/classification/service.py`: Suggests ROI avoiding the reference card, masks glare/dark borders and MAD/IQR outliers in CIELAB, compares against versioned profile reference clusters.

## Safeguards
- Original image bytes are **never** altered; calibrated images and ROI crops are stored separately with distinct `image_role` values.
- Missing/failed calibration returns `INCONCLUSIVE`.
- Blocking blur/exposure/resolution returns `INVALID IMAGE`.
- Out-of-boundary colours return `INCONCLUSIVE`.
- Ambiguous separation margins return `MANUAL REVIEW REQUIRED`.
