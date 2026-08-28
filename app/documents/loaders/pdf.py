"""
PDF document loader using PyMuPDF (fitz).

Features:
- Per-page text extraction with page numbers
- Title extraction from document metadata
- Detection of image-only (non-text) PDFs
- Removal of obvious repeated headers/footers (simple heuristic)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from app.core.logging import get_logger
from app.documents.loaders.base import DocumentLoader, LoadedDocument, PageContent

logger = get_logger(__name__)

# Threshold: if more than this fraction of pages have no text → image-based PDF
_IMAGE_PDF_THRESHOLD = 0.6
# Min chars per page before considering it "empty"
_MIN_PAGE_CHARS = 10


def _clean_text(text: str) -> str:
    """Light normalisation: collapse excessive whitespace, keep structure."""
    # Normalise windows line-endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse runs of 3+ blank lines into 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class PDFLoader(DocumentLoader):
    """Load PDF files using PyMuPDF."""

    @property
    def supported_extensions(self) -> set[str]:
        return {".pdf"}

    def load(self, file_path: Path, document_id: str) -> LoadedDocument:
        """
        Parse a PDF file page by page.

        Returns a LoadedDocument with one PageContent entry per PDF page.
        Raises ValueError for image-based or completely empty PDFs.
        """
        try:
            import fitz  # PyMuPDF
        except ImportError as exc:
            raise ImportError(
                "PyMuPDF is required for PDF loading: pip install pymupdf"
            ) from exc

        if not file_path.exists():
            raise FileNotFoundError(f"PDF not found: {file_path}")

        doc = fitz.open(str(file_path))
        doc_name = file_path.name

        # Extract title from PDF metadata
        meta = doc.metadata or {}
        title: Optional[str] = meta.get("title") or None

        pages: list[PageContent] = []
        empty_page_count = 0

        # Collect raw page texts first (needed for header/footer detection)
        raw_texts: list[str] = []
        for page in doc:
            raw_texts.append(page.get_text("text"))

        # Simple header/footer detection: lines that appear verbatim on
        # >= 40 % of pages are likely repeated decorations.
        header_footer_candidates: set[str] = set()
        if len(raw_texts) >= 3:
            from collections import Counter

            line_counts: Counter[str] = Counter()
            for text in raw_texts:
                first_lines = [ln.strip() for ln in text.split("\n")[:3] if ln.strip()]
                last_lines = [ln.strip() for ln in text.split("\n")[-3:] if ln.strip()]
                for ln in first_lines + last_lines:
                    if len(ln) > 3:  # ignore very short strings
                        line_counts[ln] += 1

            threshold = max(2, len(raw_texts) * 0.4)
            header_footer_candidates = {
                ln for ln, cnt in line_counts.items() if cnt >= threshold
            }

        for page_num, (page, raw_text) in enumerate(
            zip(doc.pages(), raw_texts), start=1
        ):
            # Remove header/footer candidates from text
            lines = raw_text.split("\n")
            filtered = [
                ln for ln in lines if ln.strip() not in header_footer_candidates
            ]
            text = _clean_text("\n".join(filtered))

            if len(text) < _MIN_PAGE_CHARS:
                empty_page_count += 1
                logger.debug(
                    "PDF page %d in '%s' appears empty.", page_num, doc_name
                )
                # Keep empty pages in list with empty text (preserves page numbering)
                pages.append(
                    PageContent(
                        text="",
                        page_number=page_num,
                        section=None,
                        metadata={"page_number": page_num},
                    )
                )
                continue

            pages.append(
                PageContent(
                    text=text,
                    page_number=page_num,
                    section=None,
                    metadata={"page_number": page_num},
                )
            )

        doc.close()

        total_pages = len(pages)
        if total_pages == 0:
            raise ValueError(f"PDF '{doc_name}' contains no pages.")

        # Detect image-based PDF
        empty_ratio = empty_page_count / total_pages if total_pages else 1.0
        if empty_ratio >= _IMAGE_PDF_THRESHOLD:
            raise ValueError(
                "This document appears to be image-based or contains no extractable "
                "text. OCR is not enabled in this version."
            )

        # Count non-empty pages with content
        non_empty = [p for p in pages if p.text.strip()]
        if not non_empty:
            raise ValueError(
                "This document appears to be image-based or contains no extractable "
                "text. OCR is not enabled in this version."
            )

        logger.info(
            "Loaded PDF '%s': %d pages, %d non-empty",
            doc_name,
            total_pages,
            len(non_empty),
        )

        return LoadedDocument(
            document_id=document_id,
            document_name=doc_name,
            file_path=str(file_path),
            pages=pages,
            page_count=total_pages,
            title=title or doc_name,
            metadata={"source": "pdf", "pdf_metadata": meta},
        )
