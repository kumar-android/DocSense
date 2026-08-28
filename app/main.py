"""
DocSense — FastAPI application entry point.

Startup sequence:
1. Configure logging
2. Create data directories
3. Connect to ChromaDB
4. Initialise embedding and LLM providers
5. Build document service and RAG pipeline
6. Mount static frontend
7. Register API routers
8. Print startup summary
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import chat, compare, documents, health
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.documents.service import DocumentService
from app.embeddings.ollama import OllamaEmbeddingProvider
from app.llm.ollama import OllamaLLMProvider
from app.models.responses import ErrorResponse
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import Retriever
from app.vectorstore.chroma import ChromaVectorStore
from app.workflows.compare import CompareWorkflow
from app.workflows.extract import ExtractWorkflow
from app.workflows.summarize import SummarizeWorkflow

# ── Setup ─────────────────────────────────────────────────────────────────────
settings = get_settings()
setup_logging(settings.log_level)
logger = get_logger(__name__)

# Directory constants
BASE_DIR = Path(__file__).parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BASE_DIR / "data"


def _print_startup_summary(settings, llm_ok: bool, embed_ok: bool) -> None:
    ok = "✓"
    fail = "✗"

    def _sym(cond: bool) -> str:
        return ok if cond else fail

    print("\n" + "=" * 55)
    print(f"  {settings.app_name} — Local Document Intelligence Assistant")
    print("=" * 55)
    print(f"  {ok} Python")
    print(f"  {ok} Storage       → {DATA_DIR}")
    print(f"  {ok} ChromaDB      → {settings.chroma_path}")
    print(f"  {_sym(llm_ok)} LLM            {settings.llm_model}")
    if not llm_ok:
        print(f"       ↳ Run: ollama pull {settings.llm_model}")
    print(f"  {_sym(embed_ok)} Embeddings     {settings.embedding_model}")
    if not embed_ok:
        print(f"       ↳ Run: ollama pull {settings.embedding_model}")
    print(f"  {ok} API ready")
    print()
    print(f"  Open: http://{settings.host}:{settings.port}")
    print(f"  Docs: http://{settings.host}:{settings.port}/docs")
    print("=" * 55 + "\n")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — create and attach all shared state."""
    logger.info("DocSense starting up...")

    # ── Create data directories ───────────────────────────────────────────────
    for subdir in ["documents", "sample_documents", "chroma"]:
        (DATA_DIR / subdir).mkdir(parents=True, exist_ok=True)

    # ── ChromaDB ──────────────────────────────────────────────────────────────
    vector_store = ChromaVectorStore(
        persist_directory=settings.chroma_path_resolved,
        collection_name=settings.chroma_collection,
    )
    # Trigger connection/creation on startup
    try:
        _ = vector_store.total_chunk_count()
    except Exception as exc:
        logger.error("ChromaDB startup failed: %s", exc)

    # ── AI providers ──────────────────────────────────────────────────────────
    llm = OllamaLLMProvider(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        timeout=settings.ollama_timeout,
        temperature=settings.llm_temperature,
    )
    embedding_provider = OllamaEmbeddingProvider(
        base_url=settings.ollama_base_url,
        model=settings.embedding_model,
        timeout=settings.ollama_timeout,
    )

    llm_ok = llm.is_available()
    embed_ok = embedding_provider.is_available()

    # ── Document service ──────────────────────────────────────────────────────
    document_service = DocumentService(
        settings=settings,
        vector_store=vector_store,
        embedding_provider=embedding_provider,
    )

    # ── RAG pipeline ──────────────────────────────────────────────────────────
    retriever = Retriever(
        vector_store=vector_store,
        embedding_provider=embedding_provider,
        top_k=settings.top_k,
    )
    rag_pipeline = RAGPipeline(
        retriever=retriever,
        llm=llm,
        top_k=settings.top_k,
        max_context_chunks=settings.max_context_chunks,
        temperature=settings.llm_temperature,
    )

    # ── Workflows ─────────────────────────────────────────────────────────────
    summarize_workflow = SummarizeWorkflow(
        document_service=document_service,
        llm=llm,
    )
    extract_workflow = ExtractWorkflow(
        document_service=document_service,
        retriever=retriever,
        llm=llm,
        top_k=settings.top_k,
    )
    compare_workflow = CompareWorkflow(
        document_service=document_service,
        retriever=retriever,
        llm=llm,
    )

    # ── Attach to app state ───────────────────────────────────────────────────
    app.state.settings = settings
    app.state.vector_store = vector_store
    app.state.llm = llm
    app.state.embedding_provider = embedding_provider
    app.state.document_service = document_service
    app.state.retriever = retriever
    app.state.rag_pipeline = rag_pipeline
    app.state.summarize_workflow = summarize_workflow
    app.state.extract_workflow = extract_workflow
    app.state.compare_workflow = compare_workflow

    _print_startup_summary(settings, llm_ok, embed_ok)

    yield

    logger.info("DocSense shutting down.")


# ── Create FastAPI app ────────────────────────────────────────────────────────

app = FastAPI(
    title="DocSense — Local Document Intelligence Assistant",
    description=(
        "RAG-powered document Q&A using local Ollama LLM and ChromaDB. "
        "No cloud APIs required."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow the frontend served from the same origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routers ───────────────────────────────────────────────────────────────
app.include_router(health.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(compare.router)

# ── Static frontend ───────────────────────────────────────────────────────────
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_frontend():
        return FileResponse(str(FRONTEND_DIR / "index.html"))


# ── Global exception handler ──────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "message": "An unexpected error occurred."},
    )


# ── Metrics endpoint ──────────────────────────────────────────────────────────
@app.get("/api/metrics", tags=["metrics"], summary="Basic metrics snapshot")
async def metrics(request: Request) -> dict:
    """Return lightweight in-memory metrics."""
    svc = request.app.state.document_service
    vs = request.app.state.vector_store
    doc_metrics = svc.metrics()
    doc_metrics["total_chunks_in_vectorstore"] = vs.total_chunk_count()
    return doc_metrics
