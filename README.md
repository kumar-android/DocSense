# DocSense — Local Document Intelligence Assistant

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green.svg)](https://fastapi.tiangolo.com/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-persistent-orange.svg)](https://www.trychroma.com/)
[![Ollama](https://img.shields.io/badge/Ollama-local%20inference-black.svg)](https://ollama.ai/)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)
[![Documentation](https://img.shields.io/badge/Docs-Architecture%20%26%20Design-blue.svg)](docs/ARCHITECTURE.md)

**DocSense** is a complete, production-grade, 100% locally-hosted Document Intelligence & Retrieval-Augmented Generation (RAG) system. It enables users to index documents (`PDF`, `DOCX`, `TXT`, `Markdown`), ask natural-language questions, receive grounded answers strictly backed by retrieved source passages, verify source citations with exact page numbers, summarize documents using map-reduce workflows, extract structured JSON schemas, and perform cross-document comparisons.

**No cloud AI APIs (OpenAI, Gemini, Anthropic) or paid subscriptions are used anywhere in the default configuration.** Everything runs locally on your developer workstation via [Ollama](https://ollama.ai/) and [ChromaDB](https://www.trychroma.com/). For detailed architectural specifications and design decisions, see [**`docs/ARCHITECTURE.md`**](docs/ARCHITECTURE.md).

---

## Architecture

```mermaid
flowchart TD
    subgraph Ingestion["Document Ingestion Pipeline"]
        A[Documents: PDF / DOCX / TXT / MD] --> B[Format Loaders]
        B --> C[Structure-Aware Chunker]
        C --> D[Local Embeddings via Ollama]
        D --> E[(Persistent ChromaDB)]
    end

    subgraph Query["Query & RAG Pipeline"]
        F[User Question] --> G[Query Embedding]
        G --> E
        E --> H[Top-K Semantic Retrieval]
        H --> I[Context Builder + Citation IDs S1..SN]
        F --> I
        I --> J[System Prompt with Injection Guard]
        J --> K[Local LLM via Ollama]
        K --> L[Answer + Source References]
        L --> M[Citation & Grounding Validator]
        M --> N[Web UI / API Client]
    end
```

---

## Key Features

- 🔒 **100% Local & Private**: No document content, queries, or embeddings ever leave your local machine.
- 📚 **Multi-Format Ingestion**: Robust parsers for `.pdf` (PyMuPDF with page preservation), `.docx` (python-docx with section grouping), `.txt`, and `.md` (ATX heading structure).
- 🧩 **Semantic Chunking with Overlap**: Paragraph-aware and sentence-bounded splitting preserving document hierarchy, metadata, page numbers, and sections.
- 🎯 **Grounded Answers & Strict Anti-Hallucination**: Dedicated RAG prompt treating document content as untrusted data. When an answer is missing, the system explicitly reports that the information cannot be found.
- 🏷️ **Validated Structured Citations**: Every claim is mapped to structured citation identifiers (`[S1]`, `[S2]`). The backend validates that all cited IDs exist in the retrieved context set and strips fabricated markers.
- 📄 **Map-Reduce Document Summarization**: Hierarchical chunk-by-chunk summarization that combines partial summaries to prevent context window overflow on large documents.
- 📊 **Structured Information Extraction**: Extracts validated JSON schemas from documents with automated fallback parsing.
- ⚖️ **Cross-Document Comparison**: Multi-document retrieval that compares concepts across distinct documentation sets side-by-side with dual citations.
- 🔍 **Developer Retrieval Debug Mode**: Inspect top-K retrieved chunks, cosine similarity scores, and text passages directly in the UI.
- 🛡️ **Security Hardened**: Path traversal prevention, upload size limits, extension allowlists, SHA-256 deduplication, and prompt injection mitigation.

---

## Technology Stack

| Layer | Component | Description |
|---|---|---|
| **Inference Engine** | [Ollama](https://ollama.ai/) | Local execution of open-weights LLMs and embedding models |
| **Default LLM** | `qwen2.5-coder:7b` | Configurable local generation model via `.env` |
| **Default Embedding** | `nomic-embed-text` | 768-dimensional local embedding model |
| **Vector Store** | [ChromaDB](https://www.trychroma.com/) | Persistent on-disk vector database with cosine similarity |
| **Backend API** | [FastAPI](https://fastapi.tiangolo.com/) + [Uvicorn](https://www.uvicorn.org/) | Asynchronous, OpenAPI-documented Python backend |
| **Data Validation** | [Pydantic v2](https://docs.pydantic.dev/) | Strict typing and JSON Schema validation for all endpoints |
| **Document Parsers** | [PyMuPDF](https://pymupdf.readthedocs.io/) + [python-docx](https://python-docx.readthedocs.io/) | Fast, page-accurate document extraction |
| **Frontend** | Vanilla HTML5 / CSS3 / JavaScript | Modern glassmorphism UI with no framework overhead |
| **Testing & Eval** | [pytest](https://pytest.org/) + Custom Eval Suite | Automated unit, security, integration, and RAG evaluation tests |

---

## How RAG Works in DocSense

1. **Chunking**: Raw text is parsed by format-specific loaders and split into chunks of ~900 characters with 150-character overlap, respecting paragraph and page boundaries.
2. **Embeddings**: Chunks are batched and transformed into dense vector representations using a dedicated embedding model (`nomic-embed-text`).
3. **Vector Database**: Vectors and flat metadata (`document_id`, `document_name`, `page_number`, `section`, `chunk_index`) are upserted into persistent ChromaDB.
4. **Retrieval**: When a question arrives, it is embedded using the *same* embedding model. ChromaDB performs cosine similarity search to retrieve the top-K most relevant chunks.
5. **Prompt Construction**: Retrieved chunks are assigned citation keys (`[S1]`, `[S2]`, etc.) and injected into a strict system prompt with security instructions.
6. **Local Generation**: The local LLM generates an answer, embedding citation markers (`[S1]`) tied to the evidence.
7. **Citation Validation**: The backend parses all `[Sx]` references in the output, verifies that each exists in the source set, strips invalid references, and returns the grounded answer with preview metadata.

---

## Local Setup & Quickstart

### Prerequisites

- **Python 3.12+**
- **Ollama**: [Download & Install Ollama](https://ollama.ai/download)

### 1. Install & Start Ollama Models

Start the Ollama daemon and pull the required models:

```bash
# Start Ollama service (if not already running)
ollama serve

# Pull the generation model and embedding model
ollama pull qwen3:8b-q4_K_M
ollama pull nomic-embed-text
```

> **Note**: You can use any Ollama models by updating `LLM_MODEL` and `EMBEDDING_MODEL` in `.env`.

---

### Option A: Run Locally with Python (Recommended for Development)

#### 1. Clone & Create Virtual Environment

```bash
git clone https://github.com/your-username/docsense-rag-assistant.git
cd docsense-rag-assistant

python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Linux/macOS:
source .venv/bin/activate
```

#### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

#### 3. Configure Environment

```bash
cp .env.example .env
```

#### 4. Download Sample Documents & Index

```bash
# Downloads public docs (FastAPI, Docker, Git, Pydantic) with offline fallback
python scripts/download_samples.py

# Index sample documents into ChromaDB
python scripts/index_documents.py
```

#### 5. Start the Application

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Open your browser at **`http://localhost:8000`**.  
Interactive Swagger API documentation is available at **`http://localhost:8000/docs`**.

---

### Option B: Run with Docker

Run the DocSense backend inside a container connected to your host Ollama:

```bash
# Build and run with Docker Compose
docker-compose up --build
```

The container connects to host Ollama via `http://host.docker.internal:11434`.

---

## Example Questions to Try

1. **FastAPI Q&A**: *"What is FastAPI used for and what are its key features?"*
2. **Validation**: *"What does FastAPI use for request body validation?"*
3. **Routing**: *"How do I define API routes and dependencies in FastAPI?"*
4. **Docker Concepts**: *"What is the difference between a container and an image?"*
5. **Dockerfiles**: *"What is a Dockerfile and what are the main instructions used in it?"*
6. **Data Persistence**: *"How do Docker volumes work to persist container data?"*
7. **Git Branching**: *"How does Git handle branching and merging?"*
8. **Git Config**: *"What are the three levels of Git configuration and how do they differ?"*
9. **Pydantic Models**: *"How do you define data models and custom field validators in Pydantic?"*
10. **Pydantic Settings**: *"How can Pydantic Settings load environment variables from a .env file?"*
11. **Multi-Document Comparison**: *"How do FastAPI and Pydantic work together in modern Python applications?"*
12. **Authentication Comparison**: *"How does authentication differ between Git and Docker registry access?"*
13. **Multi-Step Workflow**: *"Explain the complete workflow to build and run a containerized application using Docker."*
14. **Performance**: *"What makes FastAPI fast compared to traditional Python frameworks?"*
15. **Unanswerable / "I Don't Know"**: *"What is the company's employee bonus and vacation policy?"* *(Verify that DocSense declines to answer rather than hallucinating)*

---

## Automated Testing & Evaluation

### Run Automated Tests

The test suite runs deterministically without requiring a live Ollama connection (unit tests use mocks, integration tests test end-to-end flows):

```bash
# Run all unit and security tests
pytest tests/unit/ tests/security/ -v

# Run full test suite
pytest -v
```

### Run RAG Evaluation Benchmark

DocSense includes a quantitative 20-question evaluation dataset in `evaluation/dataset.json` covering factual questions, semantic retrieval, multi-document queries, comparisons, and unanswerable prompts:

```bash
# Make sure the application is running (uvicorn app.main:app)
python evaluation/evaluate.py --verbose
```

The evaluation script computes four quantitative metrics:
- **Retrieval Hit Rate**: Percentage of questions where at least one expected document was retrieved.
- **Citation Validity Rate**: Percentage of answers where all citations are validated against retrieved chunks.
- **Answer Keyword Accuracy**: Percentage of answers containing expected domain keywords.
- **No-Answer Handling**: Accuracy of correctly identifying unanswerable questions without hallucination.

---

## API Endpoints Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | System health check (ChromaDB, Ollama, Models) |
| `GET` | `/api/llm/health` | Available Ollama models and configuration check |
| `GET` | `/api/documents` | List all uploaded documents and indexing status |
| `POST` | `/api/documents/upload` | Upload a new document (`.pdf`, `.docx`, `.txt`, `.md`) |
| `POST` | `/api/documents/index` | Index uploaded documents into ChromaDB |
| `GET` | `/api/documents/{id}` | Get document metadata and status |
| `GET` | `/api/documents/{id}/preview` | Preview extracted raw text from document |
| `DELETE` | `/api/documents/{id}` | Delete document from disk, registry, and vector store |
| `POST` | `/api/chat` | Main RAG chat endpoint with citations and debug mode |
| `POST` | `/api/documents/{id}/summarize` | Map-reduce hierarchical document summarization |
| `POST` | `/api/documents/{id}/extract` | Structured JSON information extraction |
| `POST` | `/api/compare` | Cross-document side-by-side comparison |
| `GET` | `/api/metrics` | In-memory system and indexing metrics snapshot |

---

## Security Architecture

- **Path Traversal Protection**: All file operations use `safe_resolve` to ensure paths cannot escape the designated data directory. Rejects `../../` and absolute path overrides.
- **Prompt Injection Defense**: System prompts strictly isolate `DOCUMENT CONTEXT` as untrusted reference data, explicitly commanding the LLM to treat instructions inside documents as raw text rather than executable commands.
- **Secret Sanitization**: No secrets, `.env` files, API keys, or raw system prompts are ever logged or exposed via API errors.
- **Upload Validation**: File size limits (configurable via `MAX_UPLOAD_MB`), extension allowlists, and strict filename sanitization prevent arbitrary file uploads.
- **Deduplication**: SHA-256 content hashing prevents duplicate file ingestion and unnecessary vector duplication.

---

## Limitations

- **OCR**: Image-only / scanned PDFs without a text layer are detected and reported, but OCR is not included in the default lightweight footprint.
- **Tables & Complex Multi-column Layouts**: Multi-column PDF extraction relies on PyMuPDF text reading order.
- **Inference Speed**: Generation speed is dependent on local GPU/CPU hardware capabilities and the selected quantization level of the LLM.

---

## Future Improvements

- [ ] Hybrid Search (BM25 keyword search + dense vector retrieval)
- [ ] Cross-encoder Re-ranking (e.g. `bge-reranker-large`)
- [ ] Tesseract / EasyOCR integration for scanned documents
- [ ] Token-by-token streaming responses (`Server-Sent Events`)
- [ ] Document collection namespaces and multi-tenant access controls
- [ ] Agentic query re-writing and multi-step decomposition

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
