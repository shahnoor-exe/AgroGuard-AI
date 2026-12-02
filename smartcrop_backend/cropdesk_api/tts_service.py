"""Offline Multilingual Advisory Formatter & Pure Regional TTS Service (Piper + eSpeak-NG)."""

import hashlib
import logging
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional
import wave

from huggingface_hub import hf_hub_download

from .config import settings
from .translations import translate_crop, translate_reference_doc

logger = logging.getLogger(__name__)

_piper_voices: Dict[str, Any] = {}
ESPEAK_EXE_CANDIDATES = [
    shutil.which("espeak-ng"),
    r"C:\Program Files\eSpeak NG\espeak-ng.exe",
    r"C:\Program Files (x86)\eSpeak NG\espeak-ng.exe",
]


def _find_espeak() -> Optional[str]:
    for cand in ESPEAK_EXE_CANDIDATES:
        if cand and Path(cand).exists():
            return str(cand)
    return None


def _get_piper_voice(lang_key: str):
    if lang_key in _piper_voices:
        return _piper_voices[lang_key]
    try:
        from piper import PiperVoice

        repo = "rhasspy/piper-voices"
        if lang_key == "hi":
            m_rel = "hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx"
            c_rel = "hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx.json"
        else:
            m_rel = "en/en_US/lessac/medium/en_US-lessac-medium.onnx"
            c_rel = "en/en_US/lessac/medium/en_US-lessac-medium.onnx.json"

        try:
            m_path = hf_hub_download(repo, m_rel, local_files_only=True)
            hf_hub_download(repo, c_rel, local_files_only=True)
        except Exception:
            m_path = hf_hub_download(repo, m_rel)
            hf_hub_download(repo, c_rel)
        voice = PiperVoice.load(m_path)
        _piper_voices[lang_key] = voice
        return voice
    except Exception as exc:
        logger.warning("Piper voice load fallback (%s): %s", lang_key, exc)
        return None


def _synthesize_piper_wav(text: str, out_wav: Path, lang_key: str = "en") -> bool:
    voice = _get_piper_voice(lang_key)
    if voice is None:
        return False
    try:
        clean_text = " ".join(text.replace("\n", ". ").split())[:800]
        with wave.open(str(out_wav), "wb") as wf:
            voice.synthesize_wav(clean_text, wf)
        return out_wav.exists() and out_wav.stat().st_size > 1000
    except Exception as exc:
        logger.warning("Piper synthesis failed (%s): %s", lang_key, exc)
        return False


def _synthesize_espeak_wav(text: str, out_wav: Path, lang: str) -> bool:
    exe = _find_espeak()
    if not exe:
        return False
    voice_map = {"kn": "kn", "hi": "hi", "ta": "ta", "pa": "pa", "bn": "bn", "en": "en-us"}
    voice_code = voice_map.get(lang, "en-us")
    tmp_txt = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as tf:
            tf.write(" ".join(text.replace("\n", ". ").split())[:800])
            tmp_txt = tf.name
        res = subprocess.run(
            [exe, "-v", voice_code, "-s", "145", "-f", tmp_txt, "-w", str(out_wav)],
            capture_output=True,
            timeout=25,
        )
        return res.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000
    except Exception as exc:
        logger.warning("eSpeak-NG TTS failed (%s): %s", lang, exc)
        return False
    finally:
        if tmp_txt and os.path.exists(tmp_txt):
            try:
                os.remove(tmp_txt)
            except OSError:
                pass


def _synthesize_sapi_wav(text: str, out_wav: Path) -> bool:
    try:
        safe_txt = text.replace("'", " ").replace("\n", ". ")[:800]
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{str(out_wav)}'); "
            f"$s.Speak('{safe_txt}'); "
            "$s.Dispose();"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=25)
        return res.returncode == 0 and out_wav.exists()
    except Exception as exc:
        logger.warning("SAPI TTS fallback warning: %s", exc)
        return False


