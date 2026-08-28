"""
Health check endpoints.

GET /api/health     — Application + dependency health
GET /api/llm/health — Detailed LLM and embedding model checks
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.core.logging import get_logger
from app.models.responses import HealthStatus

logger = get_logger(__name__)

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthStatus, summary="System health check")
async def health_check(request: Request) -> HealthStatus:
    """
    Check that the application and all its dependencies are operational.

    Returns component-level status for:
    - ChromaDB vector store
    - Ollama LLM availability
    - Ollama embedding model availability
    """
    llm = request.app.state.llm
    embed = request.app.state.embedding_provider
    vs = request.app.state.vector_store
    settings = request.app.state.settings

    components: dict = {}

    # ChromaDB
    try:
        chunk_count = vs.total_chunk_count()
        components["chromadb"] = {
            "status": "ok",
            "total_chunks": chunk_count,
            "path": settings.chroma_path,
        }
    except Exception as exc:
        components["chromadb"] = {"status": "error", "error": str(exc)}

    # LLM
    try:
        llm_ok = llm.is_available()
        components["llm"] = {
            "status": "ok" if llm_ok else "unavailable",
            "model": settings.llm_model,
            "base_url": settings.ollama_base_url,
        }
        if not llm_ok:
            components["llm"]["hint"] = (
                f"Run: ollama pull {settings.llm_model}"
            )
    except Exception as exc:
        components["llm"] = {"status": "error", "error": str(exc)}

    # Embedding
    try:
        embed_ok = embed.is_available()
        components["embedding"] = {
            "status": "ok" if embed_ok else "unavailable",
            "model": settings.embedding_model,
        }
        if not embed_ok:
            components["embedding"]["hint"] = (
                f"Run: ollama pull {settings.embedding_model}"
            )
    except Exception as exc:
        components["embedding"] = {"status": "error", "error": str(exc)}

    # Overall status
    all_ok = all(c.get("status") == "ok" for c in components.values())
    any_error = any(c.get("status") == "error" for c in components.values())
    overall = "ok" if all_ok else ("error" if any_error else "degraded")

    return HealthStatus(
        status=overall,
        app_name=settings.app_name,
        components=components,
    )


@router.get("/llm/health", summary="Detailed LLM health check")
async def llm_health(request: Request) -> dict:
    """Return available models from Ollama and verify configured models."""
    llm = request.app.state.llm
    embed = request.app.state.embedding_provider
    settings = request.app.state.settings

    available_models = llm.list_models()

    def _check_model(model_name: str) -> dict:
        base = model_name.split(":")[0]
        found = any(
            m == model_name or m.startswith(base) for m in available_models
        )
        return {
            "configured": model_name,
            "available": found,
            "hint": (
                None
                if found
                else f"Run: ollama pull {model_name}"
            ),
        }

    return {
        "ollama_base_url": settings.ollama_base_url,
        "ollama_reachable": len(available_models) > 0 or llm.is_available(),
        "available_models": available_models,
        "llm": _check_model(settings.llm_model),
        "embedding": _check_model(settings.embedding_model),
    }
