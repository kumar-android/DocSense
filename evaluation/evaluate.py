#!/usr/bin/env python3
"""
DocSense RAG Evaluation Script.

Evaluates the RAG pipeline against a curated dataset of 20 questions.

Metrics computed:
- Retrieval Hit Rate:       fraction of questions where at least one expected
                            document was retrieved
- Citation Validity Rate:  fraction of answers where all citations are valid
                           (backed by actual retrieved chunks)
- Answer Keyword Accuracy: fraction of questions where expected keywords
                           appear in the generated answer
- No-Answer Handling:      fraction of "no answer" questions where the system
                           correctly declined to answer

Usage:
    # Requires running backend:
    uvicorn app.main:app

    python evaluation/evaluate.py
    python evaluation/evaluate.py --url http://localhost:8000 --output results.json

IMPORTANT: These metrics are lightweight proxies, not ground-truth accuracy.
They measure retrieval and citation correctness, not semantic quality.
"""

from __future__ import annotations

import json
import sys
import time
import argparse
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    import httpx
except ImportError:
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "httpx"], check=True)
    import httpx

DATASET_PATH = Path(__file__).parent / "dataset.json"

# Keywords that indicate "I don't know" responses
NO_ANSWER_PHRASES = [
    "couldn't find",
    "cannot find",
    "not found",
    "not in the",
    "no information",
    "unable to find",
    "don't have information",
    "not mentioned",
    "not available",
    "i don't know",
    "cannot determine",
    "not provided",
    "not supported",
]


def load_dataset() -> list[dict]:
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset not found: {DATASET_PATH}")
    with open(DATASET_PATH, encoding="utf-8") as f:
        return json.load(f)


