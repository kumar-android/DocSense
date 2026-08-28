"""
Document comparison workflow.

Retrieves relevant content from two documents independently,
then generates a structured comparison using the LLM.
"""

from __future__ import annotations

import time

from app.core.logging import get_logger
from app.documents.service import DocumentService
from app.llm.ollama import OllamaLLMProvider
from app.models.chat import CitationRecord, CompareRequest, CompareResponse
from app.rag.citation import build_context_blocks, validate_citations
from app.rag.prompt import COMPARISON_SYSTEM_PROMPT, build_comparison_prompt
from app.rag.retriever import Retriever

logger = get_logger(__name__)


class CompareWorkflow:
    """Compare two documents on a given aspect."""

    def __init__(
        self,
        document_service: DocumentService,
        retriever: Retriever,
        llm: OllamaLLMProvider,
        top_k: int = 4,
    ) -> None:
        self._doc_service = document_service
        self._retriever = retriever
        self._llm = llm
        self._top_k = top_k

    def run(self, request: CompareRequest) -> CompareResponse:
        """Run document comparison workflow."""
        t0 = time.perf_counter()

        rec_a = self._doc_service.get_document(request.document_id_a)
        rec_b = self._doc_service.get_document(request.document_id_b)

        if not rec_a:
            raise KeyError(f"Document A not found: {request.document_id_a}")
        if not rec_b:
            raise KeyError(f"Document B not found: {request.document_id_b}")

        # Retrieve relevant chunks from each document separately
        results_a = self._retriever.retrieve(
            query=request.aspect,
            top_k=self._top_k,
            document_ids=[request.document_id_a],
        )
        results_b = self._retriever.retrieve(
            query=request.aspect,
            top_k=self._top_k,
            document_ids=[request.document_id_b],
        )

        # Build citation blocks for each document with non-overlapping IDs
        blocks_a, source_map_a = build_context_blocks(results_a, max_chunks=self._top_k)
        # Offset S-IDs for doc B so they don't collide (e.g. S5..S8)
        offset = len(blocks_a)
        blocks_b_raw, source_map_b_raw = build_context_blocks(
            results_b, max_chunks=self._top_k
        )
        blocks_b = []
        source_map_b = {}
        for block in blocks_b_raw:
            old_id = block["id"]
            num = int(old_id[1:]) + offset
            new_id = f"S{num}"
            block = {**block, "id": new_id}
            blocks_b.append(block)
            old_result = source_map_b_raw[old_id]
            source_map_b[new_id] = old_result

        combined_source_map = {**source_map_a, **source_map_b}
        valid_ids: set[str] = set(combined_source_map.keys())

        prompt = build_comparison_prompt(
            question=request.aspect,
            doc_a_name=rec_a.document_name,
            doc_b_name=rec_b.document_name,
            context_blocks_a=blocks_a,
            context_blocks_b=blocks_b,
        )

        raw_answer = self._llm.generate(
            prompt=prompt,
            system=COMPARISON_SYSTEM_PROMPT,
            temperature=0.1,
        )

        cleaned_answer, valid_cited, invalid_cited = validate_citations(
            raw_answer, valid_ids
        )

        citation_records: list[CitationRecord] = []
        for cid in valid_cited:
            result = combined_source_map.get(cid)
            if result is None:
                continue
            citation_records.append(
                CitationRecord(
                    id=cid,
                    document_id=result.document_id,
                    document_name=result.document_name,
                    page=result.page_number,
                    section=result.section,
                    score=round(result.score, 4),
                    text_preview=result.text[:300],
                    full_text=result.text,
                )
            )

        total_ms = int((time.perf_counter() - t0) * 1000)
        logger.info("Comparison complete in %dms", total_ms)

        return CompareResponse(
            document_id_a=rec_a.document_id,
            document_name_a=rec_a.document_name,
            document_id_b=rec_b.document_id,
            document_name_b=rec_b.document_name,
            comparison=cleaned_answer,
            citations=citation_records,
            metadata={
                "latency_ms": total_ms,
                "model": self._llm.model_name,
                "chunks_a": len(results_a),
                "chunks_b": len(results_b),
            },
        )
