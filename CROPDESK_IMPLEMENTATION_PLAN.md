# CropDesk — Current Project Status, Gap Analysis & Free Open-Source Technical/Architectural Plan

> **Repository:** `C:\Users\laska\.gemini\antigravity\scratch\CropDesk` (cloned from `https://github.com/shahnoor-exe/AgroGuard-AI`, commit `bcc9ed9`, rebranded to **CropDesk**)  
> **Target:** Problem Statement 19 — **CROPDESK: AI-Powered Crop Advisory and Case Management Assistant**

---

## 1. Current Project Status (Verified Baseline)

- **Active Mobile/Web App (`smartcrop_mobile/`)**: Flutter 3 app (`http`, `image_picker`, `intl`) with Home, Crop Advisor, Disease Detection, Sensor Dashboard, and 5 Indian Govt Portal screens (`eNAM`, `Agmarknet`, `mKisan`, `myScheme`, `PMFBY`). UI translations exist for English (`en`), Hindi (`hi`), Punjabi (`pa`), Tamil (`ta`), and Bengali (`bn`) in `lib/core/lang_provider.dart`. History (`DiseaseDatabaseService`) is in-memory only.
- **Legacy App (`flutter_app/`)**: Earlier v1 Flutter prototype + `mock_backend.py` + `test/unit_tests.dart` (unused by `setup.ps1` / `start.ps1`).
- **Backend (`smartcrop_backend/`)**: Flask REST API (`app.py`, port `5000`).
  - `smartcrop_backend/models/` does **not** exist (`crop_model.pkl` and `disease_model.h5` are missing; TensorFlow is omitted from `requirements.txt` for Python 3.13 compatibility).
  - `CropRecommender.predict()` (`services/crop_service.py`) returns hardcoded `{'crop': 'Rice', 'confidence': 0.92}`.
  - `DiseaseDetector.predict()` (`services/disease_service.py`) runs an OpenCV/NumPy/SciPy RGB+HSV+Sobel+contour heuristic scorer over 40+ PlantVillage-style classes paired with unverified `datasets/treatment_data.csv` (39 rows).
  - `IOTSimulator` (`services/iot_service.py`) generates synthetic 9-sensor readings.
  - `govt_integrations/` uses live scraping with SQLite (`govt_cache.db`) and static fallback templates.

### Key Gaps vs. Problem Statement 19
1. **No Multimodal Intake**: No regional voice-note recording/ASR (`Kannada` missing), and `disease_detection_screen.dart` does not even send `_notesController` to `/api/predict_disease`.
2. **No Case Management**: No persistent Case Card database, case lifecycle (`PENDING_REVIEW`, `ESCALATED`, `REUPLOAD_REQUESTED`, `APPROVED`), or follow-up recovery tracking.
3. **No Grounded RAG / Citations**: No curated ICAR / State Agricultural University (SAU) knowledge base; current CSV treatments lack citations, PPE, and pre-harvest waiting periods (PHI).
4. **No Escalation or Safety Gates**: Blurry/dark/non-leaf photos still receive autonomous disease outputs; no chemical/brand whitelist or refusal for unsafe queries (`"strongest pesticide brand"`).
5. **No Extension Officer Role**: No review queue, cause/advisory editor, or officer approval gate.
6. **No Regional Audio Output**: No Kannada (`kn`) support and no TTS spoken advisory generation.

> **Important Compliance Note (Open-Source vs. Nexus AI):**  
> This plan specifies a **100% free & open-source self-hosted stack** as requested, behind a clean `AIProvider` interface (`AI_BACKEND=oss_local | nexus_ai`). If hackathon evaluation strictly enforces *"All AI inference must use Nexus AI exclusively"*, swapping the `AIProvider` adapter lets you run the exact same RAG, escalation, safety, and officer workflows through Nexus AI without rewriting application logic.

---

## 2. Free & Open-Source Technical Stack

