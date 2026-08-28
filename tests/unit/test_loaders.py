"""
Unit tests for document loaders.
No Ollama required.
"""

from __future__ import annotations

from pathlib import Path
import pytest

from app.documents.loaders.text import TextLoader
from app.documents.loaders.markdown import MarkdownLoader
from app.documents.loaders.base import LoadedDocument


class TestTextLoader:
    loader = TextLoader()

    def test_supported_extensions(self):
        assert ".txt" in self.loader.supported_extensions

    def test_load_simple_text(self, tmp_dir: Path):
        path = tmp_dir / "sample.txt"
        path.write_text("First paragraph.\n\nSecond paragraph.\n\nThird.", encoding="utf-8")
        doc = self.loader.load(path, "doc-001")

        assert isinstance(doc, LoadedDocument)
        assert doc.document_id == "doc-001"
        assert doc.document_name == "sample.txt"
        assert len(doc.pages) == 3
        assert "First paragraph" in doc.pages[0].text

    def test_empty_file_raises(self, tmp_dir: Path):
        path = tmp_dir / "empty.txt"
        path.write_text("", encoding="utf-8")
        with pytest.raises(ValueError, match="empty"):
            self.loader.load(path, "doc-002")

    def test_whitespace_only_raises(self, tmp_dir: Path):
        path = tmp_dir / "whitespace.txt"
        path.write_text("   \n\n   ", encoding="utf-8")
        with pytest.raises(ValueError):
            self.loader.load(path, "doc-003")

    def test_file_not_found_raises(self, tmp_dir: Path):
        path = tmp_dir / "nonexistent.txt"
        with pytest.raises(FileNotFoundError):
            self.loader.load(path, "doc-004")

    def test_full_text_property(self, tmp_dir: Path):
        path = tmp_dir / "multi.txt"
        path.write_text("Para A.\n\nPara B.", encoding="utf-8")
        doc = self.loader.load(path, "doc-005")
        assert "Para A" in doc.full_text
        assert "Para B" in doc.full_text

    def test_metadata_preserved(self, tmp_dir: Path):
        path = tmp_dir / "meta.txt"
        path.write_text("Some text here.", encoding="utf-8")
        doc = self.loader.load(path, "doc-006")
        assert doc.file_path == str(path)
        assert doc.metadata.get("source") == "txt"


class TestMarkdownLoader:
    loader = MarkdownLoader()

    def test_supported_extensions(self):
        assert ".md" in self.loader.supported_extensions

    def test_load_with_headings(self, tmp_dir: Path):
        path = tmp_dir / "test.md"
        path.write_text(
            "# Introduction\n\nSome intro text.\n\n"
            "## Installation\n\nInstall with pip.\n\n"
            "## Usage\n\nUse it like this.",
            encoding="utf-8",
        )
        doc = self.loader.load(path, "doc-md-001")
        assert len(doc.pages) >= 2
        sections = [p.section for p in doc.pages]
        assert "Installation" in sections or "Introduction" in sections

    def test_front_matter_stripped(self, tmp_dir: Path):
        path = tmp_dir / "front.md"
        path.write_text(
            "---\ntitle: My Doc\nauthor: Test\n---\n\nActual content here.",
            encoding="utf-8",
        )
        doc = self.loader.load(path, "doc-md-002")
        assert "title: My Doc" not in doc.full_text
        assert "Actual content" in doc.full_text

    def test_empty_markdown_raises(self, tmp_dir: Path):
        path = tmp_dir / "empty.md"
        path.write_text("", encoding="utf-8")
        with pytest.raises(ValueError):
            self.loader.load(path, "doc-md-003")

    def test_title_extracted_from_h1(self, tmp_dir: Path):
        path = tmp_dir / "titled.md"
        path.write_text("# My Great Title\n\nSome content.", encoding="utf-8")
        doc = self.loader.load(path, "doc-md-004")
        assert doc.title == "My Great Title" or doc.title == "titled.md"


class TestDOCXLoader:
    def test_load_docx(self, sample_docx_path: Path):
        from app.documents.loaders.docx import DOCXLoader
        loader = DOCXLoader()
        doc = loader.load(sample_docx_path, "docx-001")
        assert isinstance(doc, LoadedDocument)
        assert len(doc.pages) > 0
        assert "Docker" in doc.full_text or "test" in doc.full_text.lower()

    def test_supported_extensions(self):
        from app.documents.loaders.docx import DOCXLoader
        loader = DOCXLoader()
        assert ".docx" in loader.supported_extensions


class TestPDFLoader:
    def test_supported_extensions(self):
        from app.documents.loaders.pdf import PDFLoader
        loader = PDFLoader()
        assert ".pdf" in loader.supported_extensions

    def test_file_not_found(self, tmp_dir: Path):
        from app.documents.loaders.pdf import PDFLoader
        loader = PDFLoader()
        with pytest.raises(FileNotFoundError):
            loader.load(tmp_dir / "missing.pdf", "pdf-001")
