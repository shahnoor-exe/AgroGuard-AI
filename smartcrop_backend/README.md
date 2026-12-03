---
title: CropDesk Backend API
emoji: 🌾
colorFrom: green
colorTo: yellow
sdk: gradio
sdk_version: 6.33.0
app_file: hf_app.py
pinned: false
---

# CropDesk — FastAPI & Multimodal RAG Backend

Production backend for **CropDesk — AI-Powered Crop Advisory and Case Management Assistant** (`https://shahnoor-exe-cropdesk-api.hf.space`).

## Architecture Highlights

- **Entrypoints**:
  - `hf_app.py`: Hugging Face Spaces launcher (`Gradio + ZeroGPU`, mounts the FastAPI `app` directly onto port `7860` with `GRADIO_SSR_MODE=false` and `@spaces.GPU` inference support).
  - `cropdesk_api/main.py`: FastAPI REST application (`/health`, `/api/v1/*`, plus legacy `/api/*` compatibility router).
- **Multimodal Intake Pipeline (`cropdesk_api/case_service.py`, `vision_service.py`, `speech_service.py`)**:
  - **Vision / Video Quality & Lesion Analyzer**: OpenCV sharpness/brightness/greenness checks, HSV + contour lesion geometry profiling (yellow halos, concentric/brown spots, orange rust pustules, white mildew patches, dark water-soaked blight blobs), automatic keyframe extraction from farmer video clips, Open-Meteo real-time weather fallback, and **`Auto` multi-crop identification across 7 supported crops** (`Tomato`, `Potato`, `Rice`, `Wheat`, `Maize`, `Chilli`, `Grape`).
  - **Voice ASR & Regional Glossary**: `faster-whisper` transcription with agricultural glossary normalization across English (`en`), Kannada (`kn`), Hindi (`hi`), Tamil (`ta`), Punjabi (`pa`), and Bengali (`bn`).
- **Hybrid RAG + Safety Engine (`cropdesk_api/rag_service.py`, `safety_engine.py`, `case_service.py`)**:
  - `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` embeddings (`fastembed`) + Qdrant vector search + BM25 lexical fusion over peer-reviewed ICAR / SAU / NIPHM / CIB&RC documents (`datasets/references/icar_sau_corpus.json`).
  - Evidence alignment scoring, low-evidence & missing-context clarification questions (`assistant_questions`), uncertainty flags, PPE + Pre-Harvest Interval (PHI), and banned-chemical / unapproved-brand refusals.
- **Zero-English Regional Localization & Voice (`cropdesk_api/translations.py`, `tts_service.py`)**:
  - Complete translation of crop names, districts, growth stages, disease names, PPE/PHI rules, officer advisories, and verification citations across all 6 languages.
  - On-demand speech synthesis (`POST /api/v1/tts/speak` and `GET /api/v1/cases/{id}/localize`) using Piper / `eSpeak-NG` / Windows SAPI fallbacks.
- **6-Role Authentication (`cropdesk_api/auth.py`, `db.py`)**:
  - Real JWT auth + salted PBKDF2-SHA256 registration & login (`/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/roles`) for:
    - `farmer`, `field_coordinator` (intake & follow-up)
    - `officer`, `agronomist`, `scientist`, `admin` (review, edit, localize, and approve advisories)

## Local Run & Testing

```bash
cd smartcrop_backend
pip install -r requirements.txt
uvicorn cropdesk_api.main:app --host 0.0.0.0 --port 8000
```

Run automated tests (with server stopped so SQLite/Qdrant locks are free):

```bash
cd smartcrop_backend
python -m pytest tests/test_cropdesk_eval.py -v
```
