"""
Pydantic models for document-related API requests and responses.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class DocumentStatus(str, Enum):
    """Lifecycle state of a document in the system."""

    UPLOADED = "uploaded"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"


class DocumentRecord(BaseModel):
    """Persisted record of an ingested document."""

    document_id: str = Field(..., description="UUID of the document")
    document_name: str = Field(..., description="Original filename")
    file_path: str = Field(..., description="Absolute path on disk")
    file_size_bytes: int = Field(..., ge=0)
    file_hash: str = Field(..., description="SHA-256 hex digest for deduplication")
    extension: str = Field(..., description="Lower-case file extension, e.g. '.pdf'")
    status: DocumentStatus = Field(default=DocumentStatus.UPLOADED)
    chunk_count: int = Field(default=0, ge=0)
    page_count: Optional[int] = Field(default=None)
    error_message: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    indexed_at: Optional[datetime] = Field(default=None)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentUploadResponse(BaseModel):
    """Returned after a successful file upload (before indexing)."""

    document_id: str
    document_name: str
    file_size_bytes: int
    status: DocumentStatus
    message: str


class IndexRequest(BaseModel):
    """Request to index one or all documents."""

    document_ids: Optional[list[str]] = Field(
        default=None,
        description="List of document IDs to index; omit to index all pending.",
    )


class IndexStatusResponse(BaseModel):
    """Current indexing status for one document."""

    document_id: str
    document_name: str
    status: DocumentStatus
    chunk_count: int
    error_message: Optional[str] = None


class DocumentListResponse(BaseModel):
    """List of all documents in the registry."""

    documents: list[DocumentRecord]
    total: int


class DocumentChunkMetadata(BaseModel):
    """Metadata stored alongside each vector in ChromaDB."""

    document_id: str
    document_name: str
    file_path: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    chunk_index: int
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    text_length: int = 0
