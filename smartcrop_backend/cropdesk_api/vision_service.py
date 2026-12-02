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
    dark_pct = float(np.sum(v < 45) / pixels * 100.0)
    white_pct = float(np.sum((s < 30) & (v > 195)) / pixels * 100.0)

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    sobel_x = ndimage.sobel(gray / 255.0, axis=0)
    sobel_y = ndimage.sobel(gray / 255.0, axis=1)
    edge_density = float(np.mean(np.sqrt(sobel_x**2 + sobel_y**2)))

    # Lesion contour count (dark/brown spots against green leaf)
    lesion_mask = (((h >= 5) & (h < 28) & (s > 35) & (v < 175)) | (v < 50)).astype(np.uint8) * 255
    contours, _ = cv2.findContours(lesion_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    valid_spots = [cv2.contourArea(c) for c in contours if 12 <= cv2.contourArea(c) <= 8000]
    spot_count = len(valid_spots)
    spot_coverage_pct = float(sum(valid_spots) / pixels * 100.0)

    descriptions: List[str] = []
    if yellow_pct >= 3.0:
        descriptions.append(f"Yellowing / chlorotic halos observed ({yellow_pct:.1f}% leaf area)")
    if brown_pct >= 3.0:
        descriptions.append(f"Yellow-brown to dark brown lesions detected ({brown_pct:.1f}% leaf area)")
    if dark_pct >= 5.0:
        descriptions.append(f"Water-soaked / dark necrotic patches ({dark_pct:.1f}% area)")
    if white_pct >= 4.0:
        descriptions.append(f"Whitish/greyish surface patches ({white_pct:.1f}% area)")
    if spot_count >= 5:
        descriptions.append(f"Multiple discrete leaf spots ({spot_count} lesions, {spot_coverage_pct:.1f}% coverage)")
    if not descriptions:
        descriptions.append("Predominantly green foliage with mild or unclear discoloration")

    severity = "High" if spot_coverage_pct > 25 or brown_pct > 18 else "Medium" if spot_coverage_pct > 8 or brown_pct > 5 else "Low"
    uncertainty_note = "Image features alone cannot distinguish between fungal leaf blights and bacterial spots without field & weather context."

    return {
        "green_pct": round(green_pct, 2),
        "yellow_pct": round(yellow_pct, 2),
        "brown_pct": round(brown_pct, 2),
        "dark_pct": round(dark_pct, 2),
        "white_pct": round(white_pct, 2),
        "edge_density": round(edge_density, 3),
        "spot_count": spot_count,
        "spot_coverage_pct": round(spot_coverage_pct, 2),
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


def extract_farm_context(
    crop_type: Optional[str],
    crop_age_days: Optional[int],
    growth_stage: Optional[str],
    observed_weather: Optional[str],
    district: Optional[str],
    farmer_notes: Optional[str],
    transcript_en: Optional[str],
) -> Dict[str, Any]:
    combined_text = " ".join(filter(None, [observed_weather, farmer_notes, transcript_en])).lower()

    # Infer crop if missing
    inferred_crop = crop_type
    if not inferred_crop or inferred_crop.lower() in ("unknown", "auto", ""):
        for cname, kws in (
            ("Tomato", ("tomato", "ಟೊಮ್ಯಾಟೊ", "टमाटर", "தக்காளி", "ਟਮਾਟਰ", "টমেটো")),
            ("Potato", ("potato", "ಆಲೂಗಡ್ಡೆ", "आलू", "உருளை", "ਆਲੂ", "আলু")),
            ("Rice", ("rice", "paddy", "ಭತ್ತ", "धान", "चावल", "நெல்", "ਝੋਨਾ", "ধান")),
            ("Wheat", ("wheat", "ಗೋಧಿ", "गेहूं", "गेहूँ", "கோதுமை", "ਕਣਕ", "গম")),
            ("Maize", ("maize", "corn", "ಮೆಕ್ಕೆಜೋಳ", "मक्का", "மக்காச்சோளம்", "ਮੱਕੀ", "ভুট্টা")),
            ("Chilli", ("chilli", "pepper", "ಮೆಣಸಿನಕಾಯಿ", "मिर्च", "மிளகாய்", "ਮਿਰਚ", "মরিচ")),
            ("Grape", ("grape", "ದ್ರಾಕ್ಷಿ", "अंगूर", "திராட்சை", "ਅੰਗੂਰ", "আঙুর")),
        ):
            if any(k in combined_text for k in kws):
                inferred_crop = cname
                break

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
        "crop_type": inferred_crop or "Unknown",
        "crop_age_days": inferred_age,
        "growth_stage": inferred_stage,
        "weather_events": list(dict.fromkeys(weather_events)),
        "open_meteo": meteo,
        "farmer_observations": [s for s in [farmer_notes, transcript_en] if s and s.strip()],
    }
