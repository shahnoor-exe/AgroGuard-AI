"""Hugging Face Gradio Space entrypoint hosting the full CropDesk FastAPI backend."""

import os

# Ensure writable temp storage, disable Gradio Node SSR (avoids port 7860 bind collision),
# and disable static `/` SPA catch-all so Gradio serves `/` cleanly
os.environ["GRADIO_SSR_MODE"] = "false"
os.environ.setdefault("CROPDESK_DATA_DIR", "/tmp/cropdesk_data")
os.environ.setdefault("CROPDESK_SERVE_STATIC", "0")
os.environ.setdefault("WHISPER_MODEL_SIZE", "tiny")
os.environ.setdefault("FASTEMBED_CACHE_PATH", "/tmp/hf_cache")
os.environ.setdefault("HF_HOME", "/tmp/hf_cache")

# ZeroGPU Spaces require importing `spaces` before ML libraries & decorating a Gradio handler
try:
    import spaces  # type: ignore

    _GPU = spaces.GPU
except Exception:
    def _GPU(fn=None, **kwargs):
        return fn if fn is not None else (lambda f: f)

import gradio as gr
import uvicorn

from cropdesk_api.main import app as cropdesk_fastapi
from cropdesk_api.rag_service import rag_service


def _status_summary() -> str:
    return (
        "CropDesk FastAPI Backend is online.\n"
        f"- Loaded ICAR/SAU References: {len(rag_service.docs)} docs across 7 crops\n"
        "- Health endpoint: /health\n"
        "- Swagger API docs: /docs\n"
        "- References endpoint: /api/v1/references?lang=hi"
    )


@_GPU
def _search_refs(query: str, crop: str, lang: str) -> str:
    crop_arg = None if crop == "All" else crop
    hits = rag_service.search(query=query or "leaf spots", crop=crop_arg, top_k=3, lang=lang)
    if not hits:
        return "No matching ICAR/SAU references found."
    lines = []
    for h in hits:
        d = h["doc"]
        lines.append(
            f"[{d['doc_id']}] {d['crop']} — {d['disease_or_issue']}\n"
            f"Source: {d['source_org']} ({d['section_or_page']})\n"
            f"Quote: {d['verbatim_quote']}\n"
            f"PPE: {d['ppe_instructions']}\n"
            f"PHI: {d['waiting_period_phi']}"
        )
    return "\n\n---\n\n".join(lines)


with gr.Blocks(title="CropDesk Backend API") as demo:
    gr.Markdown(
        "# 🌾 CropDesk — AI-Powered Crop Advisory Backend\n"
        "This Hugging Face Gradio Space powers the **CropDesk FastAPI** backend (`/health`, `/docs`, `/api/v1/*`) "
        "for the Vercel web frontend."
    )
    status_box = gr.Textbox(label="Backend Status", value=_status_summary, interactive=False, lines=6)
    with gr.Row():
        q_in = gr.Textbox(label="Test ICAR/SAU Query", value="yellow brown spots tomato heavy rain")
        crop_in = gr.Dropdown(["All", "Tomato", "Potato", "Rice", "Wheat", "Maize", "Chilli", "Grape"], value="All", label="Crop")
        lang_in = gr.Dropdown(["en", "hi", "kn", "ta", "pa", "bn"], value="hi", label="Language")
    btn = gr.Button("Test Grounded RAG Retrieval")
    out_box = gr.Textbox(label="Grounded References Output", lines=12)
    btn.click(_search_refs, inputs=[q_in, crop_in, lang_in], outputs=out_box)


# Mount Gradio UI at `/`; ssr_mode=False prevents Gradio Node proxy from binding port 7860
app = gr.mount_gradio_app(cropdesk_fastapi, demo, path="/", ssr_mode=False)

if __name__ == "__main__":
    port = int(os.getenv("PORT", os.getenv("GRADIO_SERVER_PORT", "7860")))
    uvicorn.run(app, host="0.0.0.0", port=port, reload=False)
