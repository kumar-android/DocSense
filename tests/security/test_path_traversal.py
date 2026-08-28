"""
Security tests specifically targeting path traversal and arbitrary filesystem access.
"""

from __future__ import annotations

from pathlib import Path
import pytest

from app.core.security import SecurityError, safe_resolve, sanitize_filename
from app.documents.service import DocumentService


class TestPathTraversalSecurity:
    def test_dot_dot_slash_traversal(self, tmp_dir: Path):
        base = tmp_dir / "documents"
        base.mkdir()
        
        traversal_attempts = [
            "../../.env",
            "../../../Windows/System32/drivers/etc/hosts",
            "../../etc/passwd",
            "..\\..\\Windows\\win.ini",
            "/etc/passwd",
            "C:\\Windows\\System32\\cmd.exe",
        ]
        
        for attempt in traversal_attempts:
            with pytest.raises(SecurityError):
                safe_resolve(base, attempt)

    def test_sanitize_filename_strips_traversal(self):
        dangerous_names = [
            "../../.env.txt",
            "..\\..\\boot.ini.txt",
            "/var/log/secret.txt",
            "C:\\secret.docx",
        ]
        for name in dangerous_names:
            sanitized = sanitize_filename(name)
            assert ".." not in sanitized
            assert "/" not in sanitized
            assert "\\" not in sanitized
            assert ":" not in sanitized

    def test_document_service_blocks_path_traversal_on_upload(
        self, mock_settings, mock_vector_store, mock_embedding_provider
    ):
        svc = DocumentService(
            settings=mock_settings,
            vector_store=mock_vector_store,
            embedding_provider=mock_embedding_provider,
        )
        
        # Malicious filename attempting traversal
        dangerous_filename = "../../../../Windows/System32/evil.txt"
        record = svc.upload_document(dangerous_filename, b"content")
        
        # Verify the saved path is strictly within the documents directory
        saved_path = Path(record.file_path).resolve()
        docs_dir = mock_settings.documents_path.resolve()
        
        assert saved_path.is_relative_to(docs_dir)
        assert not str(saved_path).startswith("..")
