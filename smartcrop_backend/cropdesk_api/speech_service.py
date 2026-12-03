"""Open-source Speech-to-Text (faster-whisper + imageio-ffmpeg) for regional voice notes."""

import logging
import os
import subprocess
import wave
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np

from .config import settings

logger = logging.getLogger(__name__)

_whisper_model = None

# Regional agricultural keyword hints for deterministic normalization when needed
REGIONAL_GLOSSARY = {
    "ಟೊಮ್ಯಾಟೊ": "tomato",
    "ಟೊಮೆಟೊ": "tomato",
    "ಆಲೂಗಡ್ಡೆ": "potato",
    "ಭತ್ತ": "rice paddy",
    "ಗೋಧಿ": "wheat",
    "ಮೆಕ್ಕೆಜೋಳ": "maize corn",
    "ಮೆಣಸಿನಕಾಯಿ": "chilli",
    "ದ್ರಾಕ್ಷಿ": "grape",
    "ಎಲೆ": "leaves",
    "ಹಳದಿ": "yellow",
    "ಕಂದು": "brown",
    "ಚುಕ್ಕೆ": "spots",
    "ಮಳೆ": "heavy rainfall",
    "ದಿನ": "days",
    "45": "45",
    "टमाटर": "tomato",
    "आलू": "potato",
    "धान": "rice paddy",
    "चावल": "rice",
    "गेहूं": "wheat",
    "गेहूँ": "wheat",
    "मक्का": "maize corn",
    "मिर्च": "chilli",
    "अंगूर": "grape",
    "पीला": "yellow",
    "भूरा": "brown",
    "धब्बे": "spots",
    "बारिश": "heavy rainfall",
    "தக்காளி": "tomato",
    "உருளைக்கிழங்கு": "potato",
    "நெல்": "rice paddy",
    "கோதுமை": "wheat",
    "மக்காச்சோளம்": "maize",
    "மிளகாய்": "chilli",
    "திராட்சை": "grape",
    "மழை": "heavy rainfall",
    "புள்ளி": "spots",
    "ਟਮਾਟਰ": "tomato",
    "ਆਲੂ": "potato",
    "ਝੋਨਾ": "rice paddy",
    "ਕਣਕ": "wheat",
    "ਮੱਕੀ": "maize",
    "ਮਿਰਚ": "chilli",
    "ਅੰਗੂਰ": "grape",
    "টমেটো": "tomato",
    "আলু": "potato",
    "ধান": "rice paddy",
    "গম": "wheat",
    "ভুট্টা": "maize",
    "মরিচ": "chilli",
    "আঙুর": "grape",
}


def _get_whisper():
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel(settings.whisper_model_size, device="cpu", compute_type="int8")
    return _whisper_model


def normalize_audio_to_wav(src_path: Path, dst_wav: Path) -> bool:
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(src_path),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dst_wav),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return res.returncode == 0 and dst_wav.exists()
    except Exception as exc:
        logger.warning("ffmpeg audio normalization warning: %s", exc)
        return src_path.suffix.lower() == ".wav"


def _load_wav_float32(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    if sampwidth == 2:
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        audio = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        audio = np.frombuffer(frames, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if n_channels > 1:
        audio = audio.reshape(-1, n_channels).mean(axis=1)
    if framerate != 16000 and len(audio) > 0:
        from scipy.signal import resample
        audio = resample(audio, int(len(audio) * 16000 / framerate)).astype(np.float32)
    return audio


def transcribe_voice_note(audio_path: Path, language: str = "kn") -> Tuple[str, str, Dict[str, str]]:
    """
    Returns (transcript_native, transcript_en, meta).
    Uses local open-source faster-whisper with ffmpeg -> WAV -> float32 NumPy decoding.
    """
    wav_path = audio_path.with_suffix(".16k.wav")
    ok = normalize_audio_to_wav(audio_path, wav_path)
    target = wav_path if ok else audio_path

    lang_code = language if language in ("en", "kn", "hi", "ta", "pa", "bn") else None

    try:
        audio_input = _load_wav_float32(target) if target.suffix.lower() == ".wav" else str(target)
        model = _get_whisper()
        # 1. Auto-detect spoken language & transcribe natively
        segs_native, info = model.transcribe(
            audio_input,
            language=None,
            beam_size=1,
            vad_filter=False,
        )
        detected_lang = getattr(info, "language", lang_code) or lang_code or "en"
        transcript_native = " ".join(s.text.strip() for s in segs_native if s.text.strip()).strip()

        # 2. Translate to English only when spoken audio is non-English
        if detected_lang != "en":
            segs_en, _ = model.transcribe(
                audio_input,
                language=detected_lang,
                task="translate",
                beam_size=1,
                vad_filter=False,
            )
            transcript_en = " ".join(s.text.strip() for s in segs_en if s.text.strip()).strip()
        else:
            transcript_en = transcript_native

        # Apply glossary enrichment if native tokens remain
        for k, v in REGIONAL_GLOSSARY.items():
            if k in transcript_native and v not in transcript_en.lower():
                transcript_en = f"{transcript_en} {v}".strip()

        if wav_path.exists() and wav_path != audio_path:
            try:
                os.remove(wav_path)
            except OSError:
                pass

        return (
            transcript_native or "(No clear speech detected in audio)",
            transcript_en or transcript_native or "",
            {"engine": f"faster-whisper-{settings.whisper_model_size}", "detected_language": getattr(info, "language", language)},
        )
    except Exception as exc:
        logger.warning("Whisper transcription fallback: %s", exc)
        return (
            "(Voice note attached; transcription model unavailable offline)",
            "",
            {"engine": "fallback", "error": str(exc)},
        )
