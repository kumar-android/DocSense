"""
Unit tests for core security functions.
"""

from __future__ import annotations

from pathlib import Path
import pytest

from app.core.security import (
    SecurityError,
    generate_document_id,
    safe_resolve,
    sanitize_filename,
    sha256_of_bytes,
    validate_extension,
    validate_upload_size,
)


class TestSanitizeFilename:
    def test_basic_clean_name(self):
        assert sanitize_filename("my_document.pdf") == "my_document.pdf"

    def test_strips_path_components(self):
        assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
        assert sanitize_filename("C:\\Windows\\System32\\calc.exe.pdf") == "calc.exe.pdf"

    def test_replaces_unsafe_characters(self):
        assert sanitize_filename("doc<1>:test?.pdf") == "doc_1_test_.pdf"

    def test_empty_filename_raises(self):
        with pytest.raises(SecurityError):
            sanitize_filename("")

    def test_spaces_and_hyphens_preserved(self):
        assert sanitize_filename("My Special-Doc 2024.pdf") == "My Special-Doc 2024.pdf"


class TestValidateExtension:
    allowed = {".pdf", ".txt", ".md", ".docx"}

    def test_allowed_extensions_pass(self):
        for ext in [".pdf", ".txt", ".md", ".docx"]:
            assert validate_extension(f"doc{ext}", self.allowed) == ext

    def test_disallowed_extension_raises(self):
        with pytest.raises(SecurityError, match="not in the allowed list"):
            validate_extension("data.csv", self.allowed)

    def test_executable_extension_rejected(self):
        with pytest.raises(SecurityError, match="Executable-type"):
            validate_extension("malware.exe", self.allowed)
        with pytest.raises(SecurityError, match="Executable-type"):
            validate_extension("run.bat", self.allowed)
        with pytest.raises(SecurityError, match="Executable-type"):
            validate_extension("hack.sh", self.allowed)


class TestSafeResolve:
    def test_safe_path_resolves(self, tmp_dir: Path):
        base = tmp_dir / "safe_dir"
        base.mkdir()
        resolved = safe_resolve(base, "file.txt")
        assert resolved == (base / "file.txt").resolve()

    def test_traversal_attempt_raises(self, tmp_dir: Path):
        base = tmp_dir / "safe_dir"
        base.mkdir()
        with pytest.raises(SecurityError, match="outside the permitted directory"):
            safe_resolve(base, "../secret.txt")

    def test_absolute_path_escape_raises(self, tmp_dir: Path):
        base = tmp_dir / "safe_dir"
        base.mkdir()
        with pytest.raises(SecurityError, match="outside the permitted directory"):
            safe_resolve(base, "/etc/shadow")


class TestValidateUploadSize:
    def test_within_limit_passes(self):
        validate_upload_size(b"small data", 1024)

    def test_exceeding_limit_raises(self):
        with pytest.raises(SecurityError, match="exceeds"):
            validate_upload_size(b"x" * 2000, 1024)


class TestSha256:
    def test_deterministic_hash(self):
        h1 = sha256_of_bytes(b"hello world")
        h2 = sha256_of_bytes(b"hello world")
        assert h1 == h2
        assert len(h1) == 64


class TestGenerateDocumentId:
    def test_uuid_format(self):
        doc_id = generate_document_id()
        assert len(doc_id) == 36
        assert doc_id.count("-") == 4
