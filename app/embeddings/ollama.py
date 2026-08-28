"""
Ollama embedding provider.

Uses Ollama's /api/embed endpoint to generate dense vector embeddings
for document chunks and user queries.

Design decision:
- Batched embedding via /api/embed (supports multiple inputs at once)
- Separate from the generation model (nomic-embed-text vs qwen3)
- Dimension cached after first call to avoid repeated probing
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.core.logging import get_logger

logger = get_logger(__name__)


class OllamaEmbeddingProvider:
    """
    Generate text embeddings via a local Ollama instance.

    Implements the EmbeddingProvider protocol.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: int = 120,
        batch_size: int = 32,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._batch_size = batch_size
        self._dim: int = 0  # discovered on first embed call

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def embedding_dimension(self) -> int:
        return self._dim

    def is_available(self) -> bool:
        """Verify Ollama is reachable and the embedding model exists."""
        try:
            resp = httpx.get(f"{self._base_url}/api/tags", timeout=5)
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            base = self._model.split(":")[0]
            return any(m == self._model or m.startswith(base) for m in models)
        except Exception as exc:
            logger.debug("Embedding availability check failed: %s", exc)
            return False

    def embed(self, texts: list[str]) -> list[list[float]]:
        """
        Embed a list of texts in batches.

        Returns one float vector per input text.
        """
        if not texts:
            return []

        all_vectors: list[list[float]] = []
        t0 = time.perf_counter()

        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            vectors = self._embed_batch(batch)
            all_vectors.extend(vectors)

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.debug(
            "Embedded %d texts in %dms (model=%s)",
            len(texts),
            elapsed_ms,
            self._model,
        )

        if all_vectors and self._dim == 0:
            self._dim = len(all_vectors[0])

        return all_vectors

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        vectors = self.embed([text])
        if not vectors:
            raise RuntimeError("Embedding returned empty result.")
        return vectors[0]

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Call Ollama /api/embed for one batch."""
        payload: dict[str, Any] = {
            "model": self._model,
            "input": texts,
        }

        try:
            resp = httpx.post(
                f"{self._base_url}/api/embed",
                json=payload,
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Cannot connect to Ollama at {self._base_url} for embeddings. "
                "Is 'ollama serve' running?"
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"Ollama embedding request timed out after {self._timeout}s."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Ollama embed returned HTTP {exc.response.status_code}: "
                f"{exc.response.text[:200]}"
            ) from exc

        data = resp.json()
        # Ollama returns {"embeddings": [[...], [...], ...]}
        embeddings = data.get("embeddings", [])
        if not embeddings:
            raise RuntimeError(
                f"Ollama returned empty embeddings for model '{self._model}'. "
                f"Is the model installed? Run: ollama pull {self._model}"
            )
        return embeddings
