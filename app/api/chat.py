"""
Chat API endpoint.

POST /api/chat
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.core.logging import get_logger, set_request_id
from app.models.chat import ChatRequest, ChatResponse

logger = get_logger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse, summary="Ask a question")
async def chat(body: ChatRequest, request: Request) -> ChatResponse:
    """
    Ask a natural-language question grounded in indexed documents.

    - Retrieves semantically similar chunks from ChromaDB.
    - Builds a prompt with citation IDs [S1]..[SN].
    - Generates an answer via the local LLM.
    - Validates and returns citations.

    Set `debug=true` to include retrieval details in the response.
    """
    rid = set_request_id()
    pipeline = request.app.state.rag_pipeline
    settings = request.app.state.settings

    if not body.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    # Trim conversation history to configured limit
    max_hist = settings.max_history_messages
    history = body.history[-max_hist:] if body.history else []

    try:
        response = pipeline.run(
            question=body.question,
            history=history if history else None,
            document_ids=body.document_ids,
            include_debug=body.debug,
        )
    except RuntimeError as exc:
        # Ollama unavailable, timeout, etc.
        logger.error("RAG pipeline error: %s", exc, extra={"request_id": rid})
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        logger.error("Unexpected error in chat: %s", exc, extra={"request_id": rid})
        raise HTTPException(status_code=500, detail=f"Internal error: {exc}")

    return response
