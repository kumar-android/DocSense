"""
Integration tests for the RAG pipeline behavior:
- Grounded answer generation
- Citation handling (valid & invalid)
- "I don't know" handling for unanswerable questions
- Multi-document retrieval
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock
import pytest

from app.core.config import Settings
from app.documents.service import DocumentService
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import Retriever
from app.vectorstore.chroma import ChromaVectorStore


@pytest.fixture
def rag_setup(tmp_dir: Path, mock_embedding_provider):
    """Setup a full local RAG pipeline with ChromaDB and mocked LLM."""
    settings = Settings(
        app_name="DocSense-Test",
        chroma_path=str(tmp_dir / "chroma"),
        documents_dir=str(tmp_dir / "documents"),
        llm_model="test-llm",
        embedding_model="test-embed",
        top_k=3,
        max_context_chunks=3,
    )
    settings.documents_path.mkdir(parents=True, exist_ok=True)

    vs = ChromaVectorStore(
        persist_directory=settings.chroma_path_resolved,
        collection_name="test_rag_col",
    )
    svc = DocumentService(settings, vs, mock_embedding_provider)
    retriever = Retriever(vs, mock_embedding_provider, top_k=settings.top_k)

    llm = MagicMock()
    llm.model_name = "test-llm"
    llm.is_available.return_value = True

    pipeline = RAGPipeline(
        retriever=retriever,
        llm=llm,
        top_k=settings.top_k,
        max_context_chunks=settings.max_context_chunks,
    )

    return {
        "service": svc,
        "pipeline": pipeline,
        "llm": llm,
        "vector_store": vs,
    }


def test_grounded_answer_with_valid_citations(rag_setup):
    svc = rag_setup["service"]
    pipeline = rag_setup["pipeline"]
    llm = rag_setup["llm"]

    # Ingest document
    content = b"FastAPI is a Python web framework.\n\nIt uses Pydantic for validation."
    rec = svc.upload_document("fastapi.txt", content)
    svc.index_document(rec.document_id)

    # Mock LLM response with valid citation [S1]
    llm.generate.return_value = "FastAPI uses Pydantic for validation [S1]."

    response = pipeline.run(question="What does FastAPI use?")

    assert "FastAPI uses Pydantic" in response.answer
    assert len(response.citations) >= 1
    assert response.citations[0].id == "S1"
    assert response.citations[0].document_name == "fastapi.txt"


def test_invalid_citation_is_removed_and_flagged(rag_setup):
    svc = rag_setup["service"]
    pipeline = rag_setup["pipeline"]
    llm = rag_setup["llm"]

    # Ingest document
    content = b"Docker containers package applications and dependencies."
    rec = svc.upload_document("docker.txt", content)
    svc.index_document(rec.document_id)

    # Mock LLM hallucinating citation [S99]
    llm.generate.return_value = "Docker runs containers [S1] and invented quantum computing [S99]."

    response = pipeline.run(question="What is Docker?")

    # S99 should be stripped from the answer text
    assert "[S99]" not in response.answer
    # metadata should record the invalid citation removal
    assert "S99" in response.metadata.get("invalid_citations_removed", [])


def test_unanswerable_question_handling(rag_setup):
    svc = rag_setup["service"]
    pipeline = rag_setup["pipeline"]
    llm = rag_setup["llm"]

    # Ingest technical document
    content = b"Git is a distributed version control system."
    rec = svc.upload_document("git.txt", content)
    svc.index_document(rec.document_id)

    # Mock LLM responding that info is not in context
    llm.generate.return_value = "I couldn't find information about employee bonuses in the indexed documents."

    response = pipeline.run(question="What is the employee bonus policy?")

    assert "couldn't find" in response.answer.lower()
    # No citations should be returned if no citations were generated
    assert len(response.citations) == 0


def test_multi_document_retrieval(rag_setup):
    svc = rag_setup["service"]
    pipeline = rag_setup["pipeline"]
    llm = rag_setup["llm"]

    # Ingest doc 1
    rec1 = svc.upload_document("doc1.txt", b"FastAPI is a Python web framework.")
    svc.index_document(rec1.document_id)

    # Ingest doc 2
    rec2 = svc.upload_document("doc2.txt", b"Docker is used to containerize Python web apps.")
    svc.index_document(rec2.document_id)

    # Mock LLM citing both documents
    llm.generate.return_value = "FastAPI builds APIs [S1] while Docker containerizes them [S2]."

    response = pipeline.run(question="How do FastAPI and Docker relate?")

    assert "[S1]" in response.answer or "FastAPI" in response.answer
    assert len(response.citations) >= 1
