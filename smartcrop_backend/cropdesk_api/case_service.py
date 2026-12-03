"""Case lifecycle orchestration service (multimodal intake, video, clarification, localization, audit)."""

import json
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ai_provider import get_ai_provider
from .config import settings
from .db import get_db, log_audit, utc_now_iso
from .quality_gate import assess_image_quality
from .safety_engine import answer_case_question_safely, evaluate_case_and_safety
from .schemas import AskCaseOut, CaseCardOut, ClarifyCaseIn, ImageQualityOut, PossibleCauseOut, UserOut
from .speech_service import transcribe_voice_note
from .translations import (
    localize_case_card_dict,
    translate_crop,
    translate_location,
    translate_stage,
)
from .tts_service import localize_advisory_text, synthesize_advisory_audio
from .video_service import extract_best_frame_and_audio
from .vision_service import extract_farm_context, extract_visual_symptoms


def _new_case_id() -> str:
    return f"CD-{secrets.token_hex(4).upper()}"


def _row_to_raw_dict(row, audit_rows=None) -> Dict[str, Any]:
    quality = ImageQualityOut(**json.loads(row["image_quality_json"]))
    causes = [PossibleCauseOut(**c).model_dump() for c in json.loads(row["possible_causes_json"] or "[]")]
    keys = row.keys()
    video_p = row["video_path"] if "video_path" in keys else None
    aq_json = row["assistant_questions_json"] if "assistant_questions_json" in keys else "[]"
    return {
        "id": row["id"],
        "farmer_id": row["farmer_id"],
        "farmer_name": row["farmer_name"] if "farmer_name" in keys else None,
        "parent_case_id": row["parent_case_id"],
        "status": row["status"],
        "crop_type": row["crop_type"],
        "crop_age_days": row["crop_age_days"],
        "growth_stage": row["growth_stage"],
        "language": row["language"],
        "district": row["district"],
        "farmer_notes": row["farmer_notes"],
        "image_url": f"/api/v1/media/{row['image_path']}",
        "video_url": f"/api/v1/media/{video_p}" if video_p else None,
        "image_quality": quality.model_dump(),
        "audio_url": f"/api/v1/media/{row['audio_path']}" if row["audio_path"] else None,
        "transcript_native": row["transcript_native"],
        "transcript_en": row["transcript_en"],
        "weather_context": json.loads(row["weather_context_json"] or "{}"),
        "visible_symptoms": json.loads(row["visible_symptoms_json"] or "{}"),
        "confidence_score": row["confidence_score"] or 0.0,
        "escalation_reasons": json.loads(row["escalation_reasons_json"] or "[]"),
        "assistant_questions": json.loads(aq_json or "[]"),
        "possible_causes": causes,
        "draft_advisory_en": row["draft_advisory_en"],
        "approved_advisory_en": row["approved_advisory_en"],
        "approved_advisory_localized": row["approved_advisory_localized"],
        "advisory_audio_url": f"/api/v1/media/{row['advisory_audio_path']}" if row["advisory_audio_path"] else None,
        "safety_metadata": json.loads(row["safety_metadata_json"] or "{}"),
        "officer_id": row["officer_id"],
        "officer_notes": row["officer_notes"],
        "approved_at": row["approved_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "audit_logs": [
            {
                "id": a["id"],
                "actor_id": a["actor_id"],
                "action": a["action"],
                "details": json.loads(a["details_json"] or "{}"),
                "created_at": a["created_at"],
            }
            for a in (audit_rows or [])
        ],
    }


