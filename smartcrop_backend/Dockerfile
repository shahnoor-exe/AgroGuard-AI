FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    CROPDESK_DATA_DIR=/app/data \
    WHISPER_MODEL_SIZE=tiny \
    HF_HOME=/app/hf_cache \
    FASTEMBED_CACHE_PATH=/app/hf_cache

# Native audio/video/speech deps: espeak-ng (regional TTS), ffmpeg (video->wav), libsndfile1, libgomp1
RUN apt-get update && apt-get install -y --no-install-recommends \
    espeak-ng \
    ffmpeg \
    libsndfile1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Non-root user required by Hugging Face Spaces (uid 1000)
RUN useradd -m -u 1000 user
WORKDIR /app

COPY --chown=user:user requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY --chown=user:user . .
RUN mkdir -p /app/data/media /app/data/qdrant_data /app/hf_cache && \
    chown -R user:user /app

USER user
EXPOSE 7860

CMD ["sh", "-c", "uvicorn cropdesk_api.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
