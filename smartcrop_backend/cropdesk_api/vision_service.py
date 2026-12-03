"""Calibrated visual symptom extractor + contextual farm & weather enrichment."""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import cv2
import httpx
import numpy as np
from scipy import ndimage


DISTRICT_COORDS = {
    "kolar": (13.1362, 78.1291),
    "bengaluru": (12.9716, 77.5946),
    "bengaluru rural": (13.2846, 77.6078),
    "mysuru": (12.2958, 76.6394),
    "belgaum": (15.8497, 74.4977),
    "hubli": (15.3647, 75.1240),
    "shimla": (31.1048, 77.1734),
}


def extract_visual_symptoms(image_path: Path) -> Dict[str, Any]:
    """Extracts observable color, lesion, texture, and uncertainty indicators."""
    img = cv2.imread(str(image_path))
    rgb = cv2.cvtColor(cv2.resize(img, (256, 256)), cv2.COLOR_BGR2RGB)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    pixels = float(h.size)

    green_pct = float(np.sum((h >= 35) & (h <= 85) & (s > 30) & (v > 40)) / pixels * 100.0)
    yellow_pct = float(np.sum((h >= 15) & (h < 35) & (s > 40) & (v > 75)) / pixels * 100.0)
    brown_pct = float(np.sum((h >= 5) & (h < 25) & (s > 35) & (v >= 25) & (v < 165)) / pixels * 100.0)
    orange_rust_pct = float(np.sum((h >= 8) & (h <= 22) & (s >= 90) & (v >= 95)) / pixels * 100.0)
    dark_pct = float(np.sum(v < 45) / pixels * 100.0)
    white_pct = float(np.sum((s < 30) & (v > 195)) / pixels * 100.0)

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    sobel_x = ndimage.sobel(gray / 255.0, axis=0)
    sobel_y = ndimage.sobel(gray / 255.0, axis=1)
    edge_density = float(np.mean(np.sqrt(sobel_x**2 + sobel_y**2)))

    # Lesion contour geometry (spots, stripes, patches)
    lesion_mask = (((h >= 5) & (h < 28) & (s > 35) & (v < 175)) | (v < 50)).astype(np.uint8) * 255
    contours, _ = cv2.findContours(lesion_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    valid_spots: List[float] = []
    elongated_spots = 0
    spindle_spots = 0
    large_patch_count = 0
    for c in contours:
        area = cv2.contourArea(c)
        if 12 <= area <= 12000:
            valid_spots.append(area)
            _, _, bw, bh = cv2.boundingRect(c)
            aspect = max(bw, bh) / max(1.0, float(min(bw, bh)))
            if aspect >= 2.2 and area >= 40:
                elongated_spots += 1
            elif 1.35 <= aspect <= 2.8 and 60 <= area <= 1800:
                spindle_spots += 1
            if area >= 800:
                large_patch_count += 1
    spot_count = len(valid_spots)
    spot_coverage_pct = float(sum(valid_spots) / pixels * 100.0)

    descriptions: List[str] = []
    if orange_rust_pct >= 2.5 and elongated_spots >= 1:
        descriptions.append(f"Orange-yellow rust pustule streaks observed ({orange_rust_pct:.1f}% area)")
    if yellow_pct >= 3.0:
        descriptions.append(f"Yellowing / chlorotic halos observed ({yellow_pct:.1f}% leaf area)")
    if brown_pct >= 3.0:
        descriptions.append(f"Yellow-brown to dark brown lesions detected ({brown_pct:.1f}% leaf area)")
    if dark_pct >= 5.0:
        descriptions.append(f"Water-soaked / dark necrotic patches ({dark_pct:.1f}% area)")
    if white_pct >= 4.0:
        descriptions.append(f"Whitish/greyish surface patches ({white_pct:.1f}% area)")
    if elongated_spots >= 2:
        descriptions.append(f"Elongated / spindle-shaped foliar lesions detected ({elongated_spots} streaks)")
    elif spot_count >= 5:
        descriptions.append(f"Multiple discrete leaf spots ({spot_count} lesions, {spot_coverage_pct:.1f}% coverage)")
    if not descriptions:
        descriptions.append("Predominantly green foliage with mild or unclear discoloration")

    # Visual crop-profile ranking across all 7 supported crops
    predicted_visual_crops: List[str] = []
    if white_pct >= 4.0 and green_pct >= 20.0:
        predicted_visual_crops = ["Grape", "Tomato"]
    elif orange_rust_pct >= 2.2 or (elongated_spots >= 2 and yellow_pct >= 2.5):
        predicted_visual_crops = ["Wheat", "Maize"]
    elif dark_pct >= 5.0 and large_patch_count >= 1:
        predicted_visual_crops = ["Potato", "Tomato"]
    elif spindle_spots >= 2 and brown_pct >= 2.0:
        predicted_visual_crops = ["Rice", "Maize", "Chilli"]
    elif elongated_spots >= 1 and brown_pct >= 3.5:
        predicted_visual_crops = ["Maize", "Wheat", "Rice"]
    elif yellow_pct >= 5.0 and brown_pct < 3.5 and spot_count < 4:
        predicted_visual_crops = ["Tomato", "Chilli"]
    elif brown_pct >= 3.0 or spot_count >= 4:
        predicted_visual_crops = ["Tomato", "Potato", "Chilli"]
    else:
        predicted_visual_crops = ["Tomato", "Potato", "Rice"]

    severity = "High" if spot_coverage_pct > 25 or brown_pct > 18 else "Medium" if spot_coverage_pct > 8 or brown_pct > 5 else "Low"
    uncertainty_note = "Image features alone cannot distinguish between fungal leaf blights and bacterial spots without field & weather context."

    return {
        "green_pct": round(green_pct, 2),
        "yellow_pct": round(yellow_pct, 2),
        "brown_pct": round(brown_pct, 2),
        "orange_rust_pct": round(orange_rust_pct, 2),
        "dark_pct": round(dark_pct, 2),
        "white_pct": round(white_pct, 2),
        "edge_density": round(edge_density, 3),
        "spot_count": spot_count,
        "elongated_spots": elongated_spots,
        "spindle_spots": spindle_spots,
        "large_patch_count": large_patch_count,
        "spot_coverage_pct": round(spot_coverage_pct, 2),
        "predicted_visual_crops": predicted_visual_crops,
        "severity": severity,
        "symptom_descriptions": descriptions,
        "uncertainty_note": uncertainty_note,
    }


def fetch_open_meteo_weather(district: Optional[str]) -> Dict[str, Any]:
    """Free, keyless Open-Meteo 7-day weather context with safe offline fallback."""
    if not district:
        return {"source": "farmer_reported_only"}
    key = district.split(",")[0].strip().lower()
    coords = DISTRICT_COORDS.get(key)
    if not coords:
        return {"source": "farmer_reported_only", "district": district}
    lat, lon = coords
    try:
        resp = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "daily": "precipitation_sum,temperature_2m_max",
                "past_days": 7,
                "forecast_days": 1,
                "timezone": "Asia/Kolkata",
            },
            timeout=2.5,
        )
        if resp.status_code == 200:
            daily = resp.json().get("daily", {})
            precip = [p for p in daily.get("precipitation_sum", []) if p is not None]
            temps = [t for t in daily.get("temperature_2m_max", []) if t is not None]
            return {
                "source": "Open-Meteo",
                "district": district,
                "past_7d_rain_mm": round(sum(precip), 1),
                "avg_max_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
            }
    except Exception:
        pass
    return {"source": "offline_fallback", "district": district}


