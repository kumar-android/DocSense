"""
Document comparison API endpoint.

POST /api/compare
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.core.logging import get_logger
from app.models.chat import CompareRequest, CompareResponse

logger = get_logger(__name__)

router = APIRouter(prefix="/api", tags=["compare"])


@router.post(
    "/compare",
    response_model=CompareResponse,
    summary="Compare two documents",
)
async def compare_documents(
    body: CompareRequest,
    request: Request,
) -> CompareResponse:
    """
    Compare two indexed documents on a given aspect.

    Retrieves relevant content from each document independently,
    then generates a structured comparison with citations from both.
    """
    if body.document_id_a == body.document_id_b:
        raise HTTPException(
            status_code=400,
            detail="Cannot compare a document with itself. Select two different documents.",
        )

    workflow = request.app.state.compare_workflow
    try:
        return workflow.run(body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        logger.error("Comparison failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Comparison failed: {exc}")
