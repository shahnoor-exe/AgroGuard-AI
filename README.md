# CropDesk — AI-Powered Crop Advisory & Case Management Assistant

**CropDesk** is an AI-powered multimodal crop advisory, case management, and extension-officer verification platform built for **Problem Statement 19: CROPDESK — AI-Powered Crop Advisory and Case Management Assistant**.

- **Live Web App (Vercel):** https://agro-guard-ai-peach.vercel.app
- **Live Backend API (Hugging Face Spaces — Gradio + ZeroGPU):** https://shahnoor-exe-cropdesk-api.hf.space ([API Docs / Swagger](https://shahnoor-exe-cropdesk-api.hf.space/docs))
- **Repository:** https://github.com/shahnoor-exe/CropDesk

---

## Core Capabilities & Specifications

1. **Multimodal Farmer Intake & `Auto` Multi-Crop Identification (`7` Supported Crops)**
   - Supports uploading leaf/plant **photographs**, short **video clips** (automatic sharpness-ranked keyframe extraction via OpenCV), **voice notes** (browser `MediaRecorder` or `.wav`/`.mp3`/`.webm` upload), weather observations, and text notes.
   - **Supported Crops (`ICAR / SAU` Grounded Corpus):** `Tomato`, `Potato`, `Rice`, `Wheat`, `Maize`, `Chilli`, and `Grape`.
   - **Auto-Detect (`crop_type="Auto"`) & Cross-Evidence Override:**
     - Combines OpenCV HSV + contour lesion geometry profiling (`yellow_halo_pct`, `concentric_spots`, `orange_rust_pct`, `elongated_spots`, `spindle_spots`, `large_patch_count`, `white_mildew_pct`, `dark_lesion_pct`), `faster-whisper` speech-to-text transcripts (`transcript_native` / `transcript_en`), farmer notes, and uploaded filenames to identify the correct crop rather than locking onto a single crop.
     - Automatically queries across all crops (`rag_service.search(crop=None)`) when `Auto` is selected, asks targeted clarification (`assistant_questions`), and updates the resolved crop on clarification.
   - **Live Weather Fallback:** Fetches 7-day precipitation and humidity history from **Open-Meteo** by district coordinates when manual weather notes are omitted.

