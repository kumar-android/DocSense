"""
LLM provider abstraction.
All generation logic depends on LLMProvider, not directly on Ollama.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """Protocol for language model providers."""

    def generate(
        self,
        prompt: str,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> str:
        """
        Generate a completion for *prompt*.

        Args:
            prompt:      The user/combined prompt text.
            system:      Optional system message.
            temperature: Sampling temperature.
            max_tokens:  Maximum tokens to generate (provider-dependent).

        Returns:
            The generated text string.
        """
        ...

    def is_available(self) -> bool:
        """Return True if the provider endpoint is reachable."""
        ...

    @property
    def model_name(self) -> str:
        """Return the model identifier string."""
        ...