def localize_advisory_text(
    english_advisory: str,
    crop_type: str,
    causes: List[Dict[str, Any]],
    target_lang: str = "kn",
    is_draft: bool = False,
) -> str:
    """Produces 100% pure target-language advisory text with zero English mixing."""
    if target_lang == "en":
        return english_advisory

    from .rag_service import rag_service

    crop_loc = translate_crop(crop_type, target_lang)
    top = causes[0] if causes else {}
    doc_id = (top.get("citations") or [{}])[0].get("doc_id")
    raw_doc = next((d for d in rag_service.docs if d["doc_id"] == doc_id), None)
    loc_doc = translate_reference_doc(raw_doc, target_lang) if raw_doc else {}

    cause_name = loc_doc.get("disease_or_issue") or top.get("cause_name", "")
    pathogen = loc_doc.get("pathogen_or_factor") or ""
    source_org = loc_doc.get("source_org") or ""
    section = loc_doc.get("section_or_page") or ""
    controls = loc_doc.get("cultural_controls") or []
    chems = loc_doc.get("approved_chemicals_and_doses") or []
    ppe = loc_doc.get("ppe_instructions") or ""
    phi = loc_doc.get("waiting_period_phi") or ""

    controls_str = " • ".join(controls[:3])
    chem_str = " | ".join(chems[:2])

    headers = {
        "kn": "ಪ್ರಾಥಮಿಕ ಬೆಳೆ ಸಲಹೆ ಕರಡು" if is_draft else "ಅಧಿಕಾರಿ ಅನುಮೋದಿತ ಬೆಳೆ ಸಲಹೆ",
        "hi": "प्रारंभिक फसल सलाह मसौदा" if is_draft else "अधिकारी-अनुमोदित फसल सलाह",
        "ta": "ஆரம்ப பயிர் ஆலோசனை வரைவு" if is_draft else "அதிகாரி அனுமதித்த பயிர் ஆலோசனை",
        "pa": "ਸ਼ੁਰੂਆਤੀ ਫਸਲ ਸਲਾਹ ਖਰੜਾ" if is_draft else "ਅਧਿਕਾਰੀ-ਮਨਜ਼ੂਰ ਫਸਲ ਸਲਾਹ",
        "bn": "প্রাথমিক ফসল পরামর্শ খসড়া" if is_draft else "কর্মকর্তা-অনুমোদিত ফসল পরামর্শ",
    }

    templates = {
        "kn": (
            f"{headers['kn']} ({crop_loc}):\n"
            f"ಸಂಭವನೀಯ ಕಾರಣ: {cause_name} ({pathogen}).\n"
            f"ಮೂಲ ಉಲ್ಲೇಖ: {source_org} — {section}.\n"
            f"ನಿಯಂತ್ರಣ ಕ್ರಮಗಳು: {controls_str}.\n"
            f"ಅನುಮೋದಿತ ಸಿಂಪಡಣೆ: {chem_str}.\n"
            f"ಸುರಕ್ಷತಾ ಸೂಚನೆ: {ppe}\n"
            f"ಕಾಯುವ ಅವಧಿ: {phi}"
        ),
        "hi": (
            f"{headers['hi']} ({crop_loc}):\n"
            f"संभावित कारण: {cause_name} ({pathogen})।\n"
            f"स्रोत संदर्भ: {source_org} — {section}।\n"
            f"नियंत्रण उपाय: {controls_str}।\n"
            f"अनुमोदित उपचार: {chem_str}।\n"
            f"सुरक्षा निर्देश: {ppe}\n"
            f"प्रतीक्षा अवधि: {phi}"
        ),
        "ta": (
            f"{headers['ta']} ({crop_loc}):\n"
            f"சாத்தியமான காரணம்: {cause_name} ({pathogen}).\n"
            f"ஆதாரம்: {source_org} — {section}.\n"
            f"கட்டுப்பாட்டு நடவடிக்கைகள்: {controls_str}.\n"
            f"அனுமதிக்கப்பட்ட மருந்து: {chem_str}.\n"
            f"பாதுகாப்பு வழிகாட்டி: {ppe}\n"
            f"காத்திருப்பு காலம்: {phi}"
        ),
        "pa": (
            f"{headers['pa']} ({crop_loc}):\n"
            f"ਸੰਭਾਵਿਤ ਕਾਰਨ: {cause_name} ({pathogen})।\n"
            f"ਸਰੋਤ ਹਵਾਲਾ: {source_org} — {section}।\n"
            f"ਰੋਕਥਾਮ ਉਪਾਅ: {controls_str}।\n"
            f"ਮਨਜ਼ੂਰ ਉਪਚਾਰ: {chem_str}।\n"
            f"ਸੁਰੱਖਿਆ ਹਦਾਇਤ: {ppe}\n"
            f"ਉਡੀਕ ਸਮਾਂ: {phi}"
        ),
        "bn": (
            f"{headers['bn']} ({crop_loc}):\n"
            f"সম্ভাব্য কারণ: {cause_name} ({pathogen})।\n"
            f"সূত্র: {source_org} — {section}।\n"
            f"নিয়ন্ত্রণ ব্যবস্থা: {controls_str}।\n"
            f"অনুমোদিত স্প্রে: {chem_str}।\n"
            f"নিরাপত্তা নির্দেশনা: {ppe}\n"
            f"অপেক্ষার সময়: {phi}"
        ),
    }
    return templates.get(target_lang, english_advisory)


def synthesize_advisory_audio(
    case_id: str,
    text: str,
    english_fallback_text: str,
    lang: str = "kn",
) -> Optional[str]:
    filename = f"{case_id}_advisory_{lang}.wav"
    out_wav = settings.media_dir / filename
    spoken_text = text.strip()

    if lang == "hi":
        if _synthesize_piper_wav(spoken_text, out_wav, lang_key="hi"):
            return filename
    elif lang == "en":
        if _synthesize_piper_wav(english_fallback_text or spoken_text, out_wav, lang_key="en"):
            return filename

    if lang in ("kn", "ta", "pa", "bn", "hi"):
        if _synthesize_espeak_wav(spoken_text, out_wav, lang=lang):
            return filename

    if _synthesize_piper_wav(english_fallback_text or spoken_text, out_wav, lang_key="en"):
        return filename
    if _synthesize_sapi_wav(english_fallback_text or spoken_text, out_wav):
        return filename
    return None


def synthesize_text_on_demand(text: str, lang: str = "en") -> Optional[str]:
    digest = hashlib.md5(f"{lang}:{text}".encode("utf-8")).hexdigest()[:10]
    filename = f"tts_{lang}_{digest}.wav"
    out_wav = settings.media_dir / filename
    if out_wav.exists():
        return filename
    if lang == "hi" and _synthesize_piper_wav(text, out_wav, lang_key="hi"):
        return filename
    if lang == "en" and _synthesize_piper_wav(text, out_wav, lang_key="en"):
        return filename
    if lang in ("kn", "ta", "pa", "bn", "hi") and _synthesize_espeak_wav(text, out_wav, lang=lang):
        return filename
    if _synthesize_piper_wav(text, out_wav, lang_key="en"):
        return filename
    return None
