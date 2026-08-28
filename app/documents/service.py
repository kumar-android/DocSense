"""
Document service: ingestion pipeline orchestration.

Responsibilities:
- Document registry (in-memory + JSON persistence)
- Upload handling (save file, compute hash, detect duplicates)
- Indexing pipeline (load → chunk → embed → store)
- Document deletion
- Status updates
"""

from __future__ import annotations

import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import (
    generate_document_id,
    safe_resolve,
    sanitize_filename,
    sha256_of_bytes,
    validate_extension,
    validate_upload_size,
)
from app.documents.chunker import DocumentChunker
from app.documents.loaders import get_loader_for_extension
from app.embeddings.ollama import OllamaEmbeddingProvider
from app.models.documents import DocumentRecord, DocumentStatus
from app.vectorstore.chroma import ChromaVectorStore

logger = get_logger(__name__)

_REGISTRY_FILE = "document_registry.json"


class DocumentService:
    """
    Manages the complete document lifecycle:
    upload → index → query → delete.
    """

    def __init__(
        self,
        settings: Settings,
        vector_store: ChromaVectorStore,
        embedding_provider: OllamaEmbeddingProvider,
    ) -> None:
        self._settings = settings
        self._vs = vector_store
        self._embed = embedding_provider
        self._chunker = DocumentChunker(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        self._docs_dir = settings.documents_path
        self._docs_dir.mkdir(parents=True, exist_ok=True)

        # Registry file lives alongside the documents directory
        self._registry_path = self._docs_dir.parent / _REGISTRY_FILE
        self._registry: dict[str, DocumentRecord] = self._load_registry()

    # ── Registry persistence ─────────────────────────────────────────────────

    def _load_registry(self) -> dict[str, DocumentRecord]:
        if not self._registry_path.exists():
            return {}
        try:
            data = json.loads(self._registry_path.read_text(encoding="utf-8"))
            return {
                doc_id: DocumentRecord(**rec)
                for doc_id, rec in data.items()
            }
        except Exception as exc:
            logger.warning("Could not load document registry: %s", exc)
            return {}

    def _save_registry(self) -> None:
        try:
            data = {
                doc_id: rec.model_dump(mode="json")
                for doc_id, rec in self._registry.items()
            }
            self._registry_path.write_text(
                json.dumps(data, indent=2, default=str),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.error("Could not save document registry: %s", exc)

    # ── Upload ────────────────────────────────────────────────────────────────

    def upload_document(
        self, filename: str, content: bytes
    ) -> DocumentRecord:
        """
        Save an uploaded file to disk and register it.

        Returns:
            DocumentRecord with status UPLOADED.

        Raises:
            SecurityError: For path traversal, bad extensions, size violations.
            ValueError:    For duplicate documents.
        """
        # 1. Security validation
        validate_upload_size(content, self._settings.max_upload_bytes)
        safe_name = sanitize_filename(filename)
        ext = validate_extension(safe_name, self._settings.allowed_extensions)

        # 2. Compute hash for deduplication
        file_hash = sha256_of_bytes(content)
        existing = self._find_by_hash(file_hash)
        if existing:
            raise ValueError(
                f"Document already indexed: '{existing.document_name}' "
                f"(id={existing.document_id}). "
                "Upload a different file or delete the existing one first."
            )

        # 3. Generate internal ID and save file
        doc_id = generate_document_id()
        dest_path = safe_resolve(self._docs_dir, f"{doc_id}_{safe_name}")
        dest_path.write_bytes(content)

        # 4. Register
        record = DocumentRecord(
            document_id=doc_id,
            document_name=safe_name,
            file_path=str(dest_path),
            file_size_bytes=len(content),
            file_hash=file_hash,
            extension=ext,
            status=DocumentStatus.UPLOADED,
        )
        self._registry[doc_id] = record
        self._save_registry()

        logger.info(
            "Document uploaded: '%s' (id=%s, size=%d bytes)",
            safe_name,
            doc_id,
            len(content),
            extra={"document_id": doc_id},
        )
        return record

    # ── Indexing ──────────────────────────────────────────────────────────────

    def index_document(self, document_id: str) -> DocumentRecord:
        """
        Run the full ingestion pipeline for one document.

        Pipeline: load → chunk → embed → store in ChromaDB.

        Updates the record status throughout.
        """
        record = self._registry.get(document_id)
        if not record:
            raise KeyError(f"Document not found: {document_id}")

        file_path = Path(record.file_path)
        if not file_path.exists():
            record.status = DocumentStatus.FAILED
            record.error_message = f"File missing on disk: {file_path}"
            self._save_registry()
            raise FileNotFoundError(record.error_message)

        logger.info(
            "Indexing document '%s' (id=%s)",
            record.document_name,
            document_id,
            extra={"document_id": document_id},
        )
        record.status = DocumentStatus.INDEXING
        self._save_registry()

        try:
            # ── Step 1: Load ─────────────────────────────────────────────────
            loader = get_loader_for_extension(record.extension)
            loaded_doc = loader.load(file_path, document_id)
            loaded_doc.document_name = record.document_name

            # ── Step 2: Chunk ────────────────────────────────────────────────
            chunks = self._chunker.chunk_document(loaded_doc)
            if not chunks:
                raise ValueError(
                    f"No chunks produced from '{record.document_name}'. "
                    "The document may be too short or contain no extractable text."
                )

            # ── Step 3: Delete old vectors (re-index case) ───────────────────
            self._vs.delete_document(document_id)

            # ── Step 4: Embed ────────────────────────────────────────────────
            texts = [c.text for c in chunks]
            embeddings = self._embed.embed(texts)

            if len(embeddings) != len(chunks):
                raise RuntimeError(
                    f"Embedding count mismatch: got {len(embeddings)}, "
                    f"expected {len(chunks)}."
                )

            # ── Step 5: Store ────────────────────────────────────────────────
            self._vs.add_chunks(chunks, embeddings)

            # ── Update record ────────────────────────────────────────────────
            record.status = DocumentStatus.INDEXED
            record.chunk_count = len(chunks)
            record.page_count = loaded_doc.page_count
            record.indexed_at = datetime.now(timezone.utc)
            record.error_message = None
            self._save_registry()

            logger.info(
                "Indexed '%s': %d chunks",
                record.document_name,
                len(chunks),
                extra={"document_id": document_id},
            )
            return record

        except Exception as exc:
            record.status = DocumentStatus.FAILED
            record.error_message = str(exc)
            self._save_registry()
            logger.error(
                "Indexing failed for '%s': %s",
                record.document_name,
                exc,
                extra={"document_id": document_id},
            )
            raise

    def index_all_pending(self) -> list[DocumentRecord]:
        """Index all documents with status UPLOADED or FAILED."""
        pending = [
            r
            for r in self._registry.values()
            if r.status in (DocumentStatus.UPLOADED, DocumentStatus.FAILED)
        ]
        results = []
        for record in pending:
            try:
                results.append(self.index_document(record.document_id))
            except Exception as exc:
                logger.error(
                    "Failed to index '%s': %s", record.document_name, exc
                )
                results.append(record)
        return results

    # ── Deletion ──────────────────────────────────────────────────────────────

    def delete_document(self, document_id: str) -> bool:
        """Remove a document from disk, ChromaDB, and the registry."""
        record = self._registry.get(document_id)
        if not record:
            return False

        # Remove vectors
        self._vs.delete_document(document_id)

        # Remove file from disk
        try:
            file_path = Path(record.file_path)
            if file_path.exists():
                file_path.unlink()
        except Exception as exc:
            logger.warning("Could not delete file '%s': %s", record.file_path, exc)

        del self._registry[document_id]
        self._save_registry()
        logger.info("Deleted document '%s' (id=%s)", record.document_name, document_id)
        return True

    # ── Accessors ─────────────────────────────────────────────────────────────

    def get_document(self, document_id: str) -> Optional[DocumentRecord]:
        return self._registry.get(document_id)

    def list_documents(self) -> list[DocumentRecord]:
        return list(self._registry.values())

    def get_document_preview(self, document_id: str, max_chars: int = 2000) -> str:
        """Return a text preview of the document (first N chars of content)."""
        record = self._registry.get(document_id)
        if not record:
            raise KeyError(f"Document not found: {document_id}")

        file_path = Path(record.file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"File not found on disk: {file_path}")

        loader = get_loader_for_extension(record.extension)
        loaded = loader.load(file_path, document_id)
        full_text = loaded.full_text
        return full_text[:max_chars] + ("..." if len(full_text) > max_chars else "")

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _find_by_hash(self, file_hash: str) -> Optional[DocumentRecord]:
        for record in self._registry.values():
            if record.file_hash == file_hash:
                return record
        return None

    def metrics(self) -> dict:
        docs = self._registry.values()
        return {
            "total_documents": len(self._registry),
            "indexed": sum(1 for d in docs if d.status == DocumentStatus.INDEXED),
            "pending": sum(1 for d in docs if d.status == DocumentStatus.UPLOADED),
            "failed": sum(1 for d in docs if d.status == DocumentStatus.FAILED),
            "total_chunks": sum(d.chunk_count for d in docs),
        }
