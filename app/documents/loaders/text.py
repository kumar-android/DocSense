"""
Plain-text document loader.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.core.logging import get_logger
from app.documents.loaders.base import DocumentLoader, LoadedDocument, PageContent

logger = get_logger(__name__)

_PARA_SPLIT = re.compile(r"\n{2,}")


class TextLoader(DocumentLoader):
    """Load plain .txt files, splitting on blank lines into sections."""

    @property
    def supported_extensions(self) -> set[str]:
        return {".txt"}

    def load(self, file_path: Path, document_id: str) -> LoadedDocument:
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        doc_name = file_path.name

        try:
            raw = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            raise ValueError(f"Could not read '{doc_name}': {exc}") from exc

        raw = raw.replace("\r\n", "\n").replace("\r", "\n")

        if not raw.strip():
            raise ValueError(f"Text file '{doc_name}' is empty.")

        # Split into paragraphs; keep each paragraph as a PageContent
        paragraphs = [p.strip() for p in _PARA_SPLIT.split(raw) if p.strip()]

        pages = [
            PageContent(
                text=para,
                page_number=None,
                section=None,
                metadata={"paragraph_index": i},
            )
            for i, para in enumerate(paragraphs)
        ]

        if not pages:
            raise ValueError(f"Text file '{doc_name}' contains no extractable text.")

        logger.info("Loaded TXT '%s': %d paragraphs", doc_name, len(pages))

        return LoadedDocument(
            document_id=document_id,
            document_name=doc_name,
            file_path=str(file_path),
            pages=pages,
            page_count=None,
            title=doc_name,
            metadata={"source": "txt"},
        )
