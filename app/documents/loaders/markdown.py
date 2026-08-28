"""
Markdown document loader.

Splits on ATX headings (## lines) to preserve logical structure.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from app.core.logging import get_logger
from app.documents.loaders.base import DocumentLoader, LoadedDocument, PageContent

logger = get_logger(__name__)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def _strip_markdown_metadata(text: str) -> tuple[str, dict]:
    """Strip YAML front-matter if present; return (cleaned text, metadata)."""
    meta: dict = {}
    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            front = text[3:end].strip()
            for line in front.splitlines():
                if ":" in line:
                    k, _, v = line.partition(":")
                    meta[k.strip()] = v.strip()
            text = text[end + 3 :].strip()
    return text, meta


class MarkdownLoader(DocumentLoader):
    """Load Markdown files, splitting on headings into sections."""

    @property
    def supported_extensions(self) -> set[str]:
        return {".md", ".markdown"}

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
            raise ValueError(f"Markdown file '{doc_name}' is empty.")

        raw, front_meta = _strip_markdown_metadata(raw)

        # Extract title from front-matter or first H1
        title: Optional[str] = front_meta.get("title")

        pages: list[PageContent] = []
        section_index = 0

        # Split on headings
        parts = _HEADING_RE.split(raw)
        # parts: [pre_text, hashes1, heading1, body1, hashes2, heading2, body2, ...]
        # Index 0 is text before the first heading
        if parts[0].strip():
            pages.append(
                PageContent(
                    text=parts[0].strip(),
                    section="Introduction",
                    page_number=None,
                    metadata={"section_index": section_index},
                )
            )
            section_index += 1
            if not title:
                title = doc_name

        i = 1
        while i < len(parts) - 1:
            hashes = parts[i]          # "##"
            heading = parts[i + 1]     # heading text
            body = parts[i + 2] if i + 2 < len(parts) else ""

            if not title and len(hashes) == 1:
                title = heading

            text = f"{heading}\n\n{body}".strip()
            if text:
                pages.append(
                    PageContent(
                        text=text,
                        section=heading,
                        page_number=None,
                        metadata={"section_index": section_index, "level": len(hashes)},
                    )
                )
                section_index += 1
            i += 3

        if not pages:
            # Fallback: treat whole file as one section
            if raw.strip():
                pages.append(
                    PageContent(
                        text=raw.strip(),
                        section=None,
                        page_number=None,
                        metadata={"section_index": 0},
                    )
                )
            else:
                raise ValueError(f"Markdown file '{doc_name}' contains no extractable text.")

        logger.info("Loaded Markdown '%s': %d sections", doc_name, len(pages))

        return LoadedDocument(
            document_id=document_id,
            document_name=doc_name,
            file_path=str(file_path),
            pages=pages,
            page_count=None,
            title=title or doc_name,
            metadata={"source": "markdown", **front_meta},
        )
