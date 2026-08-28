"""
Citation parsing and validation.

The LLM is given numbered citations [S1]..[SN] anchored to retrieved chunks.
After generation, we:
1. Parse all [Sx] references from the answer text.
2. Validate each ID exists in the source set.
3. Remove or flag any fabricated IDs.
4. Return cleaned citation records.
"""

from __future__ import annotations

import re
from typing import Optional

from app.core.logging import get_logger

logger = get_logger(__name__)

# Matches citation markers like [S1], [S12], etc.
_CITATION_RE = re.compile(r"\[S(\d+)\]")


def parse_citation_ids(text: str) -> list[str]:
    """
    Extract all unique citation IDs referenced in *text*.

    Returns a list like ["S1", "S3"] in order of first appearance.
    """
    seen: list[str] = []
    seen_set: set[str] = set()
    for match in _CITATION_RE.finditer(text):
        cid = f"S{match.group(1)}"
        if cid not in seen_set:
            seen.append(cid)
            seen_set.add(cid)
    return seen


def validate_citations(
    answer: str,
    valid_ids: set[str],
) -> tuple[str, list[str], list[str]]:
    """
    Validate that all citation IDs in *answer* exist in *valid_ids*.

    Returns:
        cleaned_answer:  Answer with invalid citations flagged/removed.
        valid_cited:     List of citation IDs that were valid.
        invalid_cited:   List of citation IDs that were NOT valid.
    """
    cited = parse_citation_ids(answer)
    valid_cited: list[str] = []
    invalid_cited: list[str] = []

    for cid in cited:
        if cid in valid_ids:
            valid_cited.append(cid)
        else:
            invalid_cited.append(cid)
            logger.warning(
                "LLM produced invalid citation [%s] not in source set %s",
                cid,
                sorted(valid_ids),
            )

    # Remove invalid citations from the answer text
    cleaned = answer
    for bad_id in invalid_cited:
        cleaned = cleaned.replace(f"[{bad_id}]", "")

    # Tidy up any double spaces or leading/trailing bracket artefacts
    cleaned = re.sub(r"  +", " ", cleaned).strip()

    if invalid_cited:
        logger.warning(
            "Removed %d invalid citation(s): %s",
            len(invalid_cited),
            invalid_cited,
        )

    return cleaned, valid_cited, invalid_cited


def build_context_blocks(
    results: list,
    max_chunks: int = 5,
) -> tuple[list[dict], dict[str, object]]:
    """
    Convert search results into numbered citation context blocks.

    Args:
        results:    List of SearchResult objects.
        max_chunks: Maximum blocks to include.

    Returns:
        A tuple of:
        - context_blocks: List of dicts with keys id/document/page/section/text
        - source_map:     Dict mapping citation ID → SearchResult
    """
    # Deduplicate by chunk_id while preserving score order
    seen_chunk_ids: set[str] = set()
    unique_results: list = []
    for r in results:
        if r.chunk_id not in seen_chunk_ids:
            seen_chunk_ids.add(r.chunk_id)
            unique_results.append(r)
        if len(unique_results) >= max_chunks:
            break

    context_blocks: list[dict] = []
    source_map: dict[str, object] = {}

    for i, result in enumerate(unique_results, start=1):
        cid = f"S{i}"
        context_blocks.append(
            {
                "id": cid,
                "document": result.document_name,
                "document_id": result.document_id,
                "page": result.page_number,
                "section": result.section,
                "text": result.text,
                "score": result.score,
            }
        )
        source_map[cid] = result

    return context_blocks, source_map
