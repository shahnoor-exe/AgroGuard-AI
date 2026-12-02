"""CropDesk FastAPI Application — AI-Powered Crop Advisory & Case Management Assistant."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .ai_provider import get_ai_provider
from .auth import REVIEWER_ROLES, create_access_token, get_current_user, require_officer
from .case_service import (
    approve_case,
    ask_case,
    clarify_case,
    create_multimodal_case,
    get_case_detail,
    list_cases_summary,
    localize_case_advisory,
    request_reupload,
    seed_demo_cases_if_needed,
)
from .config import settings
from .db import ALLOWED_ROLES, _hash_password, get_db, init_db, utc_now_iso, verify_password
from .legacy_router import router as legacy_router
from .rag_service import rag_service
from .schemas import (
    ApproveCaseIn,
    AskCaseIn,
    AskCaseOut,
    CaseCardOut,
    ClarifyCaseIn,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RequestReuploadIn,
    UserOut,
)
from .translations import translate_location, translate_role
from .tts_service import synthesize_text_on_demand


class TTSSpeakIn(BaseModel):
    text: str
    lang: str = "en"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    rag_service.warm_index()
    seed_demo_cases_if_needed()
    yield


app = FastAPI(
    title="CropDesk API",
    description="Problem Statement 19 — AI-Powered Crop Advisory and Case Management Assistant",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=(settings.cors_origins_list != ["*"]),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(legacy_router)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "CropDesk Backend",
        "version": settings.app_version,
        "ai_provider": get_ai_provider().is_available(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/status")
def api_status():
    return {
        "status": "operational",
        "service": "CropDesk",
        "version": settings.app_version,
        "ai_backend": settings.ai_backend,
    }


@app.post("/api/v1/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, lang: str = "en"):
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, username, name, role, preferred_lang, district, password_hash FROM users WHERE username = ?",
            (payload.username.strip().lower(),),
        ).fetchone()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    user = UserOut(
        id=row["id"],
        username=row["username"],
        name=translate_location(row["name"], lang),
        role=row["role"],
        preferred_lang=row["preferred_lang"],
        district=translate_location(row["district"], lang),
    )
    token = create_access_token(user)
    return LoginResponse(access_token=token, user=user)


@app.get("/api/v1/auth/me", response_model=UserOut)
def auth_me(lang: str = "en", user: UserOut = Depends(get_current_user)):
    return UserOut(
        id=user.id,
        username=user.username,
        name=translate_location(user.name, lang),
        role=user.role,
        preferred_lang=user.preferred_lang,
        district=translate_location(user.district, lang),
    )


@app.post("/api/v1/auth/register", response_model=LoginResponse)
def register(payload: RegisterRequest, lang: str = "en"):
    import uuid

    uname = payload.username.strip().lower()
    role = payload.role.strip().lower()
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail=f"Unsupported role '{role}'. Allowed: {', '.join(ALLOWED_ROLES)}")

    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE LOWER(username) = ?", (uname,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Username is already registered")
        uid = f"usr_{uuid.uuid4().hex[:10]}"
        conn.execute(
            """
            INSERT INTO users (id, username, name, role, preferred_lang, district, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                uname,
                payload.name.strip(),
                role,
                payload.preferred_lang or lang,
                payload.district.strip() or "Kolar, Karnataka",
                _hash_password(payload.password),
                utc_now_iso(),
            ),
        )

    user = UserOut(
        id=uid,
        username=uname,
        name=translate_location(payload.name.strip(), lang),
        role=role,
        preferred_lang=payload.preferred_lang or lang,
        district=translate_location(payload.district.strip() or "Kolar, Karnataka", lang),
    )
    token = create_access_token(user)
    return LoginResponse(access_token=token, user=user)


