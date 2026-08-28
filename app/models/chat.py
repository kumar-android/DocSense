"""
Pydantic models for chat requests and responses.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class QueryType(str, Enum):
    """Routing classification for incoming user queries."""

    QA = "qa"
    SUMMARY = "summary"
    EXTRACTION = "extraction"
    COMPARISON = "comparison"
    GENERAL = "general"


class ChatMessage(BaseModel):
    """A single turn in the conversation history."""

    role: str = Field(..., description="'user' or 'assistant'")
    content: str = Field(..., description="Message text")


class ChatRequest(BaseModel):
    """Incoming chat request from the frontend."""

    question: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = Field(
        default=None,
        description="Session identifier for conversation context",
    )
    history: list[ChatMessage] = Field(
        default_factory=list,
        description="Previous conversation turns",
    )
    document_ids: Optional[list[str]] = Field(
        default=None,
        description="Restrict retrieval to specific documents",
    )
    debug: bool = Field(
        default=False,
        description="Return retrieval debug information",
    )


class CitationRecord(BaseModel):
    """A single validated citation returned with an answer."""

    id: str = Field(..., description="Citation key, e.g. 'S1'")
    document_id: str
    document_name: str
    page: Optional[int] = None
    section: Optional[str] = None
    score: float = Field(..., description="Cosine similarity score (0-1)")
    text_preview: str = Field(
        ..., description="First ~300 chars of the retrieved chunk"
    )
    full_text: str = Field(..., description="Complete chunk text for source preview")


class RetrievalDebugInfo(BaseModel):
    """Debug information about the retrieval step (dev mode only)."""

    query: str
    chunks: list[dict] = Field(default_factory=list)


class ChatResponse(BaseModel):
    """Full response sent back to the frontend after a chat request."""

    answer: str
    citations: list[CitationRecord] = Field(default_factory=list)
    query_type: QueryType = QueryType.QA
    metadata: dict = Field(default_factory=dict)
    debug: Optional[RetrievalDebugInfo] = None


class SummarizeRequest(BaseModel):
    """Request to summarize a document."""

    document_id: str
    max_length: int = Field(
        default=500,
        ge=100,
        le=2000,
        description="Approximate target word count for the summary",
    )


class SummarizeResponse(BaseModel):
    """Hierarchical map-reduce document summary."""

    document_id: str
    document_name: str
    summary: str
    chunk_count: int
    metadata: dict = Field(default_factory=dict)


class ExtractRequest(BaseModel):
    """Request to extract structured information from a document."""

    document_id: str
    extraction_prompt: str = Field(
        default="Extract the main technologies, tools, and key concepts mentioned.",
        description="Natural-language description of what to extract",
    )


class ExtractResponse(BaseModel):
    """Structured extraction result."""

    document_id: str
    document_name: str
    extracted: dict = Field(
        ..., description="Free-form structured data returned by the LLM"
    )
    raw_response: str = Field(..., description="Raw LLM output before parsing")
    metadata: dict = Field(default_factory=dict)


class CompareRequest(BaseModel):
    """Request to compare two documents."""

    document_id_a: str
    document_id_b: str
    aspect: str = Field(
        default="overall concepts and key differences",
        description="What aspect to compare",
    )


class CompareResponse(BaseModel):
    """Side-by-side document comparison result."""

    document_id_a: str
    document_name_a: str
    document_id_b: str
    document_name_b: str
    comparison: str
    citations: list[CitationRecord] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)