def create_multimodal_case(
    user: UserOut,
    image_bytes: Optional[bytes],
    image_filename: Optional[str],
    audio_bytes: Optional[bytes],
    audio_filename: Optional[str],
    crop_type: Optional[str],
    crop_age_days: Optional[int],
    growth_stage: Optional[str],
    observed_weather: Optional[str],
    district: Optional[str],
    farmer_notes: Optional[str],
    language: str,
    parent_case_id: Optional[str] = None,
    video_bytes: Optional[bytes] = None,
    video_filename: Optional[str] = None,
    response_lang: Optional[str] = None,
) -> CaseCardOut:
    case_id = _new_case_id()
    video_name: Optional[str] = None
    audio_name: Optional[str] = None
    extracted_video_audio: Optional[Path] = None

    if video_bytes:
        vid_ext = Path(video_filename or "clip.mp4").suffix.lower() or ".mp4"
        video_name = f"{case_id}_video{vid_ext}"
        vid_path = settings.media_dir / video_name
        vid_path.write_bytes(video_bytes)
        frame_name = f"{case_id}_leaf.jpg"
        frame_path = settings.media_dir / frame_name
        vid_aud_path = settings.media_dir / f"{case_id}_vid_audio.wav"
        ok_frame, extracted_video_audio = extract_best_frame_and_audio(vid_path, frame_path, vid_aud_path)
        if not image_bytes and ok_frame:
            img_name = frame_name
            img_path = frame_path
        else:
            img_ext = Path(image_filename or "upload.jpg").suffix.lower() or ".jpg"
            img_name = f"{case_id}_leaf{img_ext}"
            img_path = settings.media_dir / img_name
            if image_bytes:
                img_path.write_bytes(image_bytes)
    else:
        img_ext = Path(image_filename or "upload.jpg").suffix.lower() or ".jpg"
        img_name = f"{case_id}_leaf{img_ext}"
        img_path = settings.media_dir / img_name
        if image_bytes:
            img_path.write_bytes(image_bytes)

    transcript_native: Optional[str] = None
    transcript_en: Optional[str] = None

    if audio_bytes:
        aud_ext = Path(audio_filename or "voice.webm").suffix.lower() or ".webm"
        audio_name = f"{case_id}_voice{aud_ext}"
        aud_path = settings.media_dir / audio_name
        aud_path.write_bytes(audio_bytes)
        transcript_native, transcript_en, _ = transcribe_voice_note(aud_path, language=language)
    elif extracted_video_audio is not None:
        audio_name = extracted_video_audio.name
        transcript_native, transcript_en, _ = transcribe_voice_note(extracted_video_audio, language=language)

    quality = assess_image_quality(img_path)
    symptoms = extract_visual_symptoms(img_path) if not quality.is_non_plant else {
        "symptom_descriptions": ["Insufficient plant foliage visible in image"],
        "uncertainty_note": "Image features alone cannot distinguish between fungal leaf blights and bacterial spots without field & weather context.",
    }
    context = extract_farm_context(
        crop_type=crop_type,
        crop_age_days=crop_age_days,
        growth_stage=growth_stage,
        observed_weather=observed_weather,
        district=district or user.district,
        farmer_notes=farmer_notes,
        transcript_en=transcript_en,
        transcript_native=transcript_native,
        image_filename=image_filename,
        video_filename=video_filename,
        symptoms=symptoms,
    )

    safety_res = evaluate_case_and_safety(quality=quality, symptoms=symptoms, context=context)
    resolved_crop = safety_res.get("resolved_crop") or context["crop_type"]
    context["crop_type"] = resolved_crop
    provider = get_ai_provider()
    draft_summary = provider.synthesize_case_summary(
        crop=resolved_crop,
        symptoms=symptoms,
        context=context,
        causes=safety_res["possible_causes"],
    )

    now = utc_now_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO cases (
                id, farmer_id, parent_case_id, status, crop_type, crop_age_days, growth_stage,
                language, district, farmer_notes, image_path, video_path, image_quality_json,
                audio_path, transcript_native, transcript_en, weather_context_json,
                visible_symptoms_json, confidence_score, escalation_reasons_json,
                assistant_questions_json, possible_causes_json, draft_advisory_en,
                safety_metadata_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                user.id,
                parent_case_id,
                safety_res["status"],
                context["crop_type"],
                context["crop_age_days"],
                context["growth_stage"],
                language,
                district or user.district,
                farmer_notes,
                img_name,
                video_name,
                quality.model_dump_json(),
                audio_name,
                transcript_native,
                transcript_en,
                json.dumps(
                    {
                        "weather_events": context["weather_events"],
                        "open_meteo": context["open_meteo"],
                        "farmer_observations": context["farmer_observations"],
                    },
                    ensure_ascii=False,
                ),
                json.dumps(symptoms, ensure_ascii=False),
                safety_res["confidence_score"],
                json.dumps(safety_res["escalation_reasons"], ensure_ascii=False),
                json.dumps(safety_res.get("assistant_questions", []), ensure_ascii=False),
                json.dumps(safety_res["possible_causes"], ensure_ascii=False),
                draft_summary,
                json.dumps(safety_res["safety_metadata"], ensure_ascii=False),
                now,
                now,
            ),
        )
        log_audit(
            conn,
            case_id,
            user.id,
            "ESCALATED" if safety_res["status"] == "ESCALATED" else "CREATED",
            {"escalation_reasons": safety_res["escalation_reasons"], "quality_score": quality.quality_score, "has_video": bool(video_name)},
        )

    return get_case_detail(case_id, lang=response_lang or language)


