"""
Document summarization workflow using map-reduce.

For long documents, the document is split into chunks, each chunk is
summarized individually (MAP step), and the chunk summaries are then
combined into a final summary (REDUCE step).

This avoids overflowing the LLM context window for large documents.
"""

from __future__ import annotations

import time
from typing import Optional

from app.core.logging import get_logger
from app.documents.service import DocumentService
from app.documents.loaders import get_loader_for_extension
from app.documents.chunker import DocumentChunker
from app.llm.ollama import OllamaLLMProvider
from app.models.chat import SummarizeRequest, SummarizeResponse
from app.rag.prompt import (
    CHUNK_SUMMARY_SYSTEM_PROMPT,
    SUMMARIZE_SYSTEM_PROMPT,
)

logger = get_logger(__name__)

# Maximum characters to send to the LLM in a single REDUCE step
_MAX_REDUCE_CHARS = 12000


class SummarizeWorkflow:
    """Map-reduce document summarization workflow."""

    def __init__(
        self,
        document_service: DocumentService,
        llm: OllamaLLMProvider,
        chunk_size: int = 1200,
    ) -> None:
        self._doc_service = document_service
        self._llm = llm
        self._chunk_size = chunk_size
        self._chunker = DocumentChunker(chunk_size=chunk_size, chunk_overlap=0)

    def run(self, request: SummarizeRequest) -> SummarizeResponse:
        """Run map-reduce summarization for one document."""
        from pathlib import Path

        t0 = time.perf_counter()

        record = self._doc_service.get_document(request.document_id)
        if not record:
            raise KeyError(f"Document not found: {request.document_id}")

        file_path = Path(record.file_path)
        loader = get_loader_for_extension(record.extension)
        loaded_doc = loader.load(file_path, record.document_id)

        full_text = loaded_doc.full_text
        if not full_text.strip():
            raise ValueError(
                f"'{record.document_name}' contains no extractable text to summarize."
            )

        # If document is short enough to fit comfortably in LLM context, summarize directly
        if len(full_text) <= 4000:
            logger.info(
                "Summarizing '%s': direct single-pass (%d chars)",
                record.document_name,
                len(full_text),
            )
            final_summary = self._llm.generate(
                prompt=f"Document: {record.document_name}\n\n{full_text}\n\n"
                       f"Write a comprehensive summary in approximately "
                       f"{request.max_length} words:",
                system=SUMMARIZE_SYSTEM_PROMPT,
                temperature=0.1,
            )
            total_ms = int((time.perf_counter() - t0) * 1000)
            return SummarizeResponse(
                document_id=record.document_id,
                document_name=record.document_name,
                summary=final_summary,
                chunk_count=1,
                metadata={
                    "latency_ms": total_ms,
                    "model": self._llm.model_name,
                    "mode": "direct",
                },
            )

        # For longer documents: Map-Reduce with bounded sections (max 4 sections)
        chunks = self._chunker.chunk_document(loaded_doc)
        if not chunks:
            raise ValueError(
                f"'{record.document_name}' produced no chunks to summarize."
            )

        # Batch chunks into up to 4 partitions to keep LLM calls bounded
        max_partitions = 4
        partition_size = max(1, len(chunks) // max_partitions)
        sections: list[str] = []
        for i in range(0, len(chunks), partition_size):
            group = chunks[i : i + partition_size]
            sections.append("\n\n".join(c.text for c in group))
            if len(sections) >= max_partitions:
                break

        logger.info(
            "Summarizing '%s': %d sections (map phase)",
            record.document_name,
            len(sections),
            extra={"document_id": record.document_id},
        )

        chunk_summaries: list[str] = []
        for i, sec in enumerate(sections):
            try:
                summary = self._llm.generate(
                    prompt=sec[:4000],
                    system=CHUNK_SUMMARY_SYSTEM_PROMPT,
                    temperature=0.1,
                )
                chunk_summaries.append(summary)
            except Exception as exc:
                logger.warning("Section %d summary failed: %s", i, exc)
                chunk_summaries.append(sec[:300] + "...")

        # ── REDUCE: combine section summaries into final summary ───────────────
        combined = "\n\n".join(chunk_summaries)
        if len(combined) > _MAX_REDUCE_CHARS:
            combined = combined[:_MAX_REDUCE_CHARS] + "\n\n[Content truncated]"

        logger.info(
            "Summarizing '%s': reduce phase (%d chars)",
            record.document_name,
            len(combined),
        )

        final_summary = self._llm.generate(
            prompt=f"Document: {record.document_name}\n\n{combined}\n\n"
                   f"Write a comprehensive summary in approximately "
                   f"{request.max_length} words:",
            system=SUMMARIZE_SYSTEM_PROMPT,
            temperature=0.1,
        )

        total_ms = int((time.perf_counter() - t0) * 1000)
        logger.info(
            "Summarization complete for '%s' in %dms",
            record.document_name,
            total_ms,
        )

        return SummarizeResponse(
            document_id=record.document_id,
            document_name=record.document_name,
            summary=final_summary,
            chunk_count=len(chunks),
            metadata={
                "latency_ms": total_ms,
                "model": self._llm.model_name,
                "chunk_count": len(chunks),
            },
        )
