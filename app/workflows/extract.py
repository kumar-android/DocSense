"""
Structured information extraction workflow.

The LLM is asked to return a JSON object containing the requested fields.
We validate and parse the JSON before returning to the frontend.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from app.core.logging import get_logger
from app.documents.service import DocumentService
from app.llm.ollama import OllamaLLMProvider
from app.models.chat import ExtractRequest, ExtractResponse
from app.rag.prompt import EXTRACT_SYSTEM_PROMPT
from app.rag.retriever import Retriever

logger = get_logger(__name__)

def _parse_json_from_response(text: str) -> dict:
    """
    Attempt to extract and parse a JSON object or array from LLM output.
    Tries direct parse, code-fenced JSON, then bare JSON object/array.
    """
    cleaned = text.strip()

    # 1. Direct JSON parse
    try:
        parsed = json.loads(cleaned)
        return {"items": parsed} if isinstance(parsed, list) else parsed
    except json.JSONDecodeError:
        pass

    # 2. Code-fenced ```json ... ``` block (object or array)
    code_block = re.search(r"```(?:json)?\s*([\{\[].*?[\}\]])\s*```", cleaned, re.DOTALL)
    if code_block:
        try:
            parsed = json.loads(code_block.group(1))
            return {"items": parsed} if isinstance(parsed, list) else parsed
        except json.JSONDecodeError:
            pass

    # 3. Bare JSON object or array
    bare = re.search(r"([\{\[].*[\}\]])", cleaned, re.DOTALL)
    if bare:
        try:
            parsed = json.loads(bare.group(1))
            return {"items": parsed} if isinstance(parsed, list) else parsed
        except json.JSONDecodeError:
            pass

    # Fallback
    return {"raw_text": text, "parse_error": "Could not parse JSON from LLM response."}


class ExtractWorkflow:
    """Structured information extraction from a single document."""

    def __init__(
        self,
        document_service: DocumentService,
        retriever: Retriever,
        llm: OllamaLLMProvider,
        top_k: int = 8,
    ) -> None:
        self._doc_service = document_service
        self._retriever = retriever
        self._llm = llm
        self._top_k = top_k

    def run(self, request: ExtractRequest) -> ExtractResponse:
        """Run structured extraction for a document."""
        t0 = time.perf_counter()

        record = self._doc_service.get_document(request.document_id)
        if not record:
            raise KeyError(f"Document not found: {request.document_id}")

        # Retrieve relevant chunks using the extraction prompt as query
        results = self._retriever.retrieve(
            query=request.extraction_prompt,
            top_k=self._top_k,
            document_ids=[request.document_id],
        )

        context = "\n\n---\n\n".join(
            f"[Page {r.page_number or 'N/A'}] {r.text}" for r in results
        )

        prompt = (
            f"Document: {record.document_name}\n\n"
            f"DOCUMENT CONTENT:\n{context}\n\n"
            f"EXTRACTION TASK:\n{request.extraction_prompt}\n\n"
            "Return a JSON object with the extracted information. "
            "Use null for missing values. Return ONLY valid JSON."
        )

        raw_response = self._llm.generate(
            prompt=prompt,
            system=EXTRACT_SYSTEM_PROMPT,
            temperature=0.05,
        )

        extracted = _parse_json_from_response(raw_response)
        total_ms = int((time.perf_counter() - t0) * 1000)

        logger.info(
            "Extraction complete for '%s' in %dms",
            record.document_name,
            total_ms,
        )

        return ExtractResponse(
            document_id=record.document_id,
            document_name=record.document_name,
            extracted=extracted,
            raw_response=raw_response,
            metadata={
                "latency_ms": total_ms,
                "model": self._llm.model_name,
                "chunks_used": len(results),
            },
        )
