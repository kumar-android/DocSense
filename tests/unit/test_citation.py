"""
Unit tests for citation parsing and validation.
No Ollama required.
"""

from __future__ import annotations

import pytest

from app.rag.citation import (
    build_context_blocks,
    parse_citation_ids,
    validate_citations,
)


class TestParseCitationIds:
    def test_extracts_single_citation(self):
        text = "According to [S1], FastAPI is fast."
        ids = parse_citation_ids(text)
        assert ids == ["S1"]

    def test_extracts_multiple_citations(self):
        text = "See [S1] and [S2] for details. Also [S3]."
        ids = parse_citation_ids(text)
        assert ids == ["S1", "S2", "S3"]

    def test_no_citations(self):
        text = "There are no citations in this text."
        ids = parse_citation_ids(text)
        assert ids == []

    def test_duplicate_citations_deduplicated(self):
        text = "[S1] is mentioned here and [S1] again."
        ids = parse_citation_ids(text)
        assert ids == ["S1"]

    def test_preserves_order(self):
        text = "[S3] comes before [S1] which comes before [S2]."
        ids = parse_citation_ids(text)
        assert ids == ["S3", "S1", "S2"]

    def test_no_match_for_lowercase(self):
        text = "[s1] is lowercase and should not match."
        ids = parse_citation_ids(text)
        assert ids == []

    def test_multi_digit_citation(self):
        text = "See [S12] for more details."
        ids = parse_citation_ids(text)
        assert ids == ["S12"]


class TestValidateCitations:
    def test_valid_citations_pass(self):
        answer = "FastAPI uses Pydantic [S1]. It is async [S2]."
        valid_ids = {"S1", "S2"}
        cleaned, valid, invalid = validate_citations(answer, valid_ids)
        assert valid == ["S1", "S2"]
        assert invalid == []
        assert "[S1]" in cleaned

    def test_invalid_citation_removed(self):
        answer = "Some claim [S99]."
        valid_ids = {"S1", "S2"}
        cleaned, valid, invalid = validate_citations(answer, valid_ids)
        assert "S99" in invalid
        assert "[S99]" not in cleaned

    def test_mixed_valid_invalid(self):
        answer = "Valid [S1] and invalid [S5]."
        valid_ids = {"S1", "S2"}
        cleaned, valid, invalid = validate_citations(answer, valid_ids)
        assert "S1" in valid
        assert "S5" in invalid
        assert "[S5]" not in cleaned
        assert "[S1]" in cleaned

    def test_no_citations_in_answer(self):
        answer = "I don't know the answer."
        valid_ids = {"S1"}
        cleaned, valid, invalid = validate_citations(answer, valid_ids)
        assert valid == []
        assert invalid == []
        assert cleaned == answer

    def test_all_invalid_returns_clean_text(self):
        answer = "Fake claim [S1] [S2] [S3]."
        valid_ids = set()
        cleaned, valid, invalid = validate_citations(answer, valid_ids)
        assert valid == []
        assert set(invalid) == {"S1", "S2", "S3"}


class TestBuildContextBlocks:
    def _make_result(self, chunk_id, doc_id, doc_name, page, section, text, score):
        result = type("SearchResult", (), {
            "chunk_id": chunk_id,
            "document_id": doc_id,
            "document_name": doc_name,
            "page_number": page,
            "section": section,
            "text": text,
            "score": score,
        })()
        return result

    def test_builds_citation_ids(self):
        results = [
            self._make_result("c1", "d1", "doc1.txt", 1, "Intro", "text1", 0.9),
            self._make_result("c2", "d1", "doc1.txt", 2, "Body", "text2", 0.8),
        ]
        blocks, source_map = build_context_blocks(results)
        assert len(blocks) == 2
        assert blocks[0]["id"] == "S1"
        assert blocks[1]["id"] == "S2"

    def test_source_map_contains_all_ids(self):
        results = [
            self._make_result("c1", "d1", "doc1.txt", 1, "Intro", "text1", 0.9),
        ]
        blocks, source_map = build_context_blocks(results)
        assert "S1" in source_map

    def test_respects_max_chunks(self):
        results = [
            self._make_result(f"c{i}", "d1", "doc1.txt", i, "Sec", f"text{i}", 0.9 - i*0.1)
            for i in range(10)
        ]
        blocks, _ = build_context_blocks(results, max_chunks=3)
        assert len(blocks) == 3

    def test_deduplicates_chunks(self):
        # Same chunk_id twice
        results = [
            self._make_result("c1", "d1", "doc1.txt", 1, "Intro", "text1", 0.9),
            self._make_result("c1", "d1", "doc1.txt", 1, "Intro", "text1", 0.8),
        ]
        blocks, _ = build_context_blocks(results)
        assert len(blocks) == 1