CROP_KEYWORD_MAP = (
    ("Potato", ("potato", "potatoes", "aloo", "alu", "batata", "alugadde", "urulai", "tuber", "ಆಲೂಗಡ್ಡೆ", "आलू", "உருளை", "ਆਲੂ", "আলু")),
    ("Rice", ("rice", "paddy", "dhan", "bhatta", "chawal", "oryza", "blast", "ಭತ್ತ", "धान", "चावल", "நெல்", "ਝੋਨਾ", "ধান")),
    ("Wheat", ("wheat", "gehun", "gehu", "godhi", "kanak", "yellow rust", "stripe rust", "ಗೋಧಿ", "गेहूं", "गेहूँ", "கோதுமை", "ਕਣਕ", "গম")),
    ("Maize", ("maize", "corn", "makka", "bhutta", "northern corn", "ಮೆಕ್ಕೆಜೋಳ", "मक्का", "மக்காச்சோளம்", "ਮੱਕੀ", "ভুট্টা")),
    ("Chilli", ("chilli", "chili", "pepper", "capsicum", "mirch", "anthracnose", "ಮೆಣಸಿನಕಾಯಿ", "मिर्च", "மிளகாய்", "ਮਿਰਚ", "মরিচ")),
    ("Grape", ("grape", "grapes", "angoor", "drakshi", "powdery mildew", "ದ್ರಾಕ್ಷಿ", "अंगूर", "திராட்சை", "ਅੰਗੂਰ", "আঙুর")),
    ("Tomato", ("tomato", "tomatoes", "tamatar", "septoria", "ಟೊಮ್ಯಾಟೊ", "ಟೊಮೆಟೊ", "टमाटर", "தக்காளி", "ਟਮਾਟਰ", "টমেটো")),
)