@app.get("/api/v1/auth/roles")
def list_auth_roles(lang: str = "en"):
    demos = [
        ("farmer", "farmer", "farmer123", "Ravi Kumar (Farmer)", "Kolar, Karnataka"),
        ("field_coordinator", "coordinator", "coord123", "Lakshmi Devi (Field Coordinator)", "Mandya KVK Cluster"),
        ("officer", "officer", "officer123", "Dr. Meera Rao (Extension Officer)", "UAS Bengaluru KVK"),
        ("agronomist", "agronomist", "agro123", "Dr. Rajesh Sharma (Agronomist)", "ICAR-IIHR Bengaluru"),
        ("scientist", "scientist", "sci123", "Dr. Kavita Nair (KVK Scientist)", "ICAR Regional Station"),
        ("admin", "admin", "admin123", "Suresh Verma (System Admin)", "State Agriculture Directorate"),
    ]
    return {
        "roles": [
            {
                "id": role_id,
                "label": translate_role(role_id, lang),
                "can_review": role_id in REVIEWER_ROLES,
                "demo_username": uname,
                "demo_password": pw,
                "demo_name": translate_location(name, lang),
                "demo_district": translate_location(dist, lang),
            }
            for role_id, uname, pw, name, dist in demos
        ]
    }


@app.post("/api/v1/cases", response_model=CaseCardOut)
async def submit_case(
    image: Optional[UploadFile] = File(None),
    video: Optional[UploadFile] = File(None),
    audio: Optional[UploadFile] = File(None),
    crop_type: Optional[str] = Form("Tomato"),
    crop_age_days: Optional[int] = Form(None),
    growth_stage: Optional[str] = Form(None),
    observed_weather: Optional[str] = Form(None),
    district: Optional[str] = Form(None),
    farmer_notes: Optional[str] = Form(None),
    language: str = Form("kn"),
    parent_case_id: Optional[str] = Form(None),
    user: UserOut = Depends(get_current_user),
):
    img_bytes = await image.read() if image is not None else None
    vid_bytes = await video.read() if video is not None else None
    if not img_bytes and not vid_bytes:
        raise HTTPException(status_code=400, detail="Please upload a plant photograph or video clip")
    aud_bytes = await audio.read() if audio is not None else None
    return create_multimodal_case(
        user=user,
        image_bytes=img_bytes,
        image_filename=image.filename if image is not None else "frame.jpg",
        audio_bytes=aud_bytes,
        audio_filename=audio.filename if audio is not None else None,
        crop_type=crop_type,
        crop_age_days=crop_age_days,
        growth_stage=growth_stage,
        observed_weather=observed_weather,
        district=district,
        farmer_notes=farmer_notes,
        language=language,
        parent_case_id=parent_case_id,
        video_bytes=vid_bytes,
        video_filename=video.filename if video is not None else None,
        response_lang=language,
    )


@app.get("/api/v1/cases/{case_id}", response_model=CaseCardOut)
def read_case(case_id: str, lang: str = "en", user: UserOut = Depends(get_current_user)):
    case = get_case_detail(case_id, lang=lang)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if user.role == "farmer" and case.farmer_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    return case


