"""
Shared pytest fixtures and mocks.

Unit tests do NOT require a live Ollama instance.
Integration tests DO require Ollama and are marked with @pytest.mark.integration.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest


# ── Markers ───────────────────────────────────────────────────────────────────

def pytest_configure(config):
    config.addinivalue_line(
        "markers", "integration: requires live Ollama instance"
    )


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def tmp_dir() -> Generator[Path, None, None]:
    """Provide a temporary directory that is cleaned up after the test."""
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            yield Path(d)
    except TypeError:
        with tempfile.TemporaryDirectory() as d:
            yield Path(d)


@pytest.fixture
def sample_pdf_path(tmp_dir: Path) -> Path:
    """Create a minimal valid PDF file for testing."""
    # Minimal PDF structure
    pdf_content = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]
   /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>
endobj
4 0 obj
<< /Length 44 >>
stream
BT /F1 12 Tf 100 700 Td (Hello World from DocSense test.) Tj ET
endstream
endobj
5 0 obj
<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>
endobj
xref
0 6
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000266 00000 n
0000000360 00000 n
trailer
<< /Size 6 /Root 1 0 R >>
startxref
441
%%EOF"""
    path = tmp_dir / "test.pdf"
    path.write_bytes(pdf_content)
    return path


@pytest.fixture
def sample_txt_path(tmp_dir: Path) -> Path:
    """Create a sample .txt file."""
    path = tmp_dir / "test.txt"
    path.write_text(
        "This is the first paragraph about FastAPI.\n\n"
        "This is the second paragraph about Pydantic validation.\n\n"
        "This is the third paragraph about Docker containers.",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def sample_md_path(tmp_dir: Path) -> Path:
    """Create a sample Markdown file."""
    path = tmp_dir / "test.md"
    path.write_text(
        "---\ntitle: Test Document\nauthor: DocSense\n---\n\n"
        "# Introduction\n\nThis document introduces FastAPI.\n\n"
        "## Installation\n\nInstall using pip: `pip install fastapi`\n\n"
        "## Features\n\nFastAPI is fast and easy to use.",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def sample_docx_path(tmp_dir: Path) -> Path:
    """Create a sample .docx file using python-docx."""
    try:
        from docx import Document
        doc = Document()
        doc.add_heading("Test Document", level=1)
        doc.add_paragraph("This is a test paragraph about Docker containers.")
        doc.add_heading("Docker Overview", level=2)
        doc.add_paragraph("Docker is a containerization platform.")
        path = tmp_dir / "test.docx"
        doc.save(str(path))
        return path
    except ImportError:
        pytest.skip("python-docx not installed")


@pytest.fixture
def mock_llm():
    """Mock LLM provider that returns deterministic responses."""
    llm = MagicMock()
    llm.model_name = "mock-model"
    llm.is_available.return_value = True
    llm.generate.return_value = (
        "FastAPI is a modern Python web framework for building APIs. "
        "It uses Pydantic for request validation [S1]. "
        "It is built on Starlette [S2]."
    )
    return llm


@pytest.fixture
def mock_embedding_provider():
    """Mock embedding provider returning fixed-dimension zero vectors."""
    embed = MagicMock()
    embed.model_name = "mock-embed"
    embed.is_available.return_value = True
    embed.embedding_dimension = 384

    def _embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 384 for _ in texts]

    def _embed_query(text: str) -> list[float]:
        return [0.1] * 384

    embed.embed.side_effect = _embed
    embed.embed_query.side_effect = _embed_query
    return embed


@pytest.fixture
def mock_vector_store():
    """Mock ChromaDB vector store."""
    vs = MagicMock()
    vs.total_chunk_count.return_value = 10
    vs.document_chunk_count.return_value = 5
    vs.list_indexed_document_ids.return_value = ["doc-123"]
    vs.search.return_value = []
    return vs


@pytest.fixture
def mock_settings(tmp_dir: Path):
    """Create minimal Settings-like object for testing."""
    settings = MagicMock()
    settings.app_name = "DocSense-Test"
    settings.ollama_base_url = "http://localhost:11434"
    settings.llm_model = "test-model"
    settings.embedding_model = "test-embed"
    settings.chroma_path = str(tmp_dir / "chroma")
    settings.chroma_collection = "test"
    settings.documents_path = tmp_dir / "documents"
    settings.documents_path.mkdir()
    settings.max_upload_bytes = 10 * 1024 * 1024  # 10 MB
    settings.allowed_extensions = {".pdf", ".txt", ".md", ".docx"}
    settings.chunk_size = 500
    settings.chunk_overlap = 50
    settings.top_k = 3
    settings.max_context_chunks = 3
    settings.max_history_messages = 5
    settings.log_level = "WARNING"
    settings.debug_mode = False
    return settings
