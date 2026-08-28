"""
Semantic retriever.

Wraps the ChromaDB vector store and embedding model to provide
a clean retrieve(query, ...) interface for the RAG pipeline.
"""

from __future__ import annotations

import time
from typing import Optional

from app.core.logging import get_logger
from app.embeddings.ollama import OllamaEmbeddingProvider
from app.vectorstore.chroma import ChromaVectorStore, SearchResult

logger = get_logger(__name__)


class Retriever:
    """
    Semantic document retriever.

    Embeds the user query and searches the ChromaDB collection for the
    most semantically similar document chunks.
    """

    def __init__(
        self,
        vector_store: ChromaVectorStore,
        embedding_provider: OllamaEmbeddingProvider,
        top_k: int = 5,
    ) -> None:
        self._vs = vector_store
        self._embed = embedding_provider
        self._top_k = top_k

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_ids: Optional[list[str]] = None,
    ) -> list[SearchResult]:
        """
        Retrieve the most relevant chunks for *query*.

        Args:
            query:        Natural-language question from the user.
            top_k:        Number of results (overrides default).
            document_ids: Restrict search to these document IDs.

        Returns:
            Ordered list of SearchResult (best match first).
        """
        k = top_k or self._top_k

        t0 = time.perf_counter()
        query_vector = self._embed.embed_query(query)
        embed_ms = int((time.perf_counter() - t0) * 1000)
        logger.debug("Query embedded in %dms", embed_ms)

        # Build optional metadata filter
        where: Optional[dict] = None
        if document_ids and len(document_ids) == 1:
            where = {"document_id": document_ids[0]}
        elif document_ids and len(document_ids) > 1:
            where = {"document_id": {"$in": document_ids}}

        t1 = time.perf_counter()
        results = self._vs.search(query_vector, top_k=k, where=where)
        search_ms = int((time.perf_counter() - t1) * 1000)

        logger.info(
            "Retrieved %d chunks for query (embed=%dms, search=%dms)",
            len(results),
            embed_ms,
            search_ms,
            extra={"query": query[:80], "latency_ms": embed_ms + search_ms},
        )
        return results
