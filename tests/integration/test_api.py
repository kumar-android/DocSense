"""
Integration tests for FastAPI endpoints using TestClient.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.documents import DocumentStatus


@pytest.fixture
def client(tmp_dir: Path, mock_llm, mock_embedding_provider):
    """Test client with mocked backend dependencies attached to app state."""
    from app.core.config import Settings
    from app.documents.service import DocumentService
    from app.rag.pipeline import RAGPipeline
    from app.rag.retriever import Retriever
    from app.vectorstore.chroma import ChromaVectorStore
    from app.workflows.compare import CompareWorkflow
    from app.workflows.extract import ExtractWorkflow
    from app.workflows.summarize import SummarizeWorkflow

    settings = Settings(
        app_name="DocIntel-Test",
        chroma_path=str(tmp_dir / "chroma"),
        documents_dir=str(tmp_dir / "documents"),
        llm_model="test-llm",
        embedding_model="test-embed",
    )
    settings.documents_path.mkdir(parents=True, exist_ok=True)

    vs = ChromaVectorStore(
        persist_directory=settings.chroma_path_resolved,
        collection_name="test_col",
    )
    svc = DocumentService(settings, vs, mock_embedding_provider)
    retriever = Retriever(vs, mock_embedding_provider, top_k=3)
    pipeline = RAGPipeline(retriever, mock_llm, top_k=3)
    summarize_wf = SummarizeWorkflow(svc, mock_llm)
    extract_wf = ExtractWorkflow(svc, retriever, mock_llm)
    compare_wf = CompareWorkflow(svc, retriever, mock_llm)

    with TestClient(app) as test_client:
        app.state.settings = settings
        app.state.vector_store = vs
        app.state.llm = mock_llm
        app.state.embedding_provider = mock_embedding_provider
        app.state.document_service = svc
        app.state.retriever = retriever
        app.state.rag_pipeline = pipeline
        app.state.summarize_workflow = summarize_wf
        app.state.extract_workflow = extract_wf
        app.state.compare_workflow = compare_wf
        yield test_client


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("ok", "degraded")
    assert "components" in data
    assert "chromadb" in data["components"]


def test_llm_health_endpoint(client: TestClient):
    response = client.get("/api/llm/health")
    assert response.status_code == 200
    data = response.json()
    assert "ollama_reachable" in data


def test_document_lifecycle(client: TestClient):
    # 1. Upload
    file_content = b"This is a test document about FastAPI and Pydantic.\n\nIt explains APIs."
    response = client.post(
        "/api/documents/upload",
        files={"file": ("test_doc.txt", file_content, "text/plain")},
    )
    assert response.status_code == 201
    doc_info = response.json()
    doc_id = doc_info["document_id"]
    assert doc_info["document_name"] == "test_doc.txt"

    # 2. List
    list_resp = client.get("/api/documents")
    assert list_resp.status_code == 200
    docs = list_resp.json()["documents"]
    assert any(d["document_id"] == doc_id for d in docs)

    # 3. Get single
    get_resp = client.get(f"/api/documents/{doc_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["document_id"] == doc_id

    # 4. Preview
    preview_resp = client.get(f"/api/documents/{doc_id}/preview")
    assert preview_resp.status_code == 200
    assert "FastAPI" in preview_resp.json()["preview"]

    # 5. Index
    index_resp = client.post(
        "/api/documents/index",
        json={"document_ids": [doc_id]},
    )
    assert index_resp.status_code == 200
    statuses = index_resp.json()
    assert len(statuses) == 1
    assert statuses[0]["status"] == DocumentStatus.INDEXED
    assert statuses[0]["chunk_count"] > 0

    # 6. Delete
    del_resp = client.delete(f"/api/documents/{doc_id}")
    assert del_resp.status_code == 200


def test_duplicate_upload_rejected(client: TestClient):
    file_content = b"Exact same unique content string 12345."
    resp1 = client.post(
        "/api/documents/upload",
        files={"file": ("file1.txt", file_content, "text/plain")},
    )
    assert resp1.status_code == 201

    # Second upload of same content
    resp2 = client.post(
        "/api/documents/upload",
        files={"file": ("file2.txt", file_content, "text/plain")},
    )
    assert resp2.status_code == 409
    assert "already indexed" in resp2.json()["detail"].lower()


def test_chat_endpoint(client: TestClient):
    # Upload and index a document first
    file_content = b"FastAPI uses Pydantic for data validation.\n\nFastAPI is fast."
    upload_resp = client.post(
        "/api/documents/upload",
        files={"file": ("fastapi.txt", file_content, "text/plain")},
    )
    doc_id = upload_resp.json()["document_id"]
    client.post("/api/documents/index", json={"document_ids": [doc_id]})

    # Send chat query
    chat_resp = client.post(
        "/api/chat",
        json={"question": "What does FastAPI use for validation?", "debug": True},
    )
    assert chat_resp.status_code == 200
    data = chat_resp.json()
    assert "answer" in data
    assert "citations" in data
    assert "metadata" in data
