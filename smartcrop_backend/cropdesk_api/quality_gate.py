"""Deterministic OpenCV image quality, blur, exposure, and leaf-presence gate."""

from pathlib import Path
import cv2
import numpy as np

from .config import settings
from .schemas import ImageQualityOut


def assess_image_quality(image_path: Path) -> ImageQualityOut:
    img = cv2.imread(str(image_path))
    if img is None:
        return ImageQualityOut(
            width=0,
            height=0,
            laplacian_variance=0.0,
            mean_brightness=0.0,
            leaf_coverage_pct=0.0,
            is_blurry=True,
            is_exposure_issue=True,
            is_non_plant=True,
            quality_score=0.0,
            issues=["Unable to decode image file"],
        )

    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Resize to standard analysis grid so Laplacian variance is scale-consistent
    std_gray = cv2.resize(gray, (512, 512), interpolation=cv2.INTER_AREA)
    lap_var = float(cv2.Laplacian(std_gray, cv2.CV_64F).var())
    mean_brightness = float(np.mean(std_gray))

    # Foliage detection in HSV (green + yellow + necrotic brown leaf tones)
    hsv = cv2.cvtColor(cv2.resize(img, (256, 256)), cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    plant_mask = (
        ((hue >= 12) & (hue <= 90) & (sat >= 28) & (val >= 30))
        | ((hue >= 5) & (hue < 18) & (sat >= 35) & (val >= 25) & (val <= 185))
    )
    leaf_coverage_pct = float(np.sum(plant_mask) / plant_mask.size * 100.0)

    issues = []
    is_blurry = lap_var < settings.blur_laplacian_threshold
    if is_blurry:
        issues.append(f"Image is blurry (sharpness score {lap_var:.1f} < {settings.blur_laplacian_threshold:.0f})")

    is_exposure_issue = (
        mean_brightness < settings.min_brightness or mean_brightness > settings.max_brightness
    )
    if is_exposure_issue:
        issues.append(f"Poor lighting/exposure (brightness {mean_brightness:.1f})")

    is_non_plant = leaf_coverage_pct < (settings.min_leaf_ratio * 100.0)
    if is_non_plant:
        issues.append(f"Low plant foliage detected ({leaf_coverage_pct:.1f}%)")

    if min(w, h) < 128:
        issues.append(f"Low resolution ({w}x{h})")
        is_blurry = True

    sharpness_norm = min(1.0, lap_var / 220.0)
    foliage_norm = min(1.0, leaf_coverage_pct / 35.0)
    exposure_norm = 0.0 if is_exposure_issue else 1.0
    quality_score = round(0.50 * sharpness_norm + 0.30 * foliage_norm + 0.20 * exposure_norm, 3)

    return ImageQualityOut(
        width=w,
        height=h,
        laplacian_variance=round(lap_var, 2),
        mean_brightness=round(mean_brightness, 2),
        leaf_coverage_pct=round(leaf_coverage_pct, 2),
        is_blurry=is_blurry,
        is_exposure_issue=is_exposure_issue,
        is_non_plant=is_non_plant,
        quality_score=quality_score,
        issues=issues,
    )
