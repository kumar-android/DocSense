#!/usr/bin/env python3
"""
Index all documents found in data/sample_documents/ into the vector store.

Usage:
    python scripts/index_documents.py
    python scripts/index_documents.py --dir data/documents
"""

from __future__ import annotations

import sys
import argparse
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.documents.service import DocumentService
from app.embeddings.ollama import OllamaEmbeddingProvider
from app.vectorstore.chroma import ChromaVectorStore


def main(docs_dir: Path) -> None:
    settings = get_settings()
    setup_logging(settings.log_level)

    print(f"DocSense — Document Indexer")
    print(f"Source directory: {docs_dir}")
    print(f"Embedding model:  {settings.embedding_model}")
    print(f"LLM model:        {settings.llm_model}")
    print()

    # Check embedding model availability
    embed = OllamaEmbeddingProvider(
        base_url=settings.ollama_base_url,
        model=settings.embedding_model,
        timeout=settings.ollama_timeout,
    )
    if not embed.is_available():
        print(f"ERROR: Embedding model '{settings.embedding_model}' is not available.")
        print(f"Run: ollama pull {settings.embedding_model}")
        sys.exit(1)

    vs = ChromaVectorStore(
        persist_directory=settings.chroma_path_resolved,
        collection_name=settings.chroma_collection,
    )

    svc = DocumentService(
        settings=settings,
        vector_store=vs,
        embedding_provider=embed,
    )

    # Find files to index
    supported = settings.allowed_extensions
    files = [
        f for f in docs_dir.iterdir()
        if f.is_file() and f.suffix.lower() in supported
    ]

    if not files:
        print(f"No supported documents found in {docs_dir}")
        print(f"Supported extensions: {sorted(supported)}")
        return

    print(f"Found {len(files)} document(s) to index:\n")

    for f in files:
        print(f"→ {f.name}")
        # Upload (registers the document)
        try:
            content = f.read_bytes()
            record = svc.upload_document(f.name, content)
            print(f"  Uploaded: {record.document_id}")
        except ValueError as exc:
            if "already indexed" in str(exc).lower():
                print(f"  ↷ Already registered — re-indexing...")
                # Find existing record
                existing = next(
                    (r for r in svc.list_documents() if r.document_name == f.name),
                    None,
                )
                if existing:
                    record = existing
                else:
                    print(f"  ✗ Skip: {exc}")
                    continue
            else:
                print(f"  ✗ Upload failed: {exc}")
                continue
        except Exception as exc:
            print(f"  ✗ Upload failed: {exc}")
            continue

        # Index
        try:
            record = svc.index_document(record.document_id)
            print(f"  ✓ Indexed: {record.chunk_count} chunks")
        except Exception as exc:
            print(f"  ✗ Indexing failed: {exc}")

        print()

    metrics = svc.metrics()
    print("=" * 50)
    print(f"Total indexed: {metrics['indexed']} documents")
    print(f"Total chunks:  {metrics['total_chunks']}")
    print(f"\nYou can now start the application and ask questions!")
    print(f"  python -m uvicorn app.main:app --reload")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Index documents into DocSense")
    parser.add_argument(
        "--dir",
        default="data/sample_documents",
        help="Directory containing documents to index (default: data/sample_documents)",
    )
    args = parser.parse_args()
    docs_dir = Path(args.dir)
    if not docs_dir.exists():
        print(f"Directory not found: {docs_dir}")
        print("Run: python scripts/download_samples.py first")
        sys.exit(1)
    main(docs_dir)
