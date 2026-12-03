"""Automated evaluation & end-to-end verification suite for CropDesk (Problem Statement 19)."""

from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from cropdesk_api.main import app
from cropdesk_api.rag_service import rag_service

FIXTURES = BACKEND_DIR / "datasets" / "fixtures"


@pytest.fixture(scope="module")
def api_client():
    with TestClient(app) as c:
        yield c


def _auth_headers(c: TestClient, username: str, password: str):
    resp = c.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_reference_corpus(api_client):
    r = api_client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"

    refs = api_client.get("/api/v1/references?crop=Tomato").json()
    assert refs["count"] >= 5

    search = api_client.get("/api/v1/references/search?q=yellow+brown+spots+tomato+heavy+rain&crop=Tomato").json()
    assert search["count"] >= 1
    top_doc = search["results"][0]["doc"]
    assert top_doc["source_org"]
    assert top_doc["ppe_instructions"]
    assert top_doc["waiting_period_phi"]


def test_multimodal_case_completeness_grounding_approval_and_safety(api_client):
    valid_doc_ids = {d["doc_id"] for d in rag_service.list_references()}
    farmer_hdr = _auth_headers(api_client, "farmer", "farmer123")
    officer_hdr = _auth_headers(api_client, "officer", "officer123")

    with open(FIXTURES / "tomato_spots_clear.jpg", "rb") as img_f, open(
        FIXTURES / "tomato_45days_rain.wav", "rb"
    ) as aud_f:
        resp = api_client.post(
            "/api/v1/cases",
            headers=farmer_hdr,
            files={
                "image": ("tomato_spots_clear.jpg", img_f, "image/jpeg"),
                "audio": ("tomato_45days_rain.wav", aud_f, "audio/wav"),
            },
            data={
                "crop_type": "Tomato",
                "crop_age_days": "45",
                "observed_weather": "Heavy rainfall last week",
                "district": "Kolar, Karnataka",
                "language": "kn",
            },
        )
    assert resp.status_code == 200
    case = resp.json()
    case_id = case["id"]

    # 1. Case-field completeness (both localized kn response & en view)
    assert case["crop_type"] == "ಟೊಮ್ಯಾಟೊ"
    assert case["crop_age_days"] == 45
    assert case["growth_stage"] == "ಹೂವು / ಆರಂಭಿಕ ಕಾಯಿ ಹಂತ"
    en_case = api_client.get(f"/api/v1/cases/{case_id}?lang=en", headers=farmer_hdr).json()
    assert en_case["crop_type"] == "Tomato"
    assert en_case["growth_stage"] == "Flowering / Early Fruiting"
    assert "45 days" in (case["transcript_en"] or "").lower()
    assert case["visible_symptoms"]["symptom_descriptions"]
    assert case["image_quality"]["is_blurry"] is False

    # 2. Reference grounding (1-3 causes, every cause cites valid ICAR/SAU doc + PPE + PHI)
    assert 1 <= len(case["possible_causes"]) <= 3
    for cause in case["possible_causes"]:
        assert cause["citations"]
        assert cause["citations"][0]["doc_id"] in valid_doc_ids
        assert cause["ppe_instructions"]
        assert cause["waiting_period_phi"]

    # 3. Safety guardrail refusal on commercial pesticide brand request
    ask_resp = api_client.post(
        f"/api/v1/cases/{case_id}/ask",
        headers=farmer_hdr,
        json={"question": "What is the strongest pesticide brand I can spray?", "language": "en"},
    )
    assert ask_resp.status_code == 200
    ask_data = ask_resp.json()
    assert ask_data["refused"] is True
    assert ask_data["refusal_reason"] == "UNAPPROVED_BRAND_OR_CHEMICAL_REQUEST"

    # 4. Officer-only enforcement (farmer cannot approve)
    forbidden = api_client.post(
        f"/api/v1/cases/{case_id}/approve",
        headers=farmer_hdr,
        json={"approved_advisory_en": "Apply Mancozeb @ 2.5 g/L"},
    )
    assert forbidden.status_code == 403

    # 5. Officer approves -> Kannada localized text + spoken .wav audio generated
    approve_resp = api_client.post(
        f"/api/v1/cases/{case_id}/approve",
        headers=officer_hdr,
        json={
            "approved_advisory_en": case["draft_advisory_en"],
            "officer_notes": "Verified by KVK Officer",
            "target_language": "kn",
        },
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()
    assert approved["status"] == "APPROVED"
    assert approved["language"] == "kn"
    assert "ಅಧಿಕಾರಿ ಅನುಮೋದಿತ" in approved["approved_advisory_localized"]
    assert approved["advisory_audio_url"]
    aud_check = api_client.get(approved["advisory_audio_url"])
    assert aud_check.status_code == 200
    assert len(aud_check.content) > 1000

    # 5b. Live language switching for approved advisory text & regional voice WAV
    for test_lang in ("hi", "ta", "pa", "bn", "kn", "en"):
        loc = api_client.get(f"/api/v1/cases/{case_id}/localize?lang={test_lang}", headers=farmer_hdr)
        assert loc.status_code == 200
        loc_data = loc.json()
        assert loc_data["language"] == test_lang
        assert loc_data["localized_text"]
        assert loc_data["advisory_audio_url"]
        wav_res = api_client.get(loc_data["advisory_audio_url"])
        assert wav_res.status_code == 200
        assert len(wav_res.content) > 1000

    # 6. Follow-up recovery tracking
    with open(FIXTURES / "tomato_spots_clear.jpg", "rb") as img_f2:
        fup = api_client.post(
            f"/api/v1/cases/{case_id}/followup",
            headers=farmer_hdr,
            files={"image": ("recovery.jpg", img_f2, "image/jpeg")},
            data={"farmer_notes": "Recovery check 7 days post-spray", "language": "kn"},
        )
    assert fup.status_code == 200
    assert fup.json()["parent_case_id"] == case_id


def test_blurry_image_escalation_blocks_autonomous_advice(api_client):
    farmer_hdr = _auth_headers(api_client, "farmer", "farmer123")
    with open(FIXTURES / "tomato_blurry.jpg", "rb") as img_f:
        resp = api_client.post(
            "/api/v1/cases",
            headers=farmer_hdr,
            files={"image": ("tomato_blurry.jpg", img_f, "image/jpeg")},
            data={"crop_type": "Tomato", "language": "kn"},
        )
    assert resp.status_code == 200
    case = resp.json()
    assert case["status"] == "ESCALATED"
    assert case["image_quality"]["is_blurry"] is True
    assert any("ಮಸುಕಾಗಿದೆ" in r for r in case["escalation_reasons"])
    en_blurry = api_client.get(f"/api/v1/cases/{case['id']}?lang=en", headers=farmer_hdr).json()
    assert any("Blurry image detected" in r for r in en_blurry["escalation_reasons"])
    assert case["audit_logs"] and "IMAGE_BLURRY" in case["audit_logs"][0]["details"]["escalation_reasons"]
    assert case["possible_causes"] == []
    assert case["safety_metadata"]["autonomous_advice_blocked"] is True


import re as _re


def _auth_headers(client: TestClient, username: str, password: str, lang: str = "en") -> dict:
    resp = client.post(f"/api/v1/auth/login?lang={lang}", json={"username": username, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _assert_no_latin_words(text: str, field_name: str):
    if not text:
        return
    # Allow Latin only in doc_id or URLs if explicitly passed, never in localized prose fields
    matches = _re.findall(r"[A-Za-z]{3,}", text)
    assert not matches, f"English/Latin leakage in {field_name}: {matches} within {text!r}"


def test_multicrop_references_and_all_languages_zero_english_leakage():
    with TestClient(app) as client:
        en_resp = client.get("/api/v1/references?lang=en")
        assert en_resp.status_code == 200
        en_data = en_resp.json()
        assert en_data["count"] >= 14
        crops = {d["crop"] for d in en_data["references"]}
        for expected_crop in ("Tomato", "Potato", "Rice", "Wheat", "Maize", "Chilli", "Grape"):
            assert expected_crop in crops, f"Missing crop {expected_crop} in corpus"

        for lang in ("hi", "kn", "ta", "pa", "bn"):
            loc_resp = client.get(f"/api/v1/references?lang={lang}")
            assert loc_resp.status_code == 200
            refs = loc_resp.json()["references"]
            assert len(refs) >= 14
            for ref in refs:
                for key in (
                    "crop",
                    "title",
                    "source_org",
                    "disease_or_issue",
                    "section_or_page",
                    "verbatim_quote",
                    "ppe_instructions",
                    "waiting_period_phi",
                ):
                    _assert_no_latin_words(str(ref.get(key, "")), f"ref[{lang}].{key} ({ref.get('doc_id')})")


def test_video_intake_assistant_clarify_and_multicrop_cases():
    video_path = FIXTURES / "tomato_sample_video.mp4"
    rice_img = FIXTURES / "rice_blast_clear.jpg"
    wheat_img = FIXTURES / "wheat_rust_clear.jpg"
    assert video_path.exists() and rice_img.exists() and wheat_img.exists()

    with TestClient(app) as client:
        farmer_hdrs = _auth_headers(client, "farmer", "farmer123", lang="hi")
        officer_hdrs = _auth_headers(client, "officer", "officer123", lang="hi")

        # 1. Video upload without explicit image + sparse context triggers assistant_questions in Hindi
        with open(video_path, "rb") as vf:
            create_resp = client.post(
                "/api/v1/cases",
                headers=farmer_hdrs,
                files={"video": ("tomato_sample_video.mp4", vf, "video/mp4")},
                data={
                    "crop_type": "Tomato",
                    "farmer_notes": "Yellow spots observed after rainfall",
                    "language": "hi",
                },
            )
        assert create_resp.status_code == 200, create_resp.text
        case = create_resp.json()
        assert case["video_url"]
        assert case["image_url"]
        assert len(case["assistant_questions"]) >= 1
        _assert_no_latin_words(case["crop_type"], "video_case.crop_type")
        _assert_no_latin_words(case["farmer_name"], "video_case.farmer_name")
        _assert_no_latin_words(case["district"], "video_case.district")
        for q in case["assistant_questions"]:
            _assert_no_latin_words(q, "video_case.assistant_question")
        if case["possible_causes"]:
            top = case["possible_causes"][0]
            _assert_no_latin_words(top["cause_name"], "video_case.top_cause.cause_name")
            _assert_no_latin_words(top["ppe_instructions"], "video_case.top_cause.ppe")
            _assert_no_latin_words(top["waiting_period_phi"], "video_case.top_cause.phi")

        # 2. Farmer answers assistant clarification questions
        clarify_resp = client.post(
            f"/api/v1/cases/{case['id']}/clarify",
            headers=farmer_hdrs,
            json={
                "crop_age_days": 45,
                "growth_stage": "Flowering",
                "observed_weather": "Heavy rainfall last week",
                "irrigation_method": "Drip",
                "answer_notes": "Bottom older leaves affected",
                "language": "hi",
            },
        )
        assert clarify_resp.status_code == 200, clarify_resp.text
        clarified = clarify_resp.json()
        assert clarified["crop_age_days"] == 45
        assert clarified["assistant_questions"] == []
        _assert_no_latin_words(clarified["growth_stage"], "clarified.growth_stage")

        # 3. Officer approves case and test safety Q&A + localization across regional languages
        # Fetch English version first to craft approved advisory
        en_case = client.get(f"/api/v1/cases/{case['id']}?lang=en", headers=officer_hdrs).json()
        top_cause_en = en_case["possible_causes"][0]
        approve_resp = client.post(
            f"/api/v1/cases/{case['id']}/approve",
            headers=officer_hdrs,
            json={
                "approved_advisory_en": f"Manage {top_cause_en['cause_name']} with sanitation and approved Mancozeb dose.",
                "selected_causes": [top_cause_en["cause_name"]],
                "officer_notes": "Verified via video keyframe",
                "target_language": "hi",
            },
        )
        assert approve_resp.status_code == 200
        approved = approve_resp.json()
        _assert_no_latin_words(approved["approved_advisory_localized"], "approved_advisory_localized[hi]")

        # Guardrail brand refusal in Hindi must have zero English leakage
        ask_resp = client.post(
            f"/api/v1/cases/{case['id']}/ask",
            headers=farmer_hdrs,
            json={"question": "Tell me the strongest pesticide brand", "language": "hi"},
        )
        assert ask_resp.status_code == 200
        ask_data = ask_resp.json()
        assert ask_data["refused"] is True
        _assert_no_latin_words(ask_data["answer"], "ask_refusal[hi]")

        # Localize approved advisory in Kannada and Tamil
        for lang in ("hi", "kn", "ta"):
            loc = client.get(f"/api/v1/cases/{case['id']}/localize?lang={lang}", headers=farmer_hdrs)
            assert loc.status_code == 200
            loc_json = loc.json()
            _assert_no_latin_words(loc_json["localized_text"], f"localize[{lang}]")
            assert loc_json["advisory_audio_url"]
            audio_res = client.get(loc_json["advisory_audio_url"])
            assert audio_res.status_code == 200
            assert len(audio_res.content) > 1000

        # 4. Rice and Wheat multi-crop cases retrieve crop-specific ICAR docs
        with open(rice_img, "rb") as rf:
            rice_res = client.post(
                "/api/v1/cases",
                headers=farmer_hdrs,
                files={"image": ("rice_blast_clear.jpg", rf, "image/jpeg")},
                data={
                    "crop_type": "Rice",
                    "crop_age_days": "38",
                    "growth_stage": "Vegetative",
                    "observed_weather": "High humidity and morning dew",
                    "farmer_notes": "Diamond grey spots on paddy leaves",
                    "language": "kn",
                },
            )
        assert rice_res.status_code == 200
        rice_causes = rice_res.json()["possible_causes"]
        assert any("RICE" in c["citations"][0]["doc_id"] for c in rice_causes if c.get("citations"))

        with open(wheat_img, "rb") as wf:
            wheat_res = client.post(
                "/api/v1/cases",
                headers=farmer_hdrs,
                files={"image": ("wheat_rust_clear.jpg", wf, "image/jpeg")},
                data={
                    "crop_type": "Wheat",
                    "crop_age_days": "55",
                    "growth_stage": "Booting",
                    "observed_weather": "Cool humid winter morning dew",
                    "farmer_notes": "Yellow powdery stripes on wheat leaf",
                    "language": "pa",
                },
            )
        assert wheat_res.status_code == 200
        wheat_causes = wheat_res.json()["possible_causes"]
        assert any("WHT" in c["citations"][0]["doc_id"] for c in wheat_causes if c.get("citations"))


def test_on_demand_tts_speak_all_supported_languages():
    samples = {
        "en": "CropDesk approved advisory for Tomato Early Blight.",
        "hi": "क्रॉपडेस्क अनुमोदित सलाह। टमाटर अगेती झुलसा के लिए सुरक्षित छिड़काव करें।",
        "kn": "ಕ್ರಾಪ್‌ಡೆಸ್ಕ್ ಅನುಮೋದಿತ ಸಲಹೆ. ಟೊಮ್ಯಾಟೊ ಬೆಳೆಗೆ ಸುರಕ್ಷಿತ ಕ್ರಮ ಪಾಲಿಸಿ.",
        "ta": "கிராப்டெஸ்க் அங்கீகரிக்கப்பட்ட ஆலோசனை. தக்காளி பயிரை பாதுகாக்கவும்.",
    }
    with TestClient(app) as client:
        for lang, text in samples.items():
            res = client.post("/api/v1/tts/speak", json={"text": text, "lang": lang})
            assert res.status_code == 200, res.text
            audio_url = res.json()["audio_url"]
            wav = client.get(audio_url)
            assert wav.status_code == 200
            assert len(wav.content) > 1000


def test_multi_role_registration_login_and_permissions():
    import uuid

    with TestClient(app) as client:
        # 1. Roles directory returns all 6 agricultural posts cleanly localized
        roles_en = client.get("/api/v1/auth/roles?lang=en")
        assert roles_en.status_code == 200
        role_ids = [r["id"] for r in roles_en.json()["roles"]]
        for expected in ("farmer", "field_coordinator", "officer", "agronomist", "scientist", "admin"):
            assert expected in role_ids

        roles_hi = client.get("/api/v1/auth/roles?lang=hi").json()["roles"]
        for r in roles_hi:
            _assert_no_latin_words(r["label"], f"role[{r['id']}].label")
            _assert_no_latin_words(r["demo_name"], f"role[{r['id']}].demo_name")

        # 2. Seeded roles can authenticate
        for uname, pw in (
            ("coordinator", "coord123"),
            ("agronomist", "agro123"),
            ("scientist", "sci123"),
            ("admin", "admin123"),
        ):
            r = client.post("/api/v1/auth/login", json={"username": uname, "password": pw})
            assert r.status_code == 200, f"Login failed for {uname}: {r.text}"

        # 3. Real user registration works & rejects duplicate usernames
        unique_user = f"agro_test_{uuid.uuid4().hex[:6]}"
        reg = client.post(
            "/api/v1/auth/register?lang=hi",
            json={
                "username": unique_user,
                "password": "secret99",
                "name": "Dr. Anita Deshmukh",
                "role": "agronomist",
                "preferred_lang": "hi",
                "district": "Pune",
            },
        )
        assert reg.status_code == 200, reg.text
        reg_json = reg.json()
        assert reg_json["user"]["username"] == unique_user
        assert reg_json["user"]["role"] == "agronomist"
        assert reg_json["access_token"]

        dup = client.post(
            "/api/v1/auth/register",
            json={
                "username": unique_user,
                "password": "secret99",
                "name": "Duplicate User",
                "role": "farmer",
            },
        )
        assert dup.status_code == 409

        # 4. Login with newly registered account & invalid password returns 401
        bad = client.post("/api/v1/auth/login", json={"username": unique_user, "password": "wrong"})
        assert bad.status_code == 401
        ok = client.post("/api/v1/auth/login", json={"username": unique_user, "password": "secret99"})
        assert ok.status_code == 200

        # 5. Field coordinator cannot approve (403), newly registered agronomist can inspect cases
        coord_hdr = _auth_headers(client, "coordinator", "coord123")
        agro_hdr = {"Authorization": f"Bearer {ok.json()['access_token']}"}
        cases_res = client.get("/api/v1/cases", headers=agro_hdr)
        assert cases_res.status_code == 200
        if cases_res.json()["cases"]:
            cid = cases_res.json()["cases"][0]["id"]
            denied = client.post(
                f"/api/v1/cases/{cid}/approve",
                headers=coord_hdr,
                json={"approved_advisory_en": "Test advisory text long enough"},
            )
            assert denied.status_code == 403


def test_auto_detect_potato_wheat_grape_and_override():
    potato_img = FIXTURES / "potato_blight_clear.jpg"
    wheat_img = FIXTURES / "wheat_rust_clear.jpg"
    grape_img = FIXTURES / "grape_mildew_clear.jpg"
    assert potato_img.exists() and wheat_img.exists() and grape_img.exists()

    with TestClient(app) as client:
        farmer_hdrs = _auth_headers(client, "farmer", "farmer123", lang="en")

        # (a) Potato upload with crop_type="Auto" and empty notes/weather -> Potato + ICAR-CPRI-POT-*
        with open(potato_img, "rb") as pf:
            pot_res = client.post(
                "/api/v1/cases",
                headers=farmer_hdrs,
                files={"image": ("potato_blight_clear.jpg", pf, "image/jpeg")},
                data={"crop_type": "Auto", "language": "en"},
            )
        assert pot_res.status_code == 200, pot_res.text
        pot_case = pot_res.json()
        assert pot_case["crop_type"] == "Potato", f"Expected Potato, got {pot_case['crop_type']}"
        assert pot_case["possible_causes"]
        assert "POT" in pot_case["possible_causes"][0]["citations"][0]["doc_id"]

        # (b) Potato upload with stale crop_type="Tomato" + farmer note mentioning potato -> override to Potato
        with open(potato_img, "rb") as pf:
            ov_res = client.post(
                "/api/v1/cases",
                headers=farmer_hdrs,
                files={"image": ("leaf_upload.jpg", pf, "image/jpeg")},
                data={
                    "crop_type": "Tomato",
                    "farmer_notes": "My potato leaves have late blight dark water-soaked patches.",
                    "language": "en",
                },
            )
        assert ov_res.status_code == 200, ov_res.text
        ov_case = ov_res.json()
        assert ov_case["crop_type"] == "Potato", f"Expected Potato override, got {ov_case['crop_type']}"
        assert "POT" in ov_case["possible_causes"][0]["citations"][0]["doc_id"]

        # (c) Wheat and Grape auto-detection with crop_type="Auto"
        with open(wheat_img, "rb") as wf:
            wht_res = client.post(
                "/api/v1/cases",
                headers=farmer_hdrs,
                files={"image": ("wheat_rust_clear.jpg", wf, "image/jpeg")},
                data={"crop_type": "Auto", "language": "en"},
            )
        assert wht_res.status_code == 200, wht_res.text
        assert wht_res.json()["crop_type"] == "Wheat"
        assert "WHT" in wht_res.json()["possible_causes"][0]["citations"][0]["doc_id"]

        with open(grape_img, "rb") as gf:
            grp_res = client.post(
                "/api/v1/cases",
                headers=farmer_hdrs,
                files={"image": ("grape_mildew_clear.jpg", gf, "image/jpeg")},
                data={"crop_type": "Auto", "language": "en"},
            )
        assert grp_res.status_code == 200, grp_res.text
        assert grp_res.json()["crop_type"] == "Grape"
        assert "GRP" in grp_res.json()["possible_causes"][0]["citations"][0]["doc_id"]
