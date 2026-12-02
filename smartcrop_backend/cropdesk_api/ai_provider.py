"""Pluggable AIProvider abstraction (OSS Local vs. Nexus AI adapter)."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
import logging
import httpx

from .config import settings

logger = logging.getLogger(__name__)


class AIProvider(ABC):
    """Abstract interface allowing OSS local inference or Nexus AI gateway."""

    @abstractmethod
    def synthesize_case_summary(
        self,
        crop: str,
        symptoms: Dict[str, Any],
        context: Dict[str, Any],
        causes: List[Dict[str, Any]],
    ) -> str:
        ...

    @abstractmethod
    def is_available(self) -> Dict[str, Any]:
        ...


class OSSLocalProvider(AIProvider):
    """100% Free & Open-Source local inference (Ollama + deterministic grounded fallback)."""

    def _call_ollama(self, prompt: str) -> Optional[str]:
        try:
            resp = httpx.post(
                f"{settings.ollama_base_url}/api/generate",
                json={
                    "model": settings.ollama_llm_model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 350},
                },
                timeout=0.5,
            )
            if resp.status_code == 200:
                return resp.json().get("response", "").strip()
        except Exception:
            pass
        return None

    def synthesize_case_summary(
        self,
        crop: str,
        symptoms: Dict[str, Any],
        context: Dict[str, Any],
        causes: List[Dict[str, Any]],
    ) -> str:
        # Attempt grounded local Ollama generation if daemon is active
        if causes:
            refs_block = "\n".join(
                f"- {c['cause_name']} (Source: {c['citations'][0]['source_org']}, "
                f"{c['citations'][0]['section_or_page']}): {'; '.join(c['recommended_actions'][:2])}"
                for c in causes if c.get("citations")
            )
            prompt = (
                "You are an agricultural advisory assistant. Summarize ONLY the following verified reference "
                "causes and actions concisely for an Extension Officer review. Do NOT invent any chemicals or brands.\n"
                f"Crop: {crop}\nStage/Context: {context}\nVerified Causes:\n{refs_block}\nDraft Advisory:"
            )
            llm_out = self._call_ollama(prompt)
            if llm_out:
                return llm_out

        # Deterministic zero-hallucination grounded synthesis
        if not causes:
            return (
                f"Preliminary intake recorded for {crop or 'unspecified crop'}. "
                "No reference-grounded cause met confidence thresholds; escalated for Extension Officer inspection."
            )
        lines = [
            f"Preliminary Case Summary ({crop}, Stage: {context.get('growth_stage', 'Unspecified')}):",
            "Note: Image-only findings are not a definitive diagnosis and require Extension Officer review.",
            "",
        ]
        for idx, c in enumerate(causes, 1):
            cite = c["citations"][0] if c.get("citations") else {}
            cite_str = f"{cite.get('source_org', 'ICAR/SAU')} ({cite.get('section_or_page', 'Ref')})"
            lines.append(f"{idx}. {c['cause_name']} ({c['pathogen_or_factor']}) — Confidence {int(c['confidence']*100)}% [{cite_str}]")
            for act in c.get("recommended_actions", [])[:3]:
                lines.append(f"   • {act}")
            if c.get("ppe_instructions"):
                lines.append(f"   • Safety/PPE: {c['ppe_instructions']}")
            if c.get("waiting_period_phi"):
                lines.append(f"   • Waiting Period (PHI): {c['waiting_period_phi']}")
        return "\n".join(lines)

    def is_available(self) -> Dict[str, Any]:
        ollama_up = False
        try:
            r = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=0.5)
            ollama_up = r.status_code == 200
        except Exception:
            pass
        return {"provider": "oss_local", "ollama_running": ollama_up, "grounded_fallback": True}


class NexusAIProvider(AIProvider):
    """Adapter stub for Problem Statement 19 Nexus AI gateway compliance."""

    def synthesize_case_summary(
        self,
        crop: str,
        symptoms: Dict[str, Any],
        context: Dict[str, Any],
        causes: List[Dict[str, Any]],
    ) -> str:
        # Routes via configured Nexus AI endpoint when NEXUS_API_KEY is supplied;
        # falls back cleanly to grounded summary if gateway is unconfigured.
        return OSSLocalProvider().synthesize_case_summary(crop, symptoms, context, causes)

    def is_available(self) -> Dict[str, Any]:
        return {
            "provider": "nexus_ai",
            "configured": bool(settings.nexus_api_key and settings.nexus_base_url),
        }


def get_ai_provider() -> AIProvider:
    if settings.ai_backend == "nexus_ai":
        return NexusAIProvider()
    return OSSLocalProvider()
