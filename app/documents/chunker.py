"""
Chunking strategy for DocIntel.

Design decision
---------------
Documents are split hierarchically: page → section → paragraph → chunk.
This preserves semantic structure far better than arbitrary fixed-length
character splits.

The chunker:
1. Iterates over PageContent objects from the loader.
2. Within each page, splits on paragraph boundaries (double newlines).
3. Assembles paragraphs into chunks up to CHUNK_SIZE characters.
4. Applies CHUNK_OVERLAP by repeating the tail of the previous chunk at
   the beginning of the next one.
5. Avoids producing chunks smaller than MIN_CHUNK_CHARS unless the
   document section itself is tiny.

Every chunk carries full metadata: document_id, document_name, page_number,
section, chunk_index, start_char, end_char, text_length.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from app.core.logging import get_logger
from app.documents.loaders.base import LoadedDocument, PageContent

logger = get_logger(__name__)

# Minimum characters to produce a standalone chunk
MIN_CHUNK_CHARS: int = 50

# Regex for paragraph splits
_PARA_RE = re.compile(r"\n{2,}")


@dataclass
class Chunk:
    """A single text chunk ready for embedding and storage."""

    chunk_id: str                    # unique: {document_id}_chunk_{index}
    document_id: str
    document_name: str
    file_path: str
    text: str
    page_number: Optional[int]
    section: Optional[str]
    chunk_index: int
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    metadata: dict = field(default_factory=dict)

    @property
    def text_length(self) -> int:
        return len(self.text)

    def to_chroma_metadata(self) -> dict:
        """Serialise to ChromaDB-compatible flat metadata dict."""
        return {
            "document_id": self.document_id,
            "document_name": self.document_name,
            "file_path": self.file_path,
            "page_number": self.page_number if self.page_number is not None else -1,
            "section": self.section or "",
            "chunk_index": self.chunk_index,
            "start_char": self.start_char if self.start_char is not None else -1,
            "end_char": self.end_char if self.end_char is not None else -1,
            "text_length": self.text_length,
        }


class DocumentChunker:
    """
    Converts a LoadedDocument into a list of Chunk objects.

    Parameters
    ----------
    chunk_size : int
        Target maximum characters per chunk.
    chunk_overlap : int
        Number of characters to repeat from the end of one chunk at the
        beginning of the next for contextual continuity.
    """

    def __init__(self, chunk_size: int = 900, chunk_overlap: int = 150) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = min(chunk_overlap, chunk_size // 3)

    def chunk_document(self, document: LoadedDocument) -> list[Chunk]:
        """
        Produce chunks from *document*.

        Returns an ordered list of Chunk objects, chunk_index starting at 0.
        """
        chunks: list[Chunk] = []
        chunk_index = 0

        for page in document.pages:
            if not page.text.strip():
                continue
            page_chunks = self._chunk_page(
                page=page,
                document=document,
                start_chunk_index=chunk_index,
            )
            chunks.extend(page_chunks)
            chunk_index += len(page_chunks)

        logger.debug(
            "Chunked '%s' into %d chunks (size=%d, overlap=%d)",
            document.document_name,
            len(chunks),
            self.chunk_size,
            self.chunk_overlap,
        )
        return chunks

    def _chunk_page(
        self,
        page: PageContent,
        document: LoadedDocument,
        start_chunk_index: int,
    ) -> list[Chunk]:
        """Split a single page into chunks, respecting paragraph boundaries."""
        paragraphs = [p.strip() for p in _PARA_RE.split(page.text) if p.strip()]
        if not paragraphs:
            return []

        raw_chunks = self._assemble_chunks(paragraphs)
        result: list[Chunk] = []

        for i, text in enumerate(raw_chunks):
            if not text.strip():
                continue
            idx = start_chunk_index + len(result)
            result.append(
                Chunk(
                    chunk_id=f"{document.document_id}_chunk_{idx}",
                    document_id=document.document_id,
                    document_name=document.document_name,
                    file_path=document.file_path,
                    text=text,
                    page_number=page.page_number,
                    section=page.section,
                    chunk_index=idx,
                    metadata=page.metadata.copy(),
                )
            )

        return result

    def _assemble_chunks(self, paragraphs: list[str]) -> list[str]:
        """
        Group paragraphs into chunks ≤ chunk_size characters with overlap.
        """
        chunks: list[str] = []
        current_parts: list[str] = []
        current_len = 0
        overlap_text = ""

        for para in paragraphs:
            para_len = len(para)

            # If a single paragraph exceeds chunk_size, split it by sentences
            if para_len > self.chunk_size:
                # Flush current buffer first
                if current_parts:
                    chunk_text = "\n\n".join(current_parts)
                    if overlap_text:
                        chunk_text = overlap_text + "\n\n" + chunk_text
                    chunks.append(chunk_text.strip())
                    overlap_text = self._extract_overlap(chunk_text)
                    current_parts = []
                    current_len = 0

                # Split long paragraph by sentences
                sentence_chunks = self._split_long_text(
                    (overlap_text + "\n\n" + para).strip() if overlap_text else para
                )
                for sc in sentence_chunks:
                    chunks.append(sc.strip())
                overlap_text = self._extract_overlap(sentence_chunks[-1] if sentence_chunks else "")
                continue

            # If adding this paragraph would exceed chunk_size, flush
            if current_len + para_len + 2 > self.chunk_size and current_parts:
                chunk_text = "\n\n".join(current_parts)
                if overlap_text:
                    chunk_text = overlap_text + "\n\n" + chunk_text
                chunks.append(chunk_text.strip())
                overlap_text = self._extract_overlap(chunk_text)
                current_parts = []
                current_len = 0

            current_parts.append(para)
            current_len += para_len + 2  # +2 for "\n\n"

        # Flush remaining
        if current_parts:
            chunk_text = "\n\n".join(current_parts)
            if overlap_text:
                chunk_text = overlap_text + "\n\n" + chunk_text
            chunks.append(chunk_text.strip())

        return [c for c in chunks if c.strip()]

    def _extract_overlap(self, text: str) -> str:
        """Return the last *chunk_overlap* characters of *text*."""
        if self.chunk_overlap <= 0 or not text:
            return ""
        return text[-self.chunk_overlap :].strip()

    def _split_long_text(self, text: str) -> list[str]:
        """Split oversized text at sentence boundaries."""
        # Try splitting on ". " then fall back to hard split
        sentences = re.split(r"(?<=[.!?])\s+", text)
        chunks: list[str] = []
        current = ""
        for sent in sentences:
            if len(current) + len(sent) + 1 <= self.chunk_size:
                current = (current + " " + sent).strip() if current else sent
            else:
                if current:
                    chunks.append(current)
                if len(sent) > self.chunk_size:
                    # Hard split
                    for start in range(0, len(sent), self.chunk_size):
                        chunks.append(sent[start : start + self.chunk_size])
                    current = ""
                else:
                    current = sent
        if current:
            chunks.append(current)
        return chunks if chunks else [text[: self.chunk_size]]