2. **Grounded Hybrid RAG + Agricultural Safety Guardrails**
   - **Retrieval Engine:** `FastEmbed` ONNX (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`) + **Qdrant** local vector store + **BM25 (`rank_bm25`)** reciprocal-rank fusion over verified documents in `smartcrop_backend/datasets/references/icar_sau_corpus.json`.
   - **Strict Grounding:** Every proposed cause (`1–3` ranked possibilities) includes exact ICAR/SAU citation (`doc_id`, `source_org`, `section_or_page`, verbatim snippet), **PPE instructions**, and **Pre-Harvest Interval (PHI)** safety guidance.
   - **Uncertainty & Quality Escalation:** Blurry, dark, overexposed, or non-foliar uploads trigger automatic quality escalation (`ESCALATED`, blocking unsafe autonomous pesticide advice) and prompt for clean re-capture.
   - **Brand/Chemical Guardrails:** Refuses commercial pesticide brand recommendations or banned Class Ia/Ib chemical queries via `/api/v1/cases/{case_id}/ask`.

3. **Zero-English 6-Language Localization & Spoken Regional Audio**
   - **6 Indian & Global Languages:** English (`en`), Kannada (`kn`), Hindi (`hi`), Tamil (`ta`), Punjabi (`pa`), and Bengali (`bn`).
   - Full UI, case cards, disease names, growth stages, crop names, districts, clarification questions, officer advisories, and ICAR/SAU citations adapt cleanly with zero English leakage in regional modes.
   - **Voice Input & Output:**
     - Regional agricultural glossary + `faster-whisper` ASR (`cropdesk_api/speech_service.py`).
     - On-demand TTS (`POST /api/v1/tts/speak` and `GET /api/v1/cases/{id}/localize?lang=...`) using `Piper` / `eSpeak-NG` / Windows SAPI fallbacks (`cropdesk_api/tts_service.py`).

4. **Real Authentication, User Registration & 6 Agricultural Posts / Roles**
   - Real salted `PBKDF2-SHA256` authentication and JWT sessions (`/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/me`, `/api/v1/auth/roles`) stored in SQLite (`cropdesk.db`).
   - **6 Supported Posts:**
     - **Intake / Field Roles:** `farmer`, `field_coordinator`
     - **Extension Review & Approval Workbench Roles:** `officer`, `agronomist`, `scientist`, `admin`
   - Includes a one-click role switcher & full Login / Register modal in both Light and Dark themes.

5. **Dark & Light Mode + Complete Web Suite (`cropdesk_web/`)**
   - Persistent `Light` and `Dark` theme toggle (`data-theme="dark"` / `"light"` in `localStorage`) across all tabs:
     - **Multimodal Intake** (Photo/Video/Voice/Notes + `Auto` crop mode + `Load Tomato Demo` helper)
     - **Case Cards & Advisory** (Ranked causes, citations, Clarify questions, Safe Q&A, Regional Audio playback, 7-day Follow-up tracking)
     - **Officer Workbench** (Approve, edit localized advisories in `en`/`kn`/`hi`/`ta`/`pa`/`bn`, or request re-upload)
     - **ICAR / SAU References** (Filter & search official advisories across all 7 crops)
     - **Crop Advisor, Field Sensors, Govt Hub & Mandi Prices** (Legacy-compatible agronomic advisor, sensor telemetry, KVK/govt schemes, MSP/Mandi rates)

---

## System Architecture

```text
+-------------------------------------------------------------------+
|  CropDesk Web App (cropdesk_web/ — React 18 + Vite 6 on Vercel)   |
|  - Dark/Light Theme | 6 Languages (en, kn, hi, ta, pa, bn)        |
|  - Auth Modal (Login / Register across 6 Agricultural Posts)      |
|  - Intake (Auto/7 Crops) | Cases | Officer Workbench | References |
+---------------------------------+---------------------------------+
                                  | HTTPS REST + JWT + FormData
                                  v
+-------------------------------------------------------------------+
|  CropDesk Backend (smartcrop_backend/ — FastAPI on HF Spaces)     |
|  - hf_app.py (Gradio + ZeroGPU host at `/`, FastAPI `/api/v1/*`)  |
|                                                                   |
|  [Multimodal Intake & Vision]      [Speech & Localization]        |
|  - OpenCV blur/brightness/leaf     - faster-whisper ASR +         |
|  - Lesion hue/contour profiler       6-lang farm glossary         |
|  - Video keyframe extractor        - Zero-English translations    |
|  - Open-Meteo rainfall fallback    - Piper / eSpeak-NG WAV TTS    |
|                                                                   |
|  [Hybrid RAG + Safety Engine]      [Persistence & Auth]           |
|  - FastEmbed MiniLM-L12-v2 +       - SQLite (cases, users,        |
|    Qdrant + BM25 RRF fusion          audit_logs, followups)       |
|  - ICAR/SAU corpus (7 crops)       - PBKDF2-SHA256 + HS256 JWT    |
+-------------------------------------------------------------------+
```

### Repository Layout

```text
CropDesk/
├── .github/workflows/
│   └── sync-hf-space.yml              # Optional CI workflow to sync backend to HF Space
├── cropdesk_web/                      # Active React + Vite production frontend (Vercel root)
│   ├── src/App.jsx                    # Main multi-role UI, Auto intake, Dark/Light mode
│   ├── src/api.js                     # REST client + auth/case/TTS helpers
│   ├── src/i18n.js                    # Complete UI strings in en, kn, hi, ta, pa, bn
│   └── src/index.css                  # Light & Dark theme variables & responsive layout
├── smartcrop_backend/                 # Production FastAPI backend + Hugging Face Space files
│   ├── hf_app.py                      # HF Spaces (Gradio + ZeroGPU) FastAPI mount
│   ├── packages.txt                   # System deps on HF (`espeak-ng`, `ffmpeg`, `libsndfile1`, `libgomp1`)
│   ├── requirements.txt               # Python runtime dependencies
│   ├── cropdesk_api/
│   │   ├── main.py                    # FastAPI app + CORS + SPA static fallback
│   │   ├── config.py                  # Settings (CORS, models, thresholds, storage paths)
│   │   ├── db.py                      # SQLite schema, PBKDF2 hashing, seeded 6 roles & cases
│   │   ├── auth.py                    # JWT creation/validation + role guards
│   │   ├── vision_service.py          # Quality gate, lesion geometry/color, Auto crop detection
│   │   ├── speech_service.py          # Audio transcoding, faster-whisper ASR, 6-lang glossary
│   │   ├── rag_service.py             # Qdrant + FastEmbed + BM25 hybrid retrieval
│   │   ├── safety_engine.py           # Grounded cause ranking, Auto cross-crop RAG, guardrails
│   │   ├── case_service.py            # Case lifecycle, clarification, approval, follow-ups
│   │   ├── translations.py            # Zero-English translation dictionaries & helpers
│   │   ├── tts_service.py             # Regional speech synthesis to WAV
│   │   └── legacy_router.py           # `/api/predict_crop`, `/api/sensor_data`, `/api/govt/dashboard`
│   ├── datasets/
│   │   ├── fixtures/                  # Clear & blurry crop images, video, and audio test fixtures
│   │   └── references/icar_sau_corpus.json
│   └── tests/test_cropdesk_eval.py     # End-to-end automated evaluation test suite
├── smartcrop_mobile/                  # Legacy Flutter client reference
└── README.md
```

---

## Core API Endpoints (`v1`)

| Endpoint | Method | Auth | Purpose |
|---|---|---|---|
| `/health` | `GET` | Public | Backend health, version, AI provider readiness |
| `/api/v1/auth/roles` | `GET` | Public | Lists all 6 agricultural roles + demo accounts |
| `/api/v1/auth/register` | `POST` | Public | Registers a user under any allowed role |
| `/api/v1/auth/login` | `POST` | Public | Authenticates and returns JWT + localized user info |
| `/api/v1/auth/me` | `GET` | JWT | Current authenticated user profile |
| `/api/v1/cases` | `POST` | JWT | Creates multimodal case (`image`/`video`/`audio`, `crop_type="Auto"` or explicit) |
| `/api/v1/cases` | `GET` | JWT | Lists farmer or regional review queue cases |
| `/api/v1/cases/{id}` | `GET` | JWT | Localized Case Card, symptoms, causes, citations, audit trail |
| `/api/v1/cases/{id}/clarify` | `POST` | JWT | Adds age/stage/weather/notes and re-evaluates causes |
| `/api/v1/cases/{id}/ask` | `POST` | JWT | Safety-filtered follow-up Q&A on the case |
| `/api/v1/cases/{id}/approve` | `POST` | Reviewer | Approves/edits advisory & generates localized voice WAV |
| `/api/v1/cases/{id}/request-reupload` | `POST` | Reviewer | Marks case `REUPLOAD_REQUESTED` with reason |
| `/api/v1/cases/{id}/localize` | `GET` | JWT | Live-translates approved advisory & synthesizes audio |
| `/api/v1/cases/{id}/followup` | `POST` | JWT | Links recovery photo to parent case |
| `/api/v1/references` / `search` | `GET` | Public | Lists/searches verified ICAR/SAU corpus in 6 languages |
| `/api/v1/tts/speak` | `POST` | Public | Synthesizes regional WAV audio for any advisory text |

---

## Local Setup & Verification

### 1. Start the Backend (`smartcrop_backend/`)

```bash
cd smartcrop_backend
pip install -r requirements.txt
uvicorn cropdesk_api.main:app --host 0.0.0.0 --port 8000
```

### 2. Run the Frontend (`cropdesk_web/`)

```bash
cd cropdesk_web
npm install
npm run dev      # Dev server on http://localhost:5173 (proxies/targets http://localhost:8000)
npm run build    # Builds production bundle into ../smartcrop_backend/static
```

### 3. Run Automated Evaluation Suite

> Make sure no local server holds SQLite/Qdrant locks on `smartcrop_backend/cropdesk.db` / `qdrant_data/`.

```bash
cd smartcrop_backend
python -m pytest tests/test_cropdesk_eval.py -v
```

---

## Deployment Architecture & Automatic vs. Manual Updates

### Frontend — Vercel (`cropdesk_web/`)
- **Settings:** Root Directory = `cropdesk_web`, Framework = `Vite`, Output Directory = `dist`, Environment Variable `VITE_API_BASE_URL=https://shahnoor-exe-cropdesk-api.hf.space`.
- **Automatic updates:** Connected to GitHub `main` (`shahnoor-exe/CropDesk`). Every push touching `cropdesk_web/` triggers an automatic Vercel rebuild.
- **Note if you rename the GitHub repo:** Open **Vercel Project Settings -> Git** and verify the linked repository reflects `shahnoor-exe/CropDesk` (reconnect if Vercel still points to the old repository slug).

### Backend — Hugging Face Spaces (`smartcrop_backend/` -> `shahnoor-exe/cropdesk-api`)
- **Space SDK / Hardware:** `Gradio` (`sdk_version: 6.33.0`, `app_file: hf_app.py`) on `ZeroGPU [Free]`.
- **Automatic sync via GitHub Actions:** [.github/workflows/sync-hf-space.yml](.github/workflows/sync-hf-space.yml) automatically uploads `smartcrop_backend/` to `shahnoor-exe/cropdesk-api` on every push to `main` once you add your Hugging Face `Write` token as a **GitHub Actions Secret** named `HF_TOKEN` (`Repository Settings -> Secrets and variables -> Actions -> New repository secret`).
- **HF Space Variables / Secrets (`Space Settings -> Variables and secrets`):**
  - `CORS_ORIGINS`: set to your live Vercel URL(s) or `*` (e.g., `https://agro-guard-ai-peach.vercel.app`) so browser API calls succeed without CORS blocks.
  - `CROPDESK_JWT_SECRET`: set as a **Private Secret** in HF Space Settings.
