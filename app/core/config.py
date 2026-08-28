"""
Application configuration loaded from environment variables / .env file.
All runtime settings are centralized here.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings loaded from .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    app_name: str = Field(default="DocSense", description="Application display name")
    debug_mode: bool = Field(default=False, description="Enable debug features")
    log_level: str = Field(default="INFO", description="Python logging level")
    host: str = Field(default="0.0.0.0", description="Uvicorn host")
    port: int = Field(default=8000, description="Uvicorn port")

    # ── Ollama ────────────────────────────────────────────────────────────────
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL for local Ollama instance",
    )
    llm_model: str = Field(
        default="qwen2.5-coder:7b",
        description="Ollama model tag used for generation",
    )
    embedding_model: str = Field(
        default="nomic-embed-text",
        description="Ollama model tag used for embeddings",
    )
    ollama_timeout: int = Field(
        default=120,
        description="HTTP timeout in seconds for Ollama calls",
    )

    # ── Vector store ─────────────────────────────────────────────────────────
    chroma_path: str = Field(
        default="./data/chroma",
        description="Filesystem path for ChromaDB persistence",
    )
    chroma_collection: str = Field(
        default="docsense",
        description="ChromaDB collection name",
    )

    # ── Retrieval ─────────────────────────────────────────────────────────────
    top_k: int = Field(default=5, ge=1, le=20, description="Top-K chunks to retrieve")

    # ── Chunking ──────────────────────────────────────────────────────────────
    chunk_size: int = Field(
        default=900,
        ge=100,
        le=4000,
        description="Target chunk size in characters",
    )
    chunk_overlap: int = Field(
        default=150,
        ge=0,
        le=500,
        description="Overlap between consecutive chunks in characters",
    )

    # ── Upload ────────────────────────────────────────────────────────────────
    max_upload_mb: int = Field(
        default=25,
        ge=1,
        le=500,
        description="Maximum allowed upload size in megabytes",
    )
    allowed_extensions: set[str] = Field(
        default={".pdf", ".txt", ".md", ".docx"},
        description="Accepted file extensions",
    )
    documents_dir: str = Field(
        default="./data/documents",
        description="Directory where uploaded documents are stored",
    )

    # ── Conversation memory ───────────────────────────────────────────────────
    max_history_messages: int = Field(
        default=10,
        ge=0,
        le=50,
        description="Maximum chat history messages per session",
    )

    # ── Generation ────────────────────────────────────────────────────────────
    llm_temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="LLM temperature (lower = more deterministic)",
    )
    max_context_chunks: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Max chunks injected into RAG context",
    )

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in allowed:
            raise ValueError(f"log_level must be one of {allowed}")
        return upper

    @property
    def documents_path(self) -> Path:
        return Path(self.documents_dir).resolve()

    @property
    def chroma_path_resolved(self) -> Path:
        return Path(self.chroma_path).resolve()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings singleton."""
    return Settings()
