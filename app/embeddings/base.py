"""
Embedding provider abstraction.
Separates the embedding concern from the generation LLM.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol for text embedding providers."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """
        Return embedding vectors for a list of text strings.

        Args:
            texts: Non-empty list of strings to embed.

        Returns:
            List of float vectors, one per input text.
        """
        ...

    def embed_query(self, text: str) -> list[float]:
        """
        Return an embedding vector for a single query string.

        Query embeddings may differ from document embeddings in some
        models.  Falls back to embed([text])[0] by default.
        """
        ...

    def is_available(self) -> bool:
        """Return True if the embedding endpoint is reachable."""
        ...

    @property
    def model_name(self) -> str:
        """Return the embedding model identifier."""
        ...

    @property
    def embedding_dimension(self) -> int:
        """Return the vector dimensionality, or 0 if unknown."""
        ...
