"""
Document management API endpoints.

GET    /api/documents
POST   /api/documents/upload
POST   /api/documents/index
DELETE /api/documents/{document_id}
GET    /api/documents/{document_id}
GET    /api/documents/{document_id}/preview

POST   /api/documents/{document_id}/summarize
POST   /api/documents/{document_id}/extract
"""

from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from app.core.logging import get_logger
from app.core.security import SecurityError
from app.models.chat import (
    ExtractRequest,
    ExtractResponse,
    SummarizeRequest,
    SummarizeResponse,
)
from app.models.documents import (
    DocumentListResponse,
    DocumentRecord,
    DocumentUploadResponse,
    IndexRequest,
    IndexStatusResponse,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/api/documents", tags=["documents"])


# ── List documents ────────────────────────────────────────────────────────────

@router.get("", response_model=DocumentListResponse, summary="List all documents")
async def list_documents(request: Request) -> DocumentListResponse:
    """Return all registered documents and their status."""
    svc = request.app.state.document_service
    docs = svc.list_documents()
    return DocumentListResponse(documents=docs, total=len(docs))


# ── Upload ────────────────────────────────────────────────────────────────────

@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    summary="Upload a document",
    status_code=201,
)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
) -> DocumentUploadResponse:
    """
    Upload a document file.

    Supported formats: .pdf, .txt, .md, .docx

    The file is saved but NOT indexed yet.
    Call /index to start the indexing pipeline.
    """
    svc = request.app.state.document_service
    settings = request.app.state.settings

    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")

    content = await file.read()

    try:
        record = svc.upload_document(filename=file.filename, content=content)
    except SecurityError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ValueError as exc:
        # Includes duplicate document error
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        logger.error("Upload failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}")

    return DocumentUploadResponse(
        document_id=record.document_id,
        document_name=record.document_name,
        file_size_bytes=record.file_size_bytes,
        status=record.status,
        message="File uploaded successfully. Use /api/documents/index to index it.",
    )


# ── Index ─────────────────────────────────────────────────────────────────────

@router.post(
    "/index",
    response_model=list[IndexStatusResponse],
    summary="Index one or all documents",
)
async def index_documents(
    request: Request,
    body: Optional[IndexRequest] = None,
) -> list[IndexStatusResponse]:
    """
    Start the indexing pipeline for one or all documents.

    - If `document_ids` is provided, index only those documents.
    - If omitted, index all UPLOADED/FAILED documents.

    Indexing is synchronous in the current version.
    Status updates are visible via GET /api/documents.
    """
    svc = request.app.state.document_service

    if body and body.document_ids:
        results = []
        for doc_id in body.document_ids:
            try:
                record = svc.index_document(doc_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception as exc:
                record = svc.get_document(doc_id)
            results.append(record)
    else:
        results = svc.index_all_pending()

    return [
        IndexStatusResponse(
            document_id=r.document_id,
            document_name=r.document_name,
            status=r.status,
            chunk_count=r.chunk_count,
            error_message=r.error_message,
        )
        for r in results
    ]


# ── Get document ──────────────────────────────────────────────────────────────

@router.get(
    "/{document_id}",
    response_model=DocumentRecord,
    summary="Get document details",
)
async def get_document(document_id: str, request: Request) -> DocumentRecord:
    """Return full details for a single document."""
    svc = request.app.state.document_service
    record = svc.get_document(document_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Document not found: {document_id}")
    return record


# ── Preview ───────────────────────────────────────────────────────────────────

@router.get(
    "/{document_id}/preview",
    summary="Preview document text",
)
async def preview_document(
    document_id: str,
    request: Request,
    max_chars: int = 2000,
) -> dict:
    """Return the first N characters of extracted text for a document."""
    svc = request.app.state.document_service
    try:
        preview = svc.get_document_preview(document_id, max_chars=max_chars)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Preview failed: {exc}")

    record = svc.get_document(document_id)
    return {
        "document_id": document_id,
        "document_name": record.document_name if record else "",
        "preview": preview,
        "max_chars": max_chars,
    }


# ── Delete ────────────────────────────────────────────────────────────────────

@router.delete(
    "/{document_id}",
    summary="Delete a document",
    status_code=200,
)
async def delete_document(document_id: str, request: Request) -> dict:
    """Remove a document from disk, ChromaDB, and the registry."""
    svc = request.app.state.document_service
    deleted = svc.delete_document(document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Document not found: {document_id}")
    return {"message": f"Document {document_id} deleted successfully."}


# ── Summarize ─────────────────────────────────────────────────────────────────

@router.post(
    "/{document_id}/summarize",
    response_model=SummarizeResponse,
    summary="Summarize a document",
)
async def summarize_document(
    document_id: str,
    request: Request,
    body: Optional[SummarizeRequest] = None,
) -> SummarizeResponse:
    """
    Generate a hierarchical map-reduce summary of the document.

    For long documents, chunk summaries are combined into a final summary.
    """
    workflow = request.app.state.summarize_workflow
    summarize_request = body or SummarizeRequest(document_id=document_id)
    summarize_request = SummarizeRequest(
        document_id=document_id,
        max_length=summarize_request.max_length,
    )

    try:
        return workflow.run(summarize_request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        logger.error("Summarization failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Summarization failed: {exc}")


# ── Extract ───────────────────────────────────────────────────────────────────

@router.post(
    "/{document_id}/extract",
    response_model=ExtractResponse,
    summary="Extract structured information from a document",
)
async def extract_from_document(
    document_id: str,
    request: Request,
    body: Optional[ExtractRequest] = None,
) -> ExtractResponse:
    """
    Extract structured JSON information from a document.

    Provide a natural-language extraction prompt describing what to extract.
    """
    workflow = request.app.state.extract_workflow
    extract_request = body or ExtractRequest(document_id=document_id)
    extract_request = ExtractRequest(
        document_id=document_id,
        extraction_prompt=extract_request.extraction_prompt,
    )

    try:
        return workflow.run(extract_request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        logger.error("Extraction failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Extraction failed: {exc}")