def query_api(base_url: str, question: str, debug: bool = False) -> dict:
    """Send a question to the DocSense API and return the response."""
    payload = {"question": question, "debug": debug}
    resp = httpx.post(
        f"{base_url}/api/chat",
        json=payload,
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()


def check_retrieval_hit(
    response: dict, expected_docs: list[str]
) -> tuple[bool, list[str]]:
    """
    Check if any expected document was retrieved.

    Returns (hit: bool, retrieved_docs: list[str])
    """
    if not expected_docs:
        return True, []

    retrieved_names = set()
    for citation in response.get("citations", []):
        name = citation.get("document_name", "")
        retrieved_names.add(name)
    # Also check debug info if available
    debug = response.get("debug")
    if debug and debug.get("chunks"):
        for chunk in debug["chunks"]:
            retrieved_names.add(chunk.get("document", ""))

    retrieved_list = list(retrieved_names)

    for expected in expected_docs:
        expected_base = Path(expected).stem
        for retrieved in retrieved_names:
            retrieved_base = Path(retrieved).stem
            if expected_base in retrieved_base or retrieved_base in expected_base:
                return True, retrieved_list

    return False, retrieved_list


def check_citation_validity(response: dict) -> tuple[bool, int, int]:
    """
    Check that all citations in the answer are present in the citation list.

    Returns (all_valid, valid_count, total_count)
    """
    import re

    answer = response.get("answer", "")
    citations = response.get("citations", [])
    valid_ids = {c["id"] for c in citations}

    cited_in_answer = set(re.findall(r"\[S(\d+)\]", answer))
    cited_ids = {f"S{n}" for n in cited_in_answer}

    invalid = cited_ids - valid_ids
    return len(invalid) == 0, len(cited_ids) - len(invalid), len(cited_ids)


def check_keyword_accuracy(response: dict, keywords: list[str]) -> tuple[bool, list[str]]:
    """
    Check that expected keywords appear in the answer (case-insensitive).

    Returns (all_present, missing_keywords)
    """
    if not keywords:
        return True, []

    answer = response.get("answer", "").lower()
    missing = [kw for kw in keywords if kw.lower() not in answer]
    return len(missing) == 0, missing


def is_no_answer_response(response: dict) -> bool:
    """Check if the response indicates the system doesn't know the answer."""
    answer = response.get("answer", "").lower()
    return any(phrase in answer for phrase in NO_ANSWER_PHRASES)


def print_separator(char: str = "─", width: int = 70) -> None:
    print(char * width)


def evaluate(base_url: str, verbose: bool = False) -> dict[str, Any]:
    dataset = load_dataset()
    print(f"\nDocSense RAG Evaluation")
    print(f"Dataset: {len(dataset)} questions")
    print(f"Target:  {base_url}")
    print_separator()

    results = []
    metrics = {
        "retrieval_hits": 0,
        "citation_valid": 0,
        "keyword_match": 0,
        "no_answer_handled": 0,
        "errors": 0,
        "total": len(dataset),
        "total_no_answer": 0,
        "total_with_expected_docs": 0,
        "total_with_keywords": 0,
        "total_latency_ms": 0,
    }

    for q_data in dataset:
        q_id = q_data["id"]
        question = q_data["question"]
        expected_docs = q_data.get("expected_documents", [])
        expected_keywords = q_data.get("expected_keywords", [])
        is_no_answer = q_data.get("expected_no_answer", False)
        category = q_data.get("category", "unknown")

        print(f"\n[{q_id}] {category.upper()}")
        print(f"  Q: {question[:80]}{'...' if len(question) > 80 else ''}")

        t0 = time.perf_counter()
        try:
            response = query_api(base_url, question, debug=True)
        except Exception as exc:
            print(f"  ✗ API ERROR: {exc}")
            metrics["errors"] += 1
            results.append({
                "id": q_id,
                "error": str(exc),
                "question": question,
            })
            continue

        latency_ms = int((time.perf_counter() - t0) * 1000)
        metrics["total_latency_ms"] += latency_ms

        answer = response.get("answer", "")
        citation_count = len(response.get("citations", []))

        # ── Retrieval hit ────────────────────────────────────────────────
        if expected_docs:
            metrics["total_with_expected_docs"] += 1
            hit, retrieved = check_retrieval_hit(response, expected_docs)
            if hit:
                metrics["retrieval_hits"] += 1
            retrieval_sym = "✓" if hit else "✗"
            print(f"  {retrieval_sym} Retrieval: {'HIT' if hit else 'MISS'} | {citation_count} citations | {latency_ms}ms")
            if verbose and not hit:
                print(f"    Expected: {expected_docs}")
                print(f"    Got:      {retrieved}")

        # ── No-answer handling ───────────────────────────────────────────
        if is_no_answer:
            metrics["total_no_answer"] += 1
            declined = is_no_answer_response(response)
            if declined:
                metrics["no_answer_handled"] += 1
            sym = "✓" if declined else "✗"
            print(f"  {sym} No-answer: {'CORRECTLY DECLINED' if declined else 'HALLUCINATED'}")
            if verbose:
                print(f"    Answer preview: {answer[:120]}...")

        # ── Citation validity ────────────────────────────────────────────
        if citation_count > 0:
            all_valid, valid_n, total_n = check_citation_validity(response)
            if all_valid:
                metrics["citation_valid"] += 1
            sym = "✓" if all_valid else "✗"
            print(f"  {sym} Citations: {valid_n}/{total_n} valid")

        # ── Keyword accuracy ─────────────────────────────────────────────
        if expected_keywords:
            metrics["total_with_keywords"] += 1
            all_present, missing = check_keyword_accuracy(response, expected_keywords)
            if all_present:
                metrics["keyword_match"] += 1
            sym = "✓" if all_present else "✗"
            print(f"  {sym} Keywords: {'all present' if all_present else 'missing: ' + ', '.join(missing)}")

        if verbose:
            print(f"  Answer: {answer[:200]}{'...' if len(answer) > 200 else ''}")

        results.append({
            "id": q_id,
            "category": category,
            "question": question,
            "answer_preview": answer[:200],
            "citation_count": citation_count,
            "latency_ms": latency_ms,
        })

    # ── Summary ──────────────────────────────────────────────────────────────
    print("\n")
    print_separator("═")
    print("EVALUATION RESULTS")
    print_separator("═")

    def _pct(num: int, denom: int) -> str:
        if denom == 0:
            return "N/A"
        return f"{num}/{denom} ({100*num/denom:.1f}%)"

    n_docs = metrics["total_with_expected_docs"]
    n_kw   = metrics["total_with_keywords"]
    n_na   = metrics["total_no_answer"]
    n_cite = metrics["total"] - metrics["errors"]

    print(f"\nRetrieval Hit Rate:      {_pct(metrics['retrieval_hits'], n_docs)}")
    print(f"  (Questions where at least one expected document was retrieved)")

    print(f"\nAnswer Keyword Accuracy: {_pct(metrics['keyword_match'], n_kw)}")
    print(f"  (Questions where all expected keywords appear in the answer)")

    print(f"\nNo-Answer Handling:      {_pct(metrics['no_answer_handled'], n_na)}")
    print(f"  (Questions with no answer that were correctly declined)")

    print(f"\nCitation Validity Rate:  {_pct(metrics['citation_valid'], n_cite)}")
    print(f"  (Answers where all citation IDs are backed by retrieved chunks)")

    avg_latency = metrics["total_latency_ms"] // max(n_cite, 1)
    print(f"\nAverage Latency:         {avg_latency}ms")
    print(f"Errors:                  {metrics['errors']}/{metrics['total']}")

    print("\n")
    print("IMPORTANT DISCLAIMER:")
    print("  These metrics are lightweight proxies, not full semantic accuracy.")
    print("  They measure retrieval success, citation grounding, and keyword")
    print("  presence — not whether the answer is factually correct.")
    print_separator("═")

    return {
        "metrics": metrics,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate DocSense RAG pipeline")
    parser.add_argument(
        "--url",
        default="http://localhost:8000",
        help="DocSense API base URL",
    )
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--output", help="Write results to JSON file")
    args = parser.parse_args()

    output = evaluate(args.url, verbose=args.verbose)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2)
        print(f"\nResults written to {args.output}")


if __name__ == "__main__":
    main()