def list_cases_summary(
    user: UserOut,
    status_filter: Optional[str] = None,
    crop: Optional[str] = None,
    lang: str = "en",
) -> List[Dict[str, Any]]:
    query = """
        SELECT c.*, u.name AS farmer_name
        FROM cases c
        JOIN users u ON c.farmer_id = u.id
        WHERE 1=1
    """
    params: List[str] = []
    if user.role == "farmer":
        query += " AND c.farmer_id = ?"
        params.append(user.id)
    if status_filter:
        query += " AND c.status = ?"
        params.append(status_filter)
    if crop:
        query += " AND LOWER(c.crop_type) = LOWER(?)"
        params.append(crop)
    query += " ORDER BY c.updated_at DESC"

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()

    results = []
    for r in rows:
        results.append(
            {
                "id": r["id"],
                "farmer_id": r["farmer_id"],
                "farmer_name": translate_location(r["farmer_name"], lang),
                "parent_case_id": r["parent_case_id"],
                "status": r["status"],
                "crop_type": translate_crop(r["crop_type"], lang),
                "crop_age_days": r["crop_age_days"],
                "growth_stage": translate_stage(r["growth_stage"], lang),
                "language": r["language"],
                "district": translate_location(r["district"], lang),
                "confidence_score": r["confidence_score"],
                "image_url": f"/api/v1/media/{r['image_path']}",
                "advisory_audio_url": f"/api/v1/media/{r['advisory_audio_path']}" if r["advisory_audio_path"] else None,
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
        )
    return results


def get_case_detail(case_id: str, lang: str = "en") -> Optional[CaseCardOut]:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT c.*, u.name AS farmer_name
            FROM cases c
            JOIN users u ON c.farmer_id = u.id
            WHERE c.id = ?
            """,
            (case_id,),
        ).fetchone()
        if not row:
            return None
        audits = conn.execute(
            "SELECT * FROM case_audit_logs WHERE case_id = ? ORDER BY id ASC",
            (case_id,),
        ).fetchall()
    raw = _row_to_raw_dict(row, audits)
    return CaseCardOut(**localize_case_card_dict(raw, lang))


def clarify_case(case_id: str, user: UserOut, payload: ClarifyCaseIn) -> Optional[CaseCardOut]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if not row:
        return None

    quality = ImageQualityOut(**json.loads(row["image_quality_json"]))
    symptoms = json.loads(row["visible_symptoms_json"] or "{}")
    merged_notes = " | ".join(
        filter(
            None,
            [
                row["farmer_notes"],
                f"Irrigation: {payload.irrigation_method}" if payload.irrigation_method else None,
                payload.answer_notes,
            ],
        )
    )
    context = extract_farm_context(
        crop_type=row["crop_type"],
        crop_age_days=payload.crop_age_days if payload.crop_age_days is not None else row["crop_age_days"],
        growth_stage=payload.growth_stage or row["growth_stage"],
        observed_weather=payload.observed_weather,
        district=row["district"],
        farmer_notes=merged_notes,
        transcript_en=row["transcript_en"],
        transcript_native=row["transcript_native"],
        symptoms=symptoms,
    )
    safety_res = evaluate_case_and_safety(quality=quality, symptoms=symptoms, context=context)
    resolved_crop = safety_res.get("resolved_crop") or context["crop_type"]
    context["crop_type"] = resolved_crop
    draft_summary = get_ai_provider().synthesize_case_summary(
        crop=resolved_crop,
        symptoms=symptoms,
        context=context,
        causes=safety_res["possible_causes"],
    )

    now = utc_now_iso()
    with get_db() as conn:
        conn.execute(
            """
            UPDATE cases
            SET crop_type = ?,
                crop_age_days = ?,
                growth_stage = ?,
                farmer_notes = ?,
                weather_context_json = ?,
                status = ?,
                confidence_score = ?,
                escalation_reasons_json = ?,
                assistant_questions_json = ?,
                possible_causes_json = ?,
                draft_advisory_en = ?,
                safety_metadata_json = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                resolved_crop,
                context["crop_age_days"],
                context["growth_stage"],
                merged_notes,
                json.dumps(
                    {
                        "weather_events": context["weather_events"],
                        "open_meteo": context["open_meteo"],
                        "farmer_observations": context["farmer_observations"],
                    },
                    ensure_ascii=False,
                ),
                safety_res["status"],
                safety_res["confidence_score"],
                json.dumps(safety_res["escalation_reasons"], ensure_ascii=False),
                json.dumps([], ensure_ascii=False),  # Clear pending questions once answered
                json.dumps(safety_res["possible_causes"], ensure_ascii=False),
                draft_summary,
                json.dumps(safety_res["safety_metadata"], ensure_ascii=False),
                now,
                case_id,
            ),
        )
        log_audit(conn, case_id, user.id, "CLARIFIED", {"notes": payload.answer_notes, "age": context["crop_age_days"]})

    return get_case_detail(case_id, lang=payload.language)