def _detect_crop_from_text(text: str) -> Optional[str]:
    lowered = text.lower()
    for cname, kws in CROP_KEYWORD_MAP:
        for k in kws:
            if k.isascii():
                if re.search(rf"\b{re.escape(k)}\b", lowered):
                    return cname
            elif k in lowered:
                return cname
    return None


def extract_farm_context(
    crop_type: Optional[str],
    crop_age_days: Optional[int],
    growth_stage: Optional[str],
    observed_weather: Optional[str],
    district: Optional[str],
    farmer_notes: Optional[str],
    transcript_en: Optional[str],
    transcript_native: Optional[str] = None,
    image_filename: Optional[str] = None,
    video_filename: Optional[str] = None,
    symptoms: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    clean_files = re.sub(r"[_\-\.]+", " ", f"{image_filename or ''} {video_filename or ''}")
    combined_text = " ".join(
        filter(None, [observed_weather, farmer_notes, transcript_en, transcript_native, clean_files])
    ).lower()

    # Check explicit crop clues from voice, notes, and uploaded filename
    explicit_evidence_crop = _detect_crop_from_text(
        " ".join(filter(None, [farmer_notes, transcript_en, transcript_native, clean_files]))
    )

    raw_crop = (crop_type or "").strip()
    is_auto = raw_crop.lower() in ("", "auto", "unknown", "auto-detect")
    if is_auto:
        if explicit_evidence_crop:
            inferred_crop = explicit_evidence_crop
            crop_source = "voice_notes_or_filename"
        else:
            inferred_crop = "Auto"
            crop_source = "visual_cross_crop_rag"
    elif explicit_evidence_crop and explicit_evidence_crop.lower() != raw_crop.lower():
        # If voice note / notes / filename explicitly identify another crop (e.g. potato), prefer the evidence
        inferred_crop = explicit_evidence_crop
        crop_source = "evidence_override"
    else:
        inferred_crop = raw_crop
        crop_source = "user_selected"

    # Infer age in days if present in voice/notes
    inferred_age = crop_age_days
    if inferred_age is None:
        m = re.search(r"(\d{1,3})\s*(?:days?|day old)", combined_text)
        if m:
            inferred_age = int(m.group(1))

    # Infer growth stage from age
    inferred_stage = growth_stage
    if not inferred_stage or inferred_stage.lower() in ("unknown", "auto", ""):
        if inferred_age is not None:
            if inferred_age < 25:
                inferred_stage = "Seedling / Early Vegetative"
            elif inferred_age < 40:
                inferred_stage = "Vegetative"
            elif inferred_age < 65:
                inferred_stage = "Flowering / Early Fruiting"
            else:
                inferred_stage = "Fruiting / Maturity"
        else:
            inferred_stage = "Unspecified"

    weather_events: List[str] = []
    if any(w in combined_text for w in ("rain", "rainfall", "wet", "monsoon", "drizzle")):
        weather_events.append("heavy rainfall / prolonged leaf wetness")
    if any(w in combined_text for w in ("humid", "humidity", "fog", "dew")):
        weather_events.append("high humidity")
    if any(w in combined_text for w in ("dry", "drought", "hot", "heat")):
        weather_events.append("hot and dry conditions")
    if observed_weather and observed_weather.strip():
        weather_events.append(observed_weather.strip())

    meteo = fetch_open_meteo_weather(district)

    return {
        "crop_type": inferred_crop or "Auto",
        "crop_source": crop_source,
        "crop_age_days": inferred_age,
        "growth_stage": inferred_stage,
        "weather_events": list(dict.fromkeys(weather_events)),
        "open_meteo": meteo,
        "farmer_observations": [s for s in [farmer_notes, transcript_en] if s and s.strip()],
    }
