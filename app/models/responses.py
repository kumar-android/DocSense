"""
Shared API response envelope models.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Standard error envelope returned by all API endpoints on failure."""

    error: str = Field(..., description="Short error code or category")
    message: str = Field(..., description="Human-readable error description")
    detail: Optional[Any] = Field(default=None, description="Additional context")


class HealthStatus(BaseModel):
    """System health check response."""

    status: str  # "ok" | "degraded" | "error"
    app_name: str
    version: str = "1.0.0"
    components: dict[str, Any] = Field(default_factory=dict)


class MetricsSnapshot(BaseModel):
    """Lightweight in-memory metrics for observability."""

    documents_indexed: int = 0
    chunks_indexed: int = 0
    total_requests: int = 0
    citation_validation_failures: int = 0
    indexing_failures: int = 0
    avg_retrieval_latency_ms: float = 0.0
    avg_llm_latency_ms: float = 0.0
