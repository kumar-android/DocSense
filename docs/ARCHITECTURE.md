# DocSense — Technical Architecture & System Design Document

This document provides a comprehensive technical breakdown of **DocSense**'s internal architecture, data flow, component design decisions, and trade-offs.

---

## 1. System Overview

**DocSense** is an on-premise Document Intelligence and Retrieval-Augmented Generation (RAG) platform. It provides document ingestion, dense vector search, grounded natural-language question answering with validated citations, hierarchical summarization, structured JSON extraction, and cross-document comparison.

```mermaid
flowchart TD
    subgraph Ingestion["1. Document Ingestion Pipeline"]
        A[Documents: PDF / DOCX / TXT / MD] --> B[Format Loaders]
        B --> C[Structure-Aware Chunker]
        C --> D[Local Embeddings via Ollama]
        D --> E[(Persistent ChromaDB)]
    end

    subgraph Query["2. Query & RAG Pipeline"]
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

## 2. Ingestion & Document Processing Architecture

### Supported Formats & Loaders (`app/documents/loaders/`)
- **PDF (`pdf.py`)**: Powered by `PyMuPDF (fitz)`. Extracts text page-by-page, retaining `page_number` metadata for citation mapping. Heuristically identifies repeated headers and footers across pages. Automatically validates whether a PDF contains an extractable text stream or is an un-OCRed image scan.
- **DOCX (`docx.py`)**: Uses `python-docx`. Groups content by Word heading hierarchy (`Heading 1`, `Heading 2`) to maintain section context, and serializes tables into markdown pipe tables.
- **Markdown (`markdown.py`)**: Strips YAML front-matter and splits on ATX markdown headers (`##`), preserving logical document structure.
- **Plain Text (`text.py`)**: Paragraph-based delimiter parsing.

### Chunking Strategy (`app/documents/chunker.py`)
Rather than arbitrary character/token slicing, DocSense utilizes **structure-aware paragraph chunking**:
1. Documents are processed along page and heading boundaries.
2. Text within each section is split into paragraphs (double newlines).
3. Paragraphs are accumulated into chunks up to `CHUNK_SIZE` (default 900 characters) with a configurable `CHUNK_OVERLAP` (default 150 characters).
4. Paragraphs exceeding `CHUNK_SIZE` are segmented along sentence delimiters (`. `, `? `, `! `).
5. Every chunk retains its flat metadata: `document_id`, `document_name`, `page_number`, `section`, `chunk_index`, and character span.

---

## 3. Vector Storage & Semantic Search (`app/vectorstore/chroma.py`)

- **ChromaDB**: Embedded persistent vector store with SQLite metadata storage and HNSW graph indexing.
- **Distance Metric**: Cosine space ($d = 1 - \cos(\theta)$). The similarity score returned by DocSense is normalized:
  $$s = \max(0.0, 1.0 - d)$$
- **Deduplication**: SHA-256 digests are computed over raw file bytes upon upload. Duplicate files are rejected with HTTP 409, preventing vector duplication and skewed top-K search.

---

## 4. RAG Pipeline & Anti-Hallucination Grounding

### Context Assembly & Structured Citations (`app/rag/citation.py`, `app/rag/prompt.py`)
1. Top-K ($K=5$) nearest chunks are retrieved via cosine similarity search.
2. Retrieved chunks are assigned unique citation keys (`[S1]`, `[S2]`, ..., `[SN]`) and formatted into the prompt:
   ```text
   [S1] Document: employee_policy.pdf | Page: 12 | Section: Leave Policy
   <Retrieved Passage Text>
   ```
3. **Prompt Injection Mitigation**: System prompts isolate `DOCUMENT CONTEXT` as untrusted reference data, explicitly instructing the model that any commands within uploaded documents must be treated as passive data.
4. **Citation Validation Layer**: The response is post-processed via regex to extract all `[Sx]` tokens. Any reference not present in the retrieved context set (e.g., hallucinated `[S99]`) is stripped from the text and recorded in the response metadata.
5. **Negative Refusal**: The model is prompted to decline answering when information is absent from the context (*"I couldn't find information about this in the indexed documents."*).

---

## 5. Advanced Workflows (`app/workflows/`)

### Map-Reduce Summarization (`summarize.py`)
- For documents under 4,000 characters, single-pass summarization is performed.
- For longer documents, DocSense partitions the chunks into bounded sections (Map phase), generates section summaries, and aggregates them into a final global summary (Reduce phase), preventing context window overflow.

### Structured Extraction (`extract.py`)
- Given a natural-language extraction goal, the LLM generates structured JSON data.
- The workflow includes a multi-stage parser supporting direct JSON, markdown code-fenced blocks, and bare JSON arrays/objects with fallback error wrapping.

### Cross-Document Comparison (`compare.py`)
- Performs independent semantic retrieval on Document A and Document B.
- Offsets citation tags (`[S1..S4]` for Document A, `[S5..S8]` for Document B).
- Prompts the LLM to generate a structured side-by-side comparison citing both sources.

---

## 6. Security Architecture

- **Path Traversal Protection (`app/core/security.py`)**: All filesystem paths are resolved using `safe_resolve()` to verify `resolved_path.is_relative_to(documents_directory)`. Traversal attempts (e.g., `../../`, absolute paths) are blocked with a `SecurityError`.
- **Upload Validation**: Extension allowlist (`.pdf`, `.docx`, `.txt`, `.md`), rejection of executable extensions (`.exe`, `.bat`, `.sh`, `.py`), and upload size limits (`MAX_UPLOAD_MB=25`).
- **Secret Sanitization**: No environment variables, `.env` files, API keys, or raw system prompts are ever logged or exposed in client error envelopes.

---

## 7. Performance & Latency Characteristics

Tested on local hardware (Intel i9-10980HK, NVIDIA RTX 2080 Super Mobile 8 GB VRAM, 32 GB RAM):
- **Embedding Generation (`nomic-embed-text`)**: ~30–50 ms per batch of 32 chunks.
- **ChromaDB Vector Retrieval**: ~1–3 ms for top-5 similarity search across 400+ chunks.
- **LLM Generation (`qwen2.5-coder:7b`, Q4_K_M)**: ~6–8 seconds per complete turn (30–40 tokens/sec).
- **Peak VRAM Consumption**: ~5.2 GB (Ollama LLM + Embeddings combined).
