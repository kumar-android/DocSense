"""
Base document loader interface.
Every format-specific loader must implement DocumentLoader.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class PageContent:
    """Text and metadata for a single page or logical section."""

    text: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    metadata: dict = field(default_factory=dict)


@dataclass
class LoadedDocument:
    """Result of parsing a file through a DocumentLoader."""

    document_id: str
    document_name: str
    file_path: str
    pages: list[PageContent] = field(default_factory=list)
    page_count: Optional[int] = None
    title: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    @property
    def full_text(self) -> str:
        """Concatenate all page texts with newline separators."""
        return "\n\n".join(p.text for p in self.pages if p.text.strip())

    def is_empty(self) -> bool:
        return not self.full_text.strip()


class DocumentLoader(ABC):
    """Abstract base class for all document format loaders."""

    @abstractmethod
    def load(self, file_path: Path, document_id: str) -> LoadedDocument:
        """
        Parse *file_path* and return a LoadedDocument.

        Raises:
            ValueError: If the file is empty or unparseable.
            FileNotFoundError: If *file_path* does not exist.
        """

    @property
    @abstractmethod
    def supported_extensions(self) -> set[str]:
        """Return lower-case extensions this loader handles, e.g. {'.pdf'}."""