@app.post("/api/v1/cases/{case_id}/clarify", response_model=CaseCardOut)
def clarify_case_endpoint(case_id: str, payload: ClarifyCaseIn, user: UserOut = Depends(get_current_user)):
    updated = clarify_case(case_id=case_id, user=user, payload=payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Case not found")
    return updated


@app.post("/api/v1/cases/{case_id}/ask", response_model=AskCaseOut)
def ask_about_case(case_id: str, payload: AskCaseIn, user: UserOut = Depends(get_current_user)):
    case = get_case_detail(case_id, lang="en")
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return ask_case(case_id, payload.question, language=payload.language)


@app.get("/api/v1/cases/{case_id}/localize")
def localize_case_endpoint(case_id: str, lang: str = "kn", user: UserOut = Depends(get_current_user)):
    res = localize_case_advisory(case_id, lang)
    if not res:
        raise HTTPException(status_code=404, detail="Approved case not found")
    return res


@app.post("/api/v1/cases/{case_id}/approve", response_model=CaseCardOut)
def approve_case_endpoint(
    case_id: str,
    payload: ApproveCaseIn,
    officer: UserOut = Depends(require_officer),
):
    updated = approve_case(
        case_id=case_id,
        officer=officer,
        approved_advisory_en=payload.approved_advisory_en,
        selected_causes=payload.selected_causes,
        officer_notes=payload.officer_notes or "",
        target_language=payload.target_language,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Case not found")
    return updated


@app.post("/api/v1/cases/{case_id}/request-reupload", response_model=CaseCardOut)
def request_reupload_endpoint(
    case_id: str,
    payload: RequestReuploadIn,
    lang: str = "en",
    officer: UserOut = Depends(require_officer),
):
    updated = request_reupload(case_id=case_id, officer=officer, reason=payload.reason, lang=lang)
    if not updated:
        raise HTTPException(status_code=404, detail="Case not found")
    return updated


@app.post("/api/v1/cases/{case_id}/followup", response_model=CaseCardOut)
async def submit_followup(
    case_id: str,
    image: UploadFile = File(...),
    farmer_notes: Optional[str] = Form("Follow-up recovery photo uploaded"),
    language: str = Form("kn"),
    user: UserOut = Depends(get_current_user),
):
    parent = get_case_detail(case_id, lang="en")
    if not parent:
        raise HTTPException(status_code=404, detail="Parent case not found")
    img_bytes = await image.read()
    return create_multimodal_case(
        user=user,
        image_bytes=img_bytes,
        image_filename=image.filename or "followup.jpg",
        audio_bytes=None,
        audio_filename=None,
        crop_type=parent.crop_type,
        crop_age_days=(parent.crop_age_days + 7) if parent.crop_age_days else None,
        growth_stage=parent.growth_stage,
        observed_weather="Follow-up recovery check",
        district=parent.district,
        farmer_notes=farmer_notes,
        language=language or parent.language,
        parent_case_id=case_id,
        response_lang=language,
    )


@app.get("/api/v1/cases")
def list_cases(
    status_filter: Optional[str] = None,
    crop: Optional[str] = None,
    lang: str = "en",
    user: UserOut = Depends(get_current_user),
):
    results = list_cases_summary(user=user, status_filter=status_filter, crop=crop, lang=lang)
    return {"success": True, "count": len(results), "cases": results}


@app.get("/api/v1/references")
def list_references(crop: Optional[str] = None, lang: str = "en"):
    docs = rag_service.list_references(crop=crop, lang=lang)
    return {"success": True, "count": len(docs), "references": docs}


@app.get("/api/v1/references/search")
def search_references(q: str, crop: Optional[str] = None, top_k: int = 5, lang: str = "en"):
    hits = rag_service.search(query=q, crop=crop, top_k=top_k, lang=lang)
    return {"success": True, "query": q, "count": len(hits), "results": hits}


@app.post("/api/v1/tts/speak")
def speak_text(payload: TTSSpeakIn):
    fname = synthesize_text_on_demand(payload.text, lang=payload.lang)
    if not fname:
        raise HTTPException(status_code=500, detail="TTS unavailable")
    return {"success": True, "audio_url": f"/api/v1/media/{fname}", "lang": payload.lang}


@app.get("/api/v1/media/{filename}")
def get_media(filename: str):
    safe_name = filename.replace("..", "").lstrip("/\\")
    target = (settings.media_dir / safe_name).resolve()
    if not str(target).startswith(str(settings.media_dir.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Media file not found")
    return FileResponse(target)


import os

# Serve compiled CropDesk web frontend if available (disable when mounted under Gradio Space at `/`)
if os.getenv("CROPDESK_SERVE_STATIC", "1") == "1" and settings.static_dir.exists() and (settings.static_dir / "index.html").exists():
    assets_dir = settings.static_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path in ("health", "docs", "openapi.json", "redoc"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (settings.static_dir / full_path).resolve()
        if full_path and candidate.exists() and candidate.is_file() and str(candidate).startswith(str(settings.static_dir.resolve())):
            return FileResponse(candidate)
        return FileResponse(settings.static_dir / "index.html")
