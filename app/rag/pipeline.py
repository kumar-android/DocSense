"""
Main RAG pipeline orchestrator.

Ties together:
- Retrieval
- Context building with citation IDs
- RAG prompt construction
- LLM generation
- Citation validation
- Response assembly
"""

from __future__ import annotations

import time
from typing import Optional

from app.core.logging import get_logger
from app.llm.ollama import OllamaLLMProvider
from app.models.chat import (
    ChatMessage,
    CitationRecord,
    ChatResponse,
    QueryType,
    RetrievalDebugInfo,
)
from app.rag.citation import build_context_blocks, validate_citations
from app.rag.prompt import RAG_SYSTEM_PROMPT, build_rag_prompt
from app.rag.retriever import Retriever

logger = get_logger(__name__)

# If the LLM response is very short and contains no citation,
# this is the threshold used to decide if it's an "I don't know" answer.
_SHORT_ANSWER_THRESHOLD = 200


class RAGPipeline:
    """
    End-to-end RAG pipeline.

    Usage::

        pipeline = RAGPipeline(retriever, llm)
        response = pipeline.run(question="...", history=[...])
    """

    def __init__(
        self,
        retriever: Retriever,
        llm: OllamaLLMProvider,
        top_k: int = 5,
        max_context_chunks: int = 5,
        temperature: float = 0.1,
    ) -> None:
        self._retriever = retriever
        self._llm = llm
        self._top_k = top_k
        self._max_context_chunks = max_context_chunks
        self._temperature = temperature

    def run(
        self,
        question: str,
        history: Optional[list[ChatMessage]] = None,
        document_ids: Optional[list[str]] = None,
        include_debug: bool = False,
    ) -> ChatResponse:
        """
        Run the full RAG pipeline for a user question.

        Returns:
            ChatResponse with answer, citations, and metadata.
        """
        t_total_start = time.perf_counter()

        # ── 1. Retrieve relevant chunks ──────────────────────────────────────
        t_retrieve = time.perf_counter()
        results = self._retriever.retrieve(
            query=question,
            top_k=self._top_k,
            document_ids=document_ids,
        )
        retrieve_ms = int((time.perf_counter() - t_retrieve) * 1000)

        # ── 2. Build context blocks with citation IDs ────────────────────────
        context_blocks, source_map = build_context_blocks(
            results, max_chunks=self._max_context_chunks
        )
        valid_ids: set[str] = set(source_map.keys())

        # ── 3. Build prompt ──────────────────────────────────────────────────
        history_dicts: list[dict] = []
        if history:
            history_dicts = [
                {"role": m.role, "content": m.content} for m in history
            ]

        prompt = build_rag_prompt(
            question=question,
            context_blocks=context_blocks,
            history=history_dicts if history_dicts else None,
        )

        # ── 4. Generate answer ───────────────────────────────────────────────
        t_llm = time.perf_counter()
        try:
            raw_answer = self._llm.generate(
                prompt=prompt,
                system=RAG_SYSTEM_PROMPT,
                temperature=self._temperature,
            )
        except RuntimeError as exc:
            logger.error("LLM generation failed: %s", exc)
            raise
        llm_ms = int((time.perf_counter() - t_llm) * 1000)

        # ── 5. Validate citations ────────────────────────────────────────────
        cleaned_answer, valid_cited, invalid_cited = validate_citations(
            raw_answer, valid_ids
        )

        # ── 6. Assemble citation records ─────────────────────────────────────
        citation_records: list[CitationRecord] = []
        for cid in valid_cited:
            result = source_map.get(cid)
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

        total_ms = int((time.perf_counter() - t_total_start) * 1000)

        # ── 7. Build debug info (dev mode only) ──────────────────────────────
        debug_info: Optional[RetrievalDebugInfo] = None
        if include_debug and results:
            debug_info = RetrievalDebugInfo(
                query=question,
                chunks=[
                    {
                        "id": f"S{i + 1}",
                        "chunk_id": r.chunk_id,
                        "document": r.document_name,
                        "page": r.page_number,
                        "section": r.section,
                        "score": round(r.score, 4),
                        "text_preview": r.text[:200],
                    }
                    for i, r in enumerate(results[: self._max_context_chunks])
                ],
            )

        logger.info(
            "RAG pipeline complete",
            extra={
                "latency_ms": total_ms,
                "query": question[:80],
                "model": self._llm.model_name,
                "retrieved_chunks": len(results),
                "valid_citations": len(valid_cited),
                "invalid_citations": len(invalid_cited),
            },
        )

        return ChatResponse(
            answer=cleaned_answer,
            citations=citation_records,
            query_type=QueryType.QA,
            metadata={
                "retrieved_chunks": len(results),
                "model": self._llm.model_name,
                "latency_ms": total_ms,
                "retrieve_ms": retrieve_ms,
                "llm_ms": llm_ms,
                "invalid_citations_removed": invalid_cited,
                "context_blocks": len(context_blocks),
            },
            debug=debug_info,
        )
