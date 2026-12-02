"""FastAPI router preserving existing Crop Recommendation, IoT Sensor, and Govt Portal services."""

import sys
from datetime import datetime
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException, Request

# Ensure smartcrop_backend is on sys.path so existing services import cleanly
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.crop_service import CropRecommender
from services.iot_service import IOTSimulator
from .translations import MANDI_TRANS, STATES_TRANS, translate_crop
from govt_integrations import (
    enam_scraper,
    agmarknet_scraper,
    mkisan_fetcher,
    myscheme_scraper,
    pmfby_checker,
)
from govt_integrations.govt_routes import init_all as init_govt

router = APIRouter()

crop_recommender = CropRecommender()
iot_simulator = IOTSimulator()
try:
    init_govt()
except Exception:
    pass


@router.post("/api/predict_crop")
async def predict_crop(request: Request, lang: str = "en"):
    data = await request.json()
    required = ["nitrogen", "phosphorus", "potassium", "temperature", "humidity", "ph", "rainfall"]
    if not all(k in data for k in required):
        raise HTTPException(status_code=400, detail={"error": "Missing required fields", "required": required})
    features = [float(data[k]) for k in required]
    rec = crop_recommender.predict(features)
    return {
        "success": True,
        "crop": translate_crop(rec["crop"], lang),
        "crop_raw": rec["crop"],
        "confidence": rec["confidence"],
        "crop_info": crop_recommender.get_crop_info(rec["crop"]),
        "input": data,
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/api/sensor_data")
def get_sensor_data():
    return {
        "success": True,
        "current_data": iot_simulator.get_current_data(),
        "alerts": iot_simulator.get_alerts(),
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/api/sensor_data/analytics")
def get_sensor_analytics():
    return {"success": True, "analytics": iot_simulator.get_analytics(), "timestamp": datetime.now().isoformat()}


@router.get("/api/sensor_scenarios")
def get_scenarios():
    return {"success": True, "scenarios": iot_simulator.get_scenarios(), "current_scenario": iot_simulator.scenario}


@router.post("/api/sensor_scenarios/{scenario_name}")
def set_scenario(scenario_name: str):
    if not iot_simulator.set_scenario(scenario_name):
        raise HTTPException(status_code=400, detail="Invalid scenario name")
    return {"success": True, "new_scenario": scenario_name, "current_data": iot_simulator.get_current_data()}


@router.get("/api/govt/dashboard")
def govt_dashboard(state: str = "Karnataka", lang: str = "en"):
    mandi_prices = enam_scraper.get_mandi_prices(state=state, limit=100)
    advisories = mkisan_fetcher.get_advisories(state=state, limit=5)
    alerts = agmarknet_scraper.get_market_alerts()
    schemes = myscheme_scraper.get_all_schemes()
    deadlines = pmfby_checker.get_enrollment_deadlines()
    return {
        "success": True,
        "dashboard": {
            "mandi_prices_available": len(mandi_prices),
            "active_advisories": len(advisories),
            "recent_advisories": advisories[:3],
            "market_alerts": len(alerts),
            "critical_alerts": [a for a in alerts if a.get("severity") in ("critical", "high")][:3],
            "total_schemes": len(schemes),
            "insurance_deadlines": deadlines,
            "state": STATES_TRANS.get(state, {}).get(lang, state) if lang != "en" else state,
            "last_updated": datetime.now().isoformat(),
        },
    }


@router.get("/api/govt/mandi/prices")
def mandi_prices(state: Optional[str] = None, commodity: Optional[str] = None, mandi: Optional[str] = None, limit: int = 50, lang: str = "en"):
    prices = enam_scraper.get_mandi_prices(state=state, commodity=commodity, mandi=mandi, limit=limit)
    if lang != "en":
        localized = []
        for p in prices:
            item = dict(p)
            item["commodity"] = translate_crop(p.get("commodity"), lang)
            item["state"] = STATES_TRANS.get(p.get("state"), {}).get(lang, p.get("state"))
            item["mandi"] = MANDI_TRANS.get(p.get("mandi"), {}).get(lang, p.get("mandi"))
            localized.append(item)
        prices = localized
    return {"success": True, "source": "eNAM", "count": len(prices), "data": prices}


@router.get("/api/govt/mandi/states")
def mandi_states():
    return {"success": True, "states": enam_scraper.get_states()}


@router.get("/api/govt/mandi/commodities")
def mandi_commodities():
    return {"success": True, "commodities": enam_scraper.get_commodities()}


@router.get("/api/govt/advisory/feed")
def advisory_feed(category: Optional[str] = None, state: Optional[str] = None, limit: int = 20):
    items = mkisan_fetcher.get_advisories(category=category, state=state, limit=limit)
    return {"success": True, "source": "mKisan", "count": len(items), "data": items}


@router.get("/api/govt/schemes/list")
def schemes_list(state: Optional[str] = None, farmer_type: Optional[str] = None):
    items = myscheme_scraper.get_all_schemes()
    return {"success": True, "source": "myScheme", "count": len(items), "data": items}


@router.post("/api/govt/schemes/check")
async def schemes_check(request: Request):
    data = await request.json()
    res = myscheme_scraper.check_eligibility(
        crop=data.get("crop"),
        land_hectares=data.get("land_hectares"),
        state=data.get("state"),
        farmer_type=data.get("farmer_type"),
        keywords=data.get("keywords"),
    )
    return {"success": True, **res}


@router.post("/api/govt/insurance/calculate")
async def insurance_calculate(request: Request):
    data = await request.json()
    crop = data.get("crop")
    if not crop:
        raise HTTPException(status_code=400, detail="crop is required")
    res = pmfby_checker.calculate_premium(data.get("season", "Kharif"), crop, float(data.get("area_hectares", 1)))
    if "error" in res:
        raise HTTPException(status_code=404, detail=res["error"])
    return {"success": True, "source": "PMFBY", **res}