def ask_case(case_id: str, question: str, language: str = "en") -> Optional[AskCaseOut]:
    # Read raw English causes so RAG doc IDs & lookups match consistently, then localize response
    case = get_case_detail(case_id, lang="en")
    if not case:
        return None
    causes_dicts = [c.model_dump() for c in case.possible_causes]
    return answer_case_question_safely(
        question=question,
        crop_type=case.crop_type or "Crop",
        possible_causes=causes_dicts,
        status=case.status,
        language=language,
    )


def localize_case_advisory(case_id: str, target_lang: str) -> Optional[Dict[str, Any]]:
    case = get_case_detail(case_id, lang="en")
    if not case or case.status != "APPROVED":
        return None
    base_en = case.approved_advisory_en or case.draft_advisory_en or ""
    causes_dicts = [c.model_dump() for c in case.possible_causes]
    localized_text = localize_advisory_text(
        english_advisory=base_en,
        crop_type=case.crop_type or "Tomato",
        causes=causes_dicts,
        target_lang=target_lang,
    )
    expected_file = f"{case_id}_advisory_{target_lang}.wav"
    expected_path = settings.media_dir / expected_file
    if not expected_path.exists():
        audio_filename = synthesize_advisory_audio(
            case_id=case_id,
            text=localized_text,
            english_fallback_text=base_en,
            lang=target_lang,
        )
    else:
        audio_filename = expected_file
    return {
        "case_id": case_id,
        "language": target_lang,
        "localized_text": localized_text,
        "advisory_audio_url": f"/api/v1/media/{audio_filename}" if audio_filename else None,
    }


