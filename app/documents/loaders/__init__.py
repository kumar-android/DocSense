"""app.documents.loaders package — loader registry."""

from __future__ import annotations

from pathlib import Path

from app.documents.loaders.base import DocumentLoader
from app.documents.loaders.docx import DOCXLoader
from app.documents.loaders.markdown import MarkdownLoader
from app.documents.loaders.pdf import PDFLoader
from app.documents.loaders.text import TextLoader

__all__ = [
    "DocumentLoader",
    "PDFLoader",
    "DOCXLoader",
    "TextLoader",
    "MarkdownLoader",
    "get_loader_for_extension",
]

_LOADERS: list[DocumentLoader] = [
    PDFLoader(),
    DOCXLoader(),
    TextLoader(),
    MarkdownLoader(),
]

_EXTENSION_MAP: dict[str, DocumentLoader] = {}
for _loader in _LOADERS:
    for _ext in _loader.supported_extensions:
        _EXTENSION_MAP[_ext] = _loader


def get_loader_for_extension(extension: str) -> DocumentLoader:
    """
    Return the appropriate loader for *extension* (e.g. '.pdf').

    Raises:
        ValueError: If no loader is registered for the extension.
    """
    loader = _EXTENSION_MAP.get(extension.lower())
    if loader is None:
        supported = sorted(_EXTENSION_MAP.keys())
        raise ValueError(
            f"No loader for extension '{extension}'. "
            f"Supported: {supported}"
        )
    return loader
