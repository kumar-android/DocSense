"""
ChromaDB vector store wrapper.

Responsibilities:
- Create/open a persistent ChromaDB collection.
- Add chunks with text and metadata.
- Run similarity searches.
- Delete chunks by document_id.
- Return results in a consistent format.

Design decision:
- Uses ChromaDB's built-in distance function (cosine similarity).
- Stores full chunk text in ChromaDB documents.
- Stores all metadata fields as flat ChromaDB metadata dicts.
- One ChromaDB collection shared across all documents.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional

from app.core.logging import get_logger
from app.documents.chunker import Chunk

logger = get_logger(__name__)


class SearchResult:
    """A single result from a similarity search."""

    __slots__ = (
        "chunk_id",
        "text",
        "document_id",
        "document_name",
        "file_path",
        "page_number",
        "section",
        "chunk_index",
        "score",
        "metadata",
    )

    def __init__(
        self,
        chunk_id: str,
        text: str,
        document_id: str,
        document_name: str,
        file_path: str,
        page_number: Optional[int],
        section: Optional[str],
        chunk_index: int,
        score: float,
        metadata: dict,
    ) -> None:
        self.chunk_id = chunk_id
        self.text = text
        self.document_id = document_id
        self.document_name = document_name
        self.file_path = file_path
        self.page_number = page_number if page_number != -1 else None
        self.section = section if section else None
        self.chunk_index = chunk_index
        self.score = score
        self.metadata = metadata


class ChromaVectorStore:
    """
    Persistent ChromaDB vector store for DocIntel.

    Args:
        persist_directory: Filesystem path for ChromaDB data.
        collection_name:   Name of the ChromaDB collection to use.
    """

    def __init__(
        self,
        persist_directory: str | Path,
        collection_name: str = "docintel",
    ) -> None:
        self._persist_dir = str(Path(persist_directory).resolve())
        self._collection_name = collection_name
        self._client = None
        self._collection = None

    def _ensure_connected(self) -> None:
        if self._client is not None:
            return
        try:
            import chromadb
        except ImportError as exc:
            raise ImportError(
                "chromadb is required: pip install chromadb"
            ) from exc

        self._client = chromadb.PersistentClient(path=self._persist_dir)
        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "ChromaDB connected: collection='%s', path='%s'",
            self._collection_name,
            self._persist_dir,
        )

    def add_chunks(
        self,
        chunks: list[Chunk],
        embeddings: list[list[float]],
    ) -> None:
        """
        Add *chunks* and their *embeddings* to the collection.

        Chunks are identified by chunk_id; existing IDs are upserted.
        """
        self._ensure_connected()
        if not chunks:
            return

        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [c.to_chroma_metadata() for c in chunks]

        t0 = time.perf_counter()
        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.info(
            "Upserted %d chunks into ChromaDB in %dms",
            len(chunks),
            elapsed_ms,
        )

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        where: Optional[dict] = None,
    ) -> list[SearchResult]:
        """
        Search for the top-K most similar chunks.

        Args:
            query_embedding: Float vector from the embedding model.
            top_k:           Number of results to return.
            where:           Optional ChromaDB metadata filter (e.g. document_id).

        Returns:
            List of SearchResult sorted by descending similarity score.
        """
        self._ensure_connected()

        count = self._collection.count()
        if count == 0:
            logger.warning("ChromaDB collection is empty — no results.")
            return []

        actual_k = min(top_k, count)

        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": actual_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        t0 = time.perf_counter()
        result = self._collection.query(**kwargs)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.debug("ChromaDB query returned %d results in %dms", actual_k, elapsed_ms)

        search_results: list[SearchResult] = []
        ids_list = result.get("ids", [[]])[0]
        docs_list = result.get("documents", [[]])[0]
        metas_list = result.get("metadatas", [[]])[0]
        dist_list = result.get("distances", [[]])[0]

        for cid, doc_text, meta, dist in zip(
            ids_list, docs_list, metas_list, dist_list
        ):
            # ChromaDB cosine distance → similarity score (0..1)
            # distance = 1 - cosine_similarity for cosine space
            score = max(0.0, 1.0 - float(dist))
            search_results.append(
                SearchResult(
                    chunk_id=cid,
                    text=doc_text,
                    document_id=meta.get("document_id", ""),
                    document_name=meta.get("document_name", ""),
                    file_path=meta.get("file_path", ""),
                    page_number=meta.get("page_number"),
                    section=meta.get("section"),
                    chunk_index=meta.get("chunk_index", 0),
                    score=score,
                    metadata=meta,
                )
            )

        return sorted(search_results, key=lambda r: r.score, reverse=True)

    def delete_document(self, document_id: str) -> int:
        """
        Remove all chunks belonging to *document_id*.

        Returns the number of chunks deleted.
        """
        self._ensure_connected()
        try:
            existing = self._collection.get(
                where={"document_id": document_id},
                include=[],
            )
            ids = existing.get("ids", [])
            if ids:
                self._collection.delete(ids=ids)
                logger.info(
                    "Deleted %d chunks for document '%s'", len(ids), document_id
                )
            return len(ids)
        except Exception as exc:
            logger.error("Failed to delete chunks for '%s': %s", document_id, exc)
            return 0

    def document_chunk_count(self, document_id: str) -> int:
        """Return the number of chunks currently stored for *document_id*."""
        self._ensure_connected()
        try:
            result = self._collection.get(
                where={"document_id": document_id},
                include=[],
            )
            return len(result.get("ids", []))
        except Exception:
            return 0

    def total_chunk_count(self) -> int:
        """Return total number of chunks across all documents."""
        self._ensure_connected()
        return self._collection.count()

    def list_indexed_document_ids(self) -> list[str]:
        """Return distinct document IDs present in the collection."""
        self._ensure_connected()
        try:
            result = self._collection.get(include=["metadatas"])
            doc_ids: set[str] = set()
            for meta in result.get("metadatas", []):
                did = meta.get("document_id")
                if did:
                    doc_ids.add(did)
            return list(doc_ids)
        except Exception:
            return []