def approve_case(
    case_id: str,
    officer: UserOut,
    approved_advisory_en: str,
    selected_causes: Optional[List[str]] = None,
    officer_notes: str = "",
    target_language: Optional[str] = None,
) -> Optional[CaseCardOut]:
    case = get_case_detail(case_id, lang="en")
    if not case:
        return None

    final_en = approved_advisory_en.strip()
    causes_to_keep = case.possible_causes
    if selected_causes:
        filtered = [c for c in case.possible_causes if c.cause_name in selected_causes]
        if filtered:
            causes_to_keep = filtered

    ppe_items = list(dict.fromkeys(c.ppe_instructions for c in causes_to_keep if c.ppe_instructions))
    phi_items = list(dict.fromkeys(c.waiting_period_phi for c in causes_to_keep if c.waiting_period_phi))
    if ppe_items and "ppe" not in final_en.lower() and "gloves" not in final_en.lower():
        final_en += f"\n\nMandatory Safety (PPE): {ppe_items[0]}"
    if phi_items and "phi" not in final_en.lower() and "waiting" not in final_en.lower():
        final_en += f"\nWaiting Period (PHI): {phi_items[0]}"

    lang = target_language or case.language or "kn"
    localized_text = localize_advisory_text(
        english_advisory=final_en,
        crop_type=case.crop_type or "Tomato",
        causes=[c.model_dump() for c in causes_to_keep],
        target_lang=lang,
    )
    audio_filename = synthesize_advisory_audio(
        case_id=case_id,
        text=localized_text,
        english_fallback_text=final_en,
        lang=lang,
    )

    now = utc_now_iso()
    with get_db() as conn:
        conn.execute(
            """
            UPDATE cases
            SET status = 'APPROVED',
                language = ?,
                approved_advisory_en = ?,
                approved_advisory_localized = ?,
                advisory_audio_path = ?,
                officer_id = ?,
                officer_notes = ?,
                approved_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (lang, final_en, localized_text, audio_filename, officer.id, officer_notes, now, now, case_id),
        )
        log_audit(
            conn,
            case_id,
            officer.id,
            "APPROVED",
            {"target_language": lang, "audio_file": audio_filename, "officer_notes": officer_notes},
        )
    return get_case_detail(case_id, lang=lang)


def request_reupload(case_id: str, officer: UserOut, reason: str, lang: str = "en") -> Optional[CaseCardOut]:
    case = get_case_detail(case_id, lang="en")
    if not case:
        return None
    now = utc_now_iso()
    with get_db() as conn:
        conn.execute(
            """
            UPDATE cases
            SET status = 'REUPLOAD_REQUESTED',
                officer_id = ?,
                officer_notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (officer.id, reason, now, case_id),
        )
        log_audit(conn, case_id, officer.id, "REUPLOAD_REQUESTED", {"reason": reason})
    return get_case_detail(case_id, lang=lang)


def seed_demo_cases_if_needed() -> int:
    """Seeds diverse multi-crop demo cases (Rice, Wheat, Potato, Chilli, Grape) if missing."""
    fixtures = Path(__file__).resolve().parent.parent / "datasets" / "fixtures"
    if not fixtures.exists():
        return 0
    with get_db() as conn:
        existing_crops = {
            (r["crop_type"] or "").lower()
            for r in conn.execute("SELECT DISTINCT crop_type FROM cases").fetchall()
        }
        farmer_row = conn.execute("SELECT * FROM users WHERE id = 'usr_farmer_ravi'").fetchone()
    if not farmer_row:
        return 0
    farmer = UserOut(
        id=farmer_row["id"],
        username=farmer_row["username"],
        name=farmer_row["name"],
        role=farmer_row["role"],
        preferred_lang=farmer_row["preferred_lang"],
        district=farmer_row["district"],
    )

    seeds = [
        ("Rice", "rice_blast_clear.jpg", 38, "Vegetative", "High humidity and morning dew", "Diamond grey-centered leaf spots on paddy"),
        ("Wheat", "wheat_rust_clear.jpg", 55, "Booting", "Cool humid winter morning dew", "Yellow powdery stripes along wheat leaf veins"),
        ("Potato", "potato_blight_clear.jpg", 42, "Tuber Initiation", "Heavy rainfall and cloudy weather", "Dark water-soaked patches on potato leaves"),
        ("Chilli", "chilli_spot_clear.jpg", 60, "Fruiting", "Splashing rain and humid weather", "Sunken brown-black spots on chilli leaves"),
        ("Grape", "grape_mildew_clear.jpg", 50, "Berry Development", "Warm humid cloudy weather", "Ash-white powdery coating on grape leaves"),
    ]
    created = 0
    for crop, fname, age, stage, weather, notes in seeds:
        if crop.lower() in existing_crops:
            continue
        fpath = fixtures / fname
        if not fpath.exists():
            continue
        create_multimodal_case(
            user=farmer,
            image_bytes=fpath.read_bytes(),
            image_filename=fname,
            audio_bytes=None,
            audio_filename=None,
            crop_type=crop,
            crop_age_days=age,
            growth_stage=stage,
            observed_weather=weather,
            district="Kolar, Karnataka",
            farmer_notes=notes,
            language="kn",
        )
        created += 1
    return created
