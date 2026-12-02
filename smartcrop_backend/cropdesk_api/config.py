"""Central configuration for CropDesk."""

import os
from pathlib import Path
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("CROPDESK_DATA_DIR", str(BASE_DIR)))


class Settings(BaseSettings):
    app_name: str = "CropDesk"
    app_version: str = "3.0.0"
    ai_backend: str = os.getenv("AI_BACKEND", "oss_local")  # oss_local | nexus_ai
    cors_origins_raw: str = os.getenv("CORS_ORIGINS", "*")

    # Nexus AI optional adapter config
    nexus_base_url: str = os.getenv("NEXUS_BASE_URL", "")
    nexus_api_key: str = os.getenv("NEXUS_API_KEY", "")

    # Storage paths
    db_path: Path = DATA_DIR / "cropdesk.db"
    media_dir: Path = DATA_DIR / "media"
    qdrant_dir: Path = DATA_DIR / "qdrant_data"
    corpus_dir: Path = BASE_DIR / "datasets" / "references"
    static_dir: Path = BASE_DIR / "static"

    @property
    def cors_origins_list(self) -> list[str]:
        raw = (self.cors_origins_raw or "*").strip()
        if raw == "*":
            return ["*"]
        return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]

    # Auth
    jwt_secret: str = os.getenv("CROPDESK_JWT_SECRET", "cropdesk-local-dev-secret-change-in-prod")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    # Escalation & Safety thresholds
    blur_laplacian_threshold: float = 80.0
    min_brightness: float = 35.0
    max_brightness: float = 235.0
    min_leaf_ratio: float = 0.08
    min_confidence_threshold: float = 0.65
    min_cause_margin: float = 0.10

    # OSS Model configuration
    whisper_model_size: str = os.getenv("WHISPER_MODEL_SIZE", "base")
    embedding_model_name: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_vlm_model: str = os.getenv("OLLAMA_VLM_MODEL", "qwen2.5vl:3b")
    ollama_llm_model: str = os.getenv("OLLAMA_LLM_MODEL", "qwen2.5:3b")


settings = Settings()
for _d in (settings.media_dir, settings.qdrant_dir, settings.corpus_dir, settings.static_dir):
    _d.mkdir(parents=True, exist_ok=True)
