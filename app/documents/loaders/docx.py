"""
DOCX document loader using python-docx.

Extracts text paragraph by paragraph, grouping by heading sections.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from app.core.logging import get_logger
from app.documents.loaders.base import DocumentLoader, LoadedDocument, PageContent

logger = get_logger(__name__)


def _is_heading(paragraph) -> bool:  # type: ignore[return]
    """Return True if the paragraph uses a Heading style."""
    style_name: str = paragraph.style.name if paragraph.style else ""
    return style_name.lower().startswith("heading")


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class DOCXLoader(DocumentLoader):
    """Load Microsoft Word (.docx) files using python-docx."""

    @property
    def supported_extensions(self) -> set[str]:
        return {".docx"}

    def load(self, file_path: Path, document_id: str) -> LoadedDocument:
        """
        Parse a DOCX file and group paragraphs into logical sections.

        Each heading starts a new section.  The document is returned as a
        list of PageContent objects (one per section).
        """
        try:
            from docx import Document
        except ImportError as exc:
            raise ImportError(
                "python-docx is required: pip install python-docx"
            ) from exc

        if not file_path.exists():
            raise FileNotFoundError(f"DOCX not found: {file_path}")

        doc_name = file_path.name

        try:
            docx = Document(str(file_path))
        except Exception as exc:
            raise ValueError(f"Could not open DOCX '{doc_name}': {exc}") from exc

        pages: list[PageContent] = []
        current_section: Optional[str] = None
        current_lines: list[str] = []
        section_index = 1

        def _flush_section() -> None:
            nonlocal section_index
            if current_lines:
                text = _clean_text("\n".join(current_lines))
                if text:
                    pages.append(
                        PageContent(
                            text=text,
                            page_number=None,
                            section=current_section,
                            metadata={"section_index": section_index},
                        )
                    )
                    section_index += 1

        for para in docx.paragraphs:
            para_text = para.text.strip()
            if not para_text:
                continue

            if _is_heading(para):
                _flush_section()
                current_section = para_text
                current_lines = []
            else:
                current_lines.append(para_text)

        # Flush the last section
        _flush_section()

        # Also process tables
        for table in docx.tables:
            table_lines: list[str] = []
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    table_lines.append(row_text)
            if table_lines:
                pages.append(
                    PageContent(
                        text=_clean_text("\n".join(table_lines)),
                        page_number=None,
                        section="[Table]",
                        metadata={"type": "table"},
                    )
                )

        if not pages:
            raise ValueError(f"DOCX '{doc_name}' contains no extractable text.")

        logger.info("Loaded DOCX '%s': %d sections", doc_name, len(pages))

        return LoadedDocument(
            document_id=document_id,
            document_name=doc_name,
            file_path=str(file_path),
            pages=pages,
            page_count=None,
            title=doc_name,
            metadata={"source": "docx"},
        )