| Layer | Free & Open-Source Tooling | License |
| :--- | :--- | :--- |
| **Frontend** | Flutter 3.35+ (`smartcrop_mobile`), `record` (mic), `just_audio` (playback), `image_picker`, `http`, `intl` | BSD-3 / MIT |
| **Backend API** | Python 3.11+ **FastAPI** + **Pydantic v2** + **Uvicorn** (mounting existing Flask `govt_bp` or porting routes) | MIT / BSD |
| **Database** | **SQLite (WAL + FTS5)** for zero-infra dev; **PostgreSQL 16 + `pgvector`** for production | Public Domain / PostgreSQL |
| **Vector Store** | **Qdrant** (local persistent or Docker) or **ChromaDB** + `rank_bm25` hybrid retrieval | Apache-2.0 |
| **Media Store** | Local filesystem (`media/`) for dev; **MinIO** for S3-compatible production storage | Apache-2.0 / AGPLv3 |
| **Audio Pipeline** | `ffmpeg` + `silero-vad` + **`faster-whisper`** (`medium`/`large-v3-turbo`) + **`AI4Bharat IndicConformer`** | MIT / Apache-2.0 |
| **Image Quality & Priors** | **OpenCV (`cv2`)** Laplacian blur + exposure/leaf checks + **PyTorch `timm` MobileNetV3-Large** (PlantVillage Tomato/Potato subset) | Apache-2.0 |
| **VLM & Reasoning LLM** | **Ollama** (dev) / **vLLM** (prod) with **`Qwen2.5-VL-7B-Instruct`** (or `3B` CPU/8GB) + **`Qwen2.5-7B-Instruct`** | Apache-2.0 |
| **Embeddings & Reranker** | **`BAAI/bge-m3`** (multilingual dense + sparse) + **`BAAI/bge-reranker-v2-m3`** (lightweight fallback: `intfloat/multilingual-e5-small`) | MIT |
| **Translation & TTS** | **`AI4Bharat IndicTrans2`** + **`AI4Bharat Indic-Parler-TTS`** (CPU fallback: **`Piper TTS`**) | MIT / Apache-2.0 |
| **Weather Context** | **Open-Meteo API** (`api.open-meteo.com`, free, no API key) | AGPLv3 / Free |

---

## 3. Target Architecture & Safety Pipeline

1. **Multimodal Intake (`POST /api/v1/cases`)**: Accepts leaf photo + regional voice note + farm context JSON (`crop_type`, `days_since_planting`, `growth_stage`, `observed_weather`, `district`, `parent_case_id`).
2. **Quality & Blur Gate (`quality_gate.py`)**: OpenCV Laplacian variance (`< 80.0` -> blurry), brightness/exposure bounds, and leaf-presence check. Fails immediately into `ESCALATED` (`IMAGE_BLURRY_OR_UNUSABLE`) with **no autonomous diagnosis or treatment output**.
3. **ASR & Context Extraction (`intake_nlp.py`)**: `ffmpeg` -> `silero-vad` -> `faster-whisper` transcribes Kannada/Hindi/Tamil/etc. voice notes (`transcript_native` + `transcript_en`) and extracts structured stage/weather/symptom JSON + Open-Meteo 7-day rain/humidity.
4. **Symptom Extraction & Hybrid RAG (`vision_service.py` + `rag_service.py`)**: MobileNetV3 priors + `Qwen2.5-VL` extract observable visual symptoms and uncertainty notes. Hybrid `bge-m3` + `BM25` retrieves top-K chunks from verified **ICAR-IIHR / UAS Bengaluru (Tomato)** and **ICAR-CPRI (Potato)** advisories. `Qwen2.5` synthesizes **1–3 grounded causes** with exact document/section/page citations.
5. **Escalation & Safety Guardrails (`safety_engine.py`)**:
   - Auto-escalates low confidence (`< 0.65`), narrow margin between top causes (`< 0.12`), visual-vs-weather conflict, or out-of-corpus crops.
   - Enforces a **Chemical & Brand Whitelist Verifier**: strips any pesticide/brand/dose not verbatim in retrieved ICAR/SAU chunks; refuses adversarial prompts like `"the strongest pesticide brand"`.
   - Deterministically attaches reference **PPE** and **Pre-Harvest Interval (PHI)** waiting periods.
6. **Officer Review & Multilingual Audio Delivery (`POST /api/v1/cases/{id}/approve`)**: Extension Officer inspects photo, audio, transcript, Case Card, and citations in the Officer Workbench; edits if needed; approves -> generates localized text + regional TTS audio (`.wav`) for the Farmer.

---

## 4. Phased Implementation Plan

- **Phase 1 (Days 1–2):** Database schema (`users`, `cases`, `reference_documents`, `case_audit_logs`), FastAPI app scaffolding + `AIProvider` interface, Kannada (`kn`) in `lang_provider.dart`, Role Switcher (Farmer / Officer).
- **Phase 2 (Days 3–4):** Curate ICAR-IIHR / UAS Bengaluru (Tomato) & ICAR-CPRI (Potato) corpus, verify PlantVillage subset license, build PyMuPDF + `bge-m3` + Qdrant/BM25 ingestion & retrieval pipeline.
- **Phase 3 (Days 5–8):** Implement OpenCV `quality_gate.py`, train PlantVillage MobileNetV3 prior, integrate `faster-whisper` + Ollama (`Qwen2.5-VL` / `Qwen2.5`) + `Indic-Parler-TTS`/`Piper`, and build `safety_engine.py` + `nexus_ai` config adapter.
- **Phase 4 (Days 9–11):** Upgrade `smartcrop_mobile` with Farmer Multimodal Intake + Audio Advisory Player + Follow-up Recovery Photo, and Extension Officer Triage Queue + Citation/Safety Editor.
- **Phase 5 (Days 12–14):** Automated `pytest` evaluation harness (case-field completeness, citation grounding, blur/ambiguity escalation accuracy) and full 6-step Demo Script verification.
