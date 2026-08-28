"""
Ollama LLM provider implementation.
Uses the Ollama HTTP API for local generation.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.core.logging import get_logger

logger = get_logger(__name__)


class OllamaLLMProvider:
    """
    Generate text via a local Ollama instance.

    Implements the LLMProvider protocol.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: int = 120,
        temperature: float = 0.1,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._default_temperature = temperature

    @property
    def model_name(self) -> str:
        return self._model

    def is_available(self) -> bool:
        """Ping Ollama and verify the configured model exists."""
        try:
            resp = httpx.get(f"{self._base_url}/api/tags", timeout=5)
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            # Match by prefix in case the tag format varies
            return any(
                m == self._model or m.startswith(self._model.split(":")[0])
                for m in models
            )
        except Exception as exc:
            logger.debug("Ollama availability check failed: %s", exc)
            return False

    def list_models(self) -> list[str]:
        """Return names of all locally available models."""
        try:
            resp = httpx.get(f"{self._base_url}/api/tags", timeout=5)
            resp.raise_for_status()
            return [m["name"] for m in resp.json().get("models", [])]
        except Exception:
            return []

    def generate(
        self,
        prompt: str,
        system: str = "",
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """
        Call Ollama /api/generate with the configured model.

        Returns the generated text.
        Raises RuntimeError on network or API failures.
        """
        temp = temperature if temperature is not None else self._default_temperature

        payload: dict[str, Any] = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temp},
        }
        if system:
            payload["system"] = system
        if max_tokens is not None:
            payload["options"]["num_predict"] = max_tokens

        t0 = time.perf_counter()
        try:
            resp = httpx.post(
                f"{self._base_url}/api/generate",
                json=payload,
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Cannot connect to Ollama at {self._base_url}. "
                "Is 'ollama serve' running?"
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"Ollama request timed out after {self._timeout}s. "
                "Try a smaller model or increase OLLAMA_TIMEOUT."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Ollama returned HTTP {exc.response.status_code}: "
                f"{exc.response.text[:200]}"
            ) from exc

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.info(
            "Ollama generate complete",
            extra={"model": self._model, "latency_ms": elapsed_ms},
        )

        data = resp.json()
        return data.get("response", "").strip()

    def generate_chat(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
    ) -> str:
        """
        Call Ollama /api/chat with a list of role/content messages.

        Useful for multi-turn conversation memory.
        """
        temp = temperature if temperature is not None else self._default_temperature

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temp},
        }

        try:
            resp = httpx.post(
                f"{self._base_url}/api/chat",
                json=payload,
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Cannot connect to Ollama at {self._base_url}."
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"Ollama chat request timed out after {self._timeout}s."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Ollama returned HTTP {exc.response.status_code}: "
                f"{exc.response.text[:200]}"
            ) from exc

        data = resp.json()
        message = data.get("message", {})
        return message.get("content", "").strip()
