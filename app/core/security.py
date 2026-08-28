"""
Security utilities: path traversal prevention, filename sanitisation,
file-type validation, and upload size enforcement.
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger(__name__)

# Executable-adjacent extensions we unconditionally reject
_REJECTED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".exe", ".bat", ".cmd", ".sh", ".ps1", ".py", ".js", ".ts",
        ".php", ".rb", ".pl", ".jar", ".war", ".ear", ".dll", ".so",
        ".dmg", ".app", ".msi", ".deb", ".rpm", ".vbs", ".hta",
    }
)

# Characters that are not safe in stored filenames
_UNSAFE_CHARS: re.Pattern[str] = re.compile(r"[^\w\-. ]")


class SecurityError(ValueError):
    """Raised when a security constraint is violated."""


def sanitize_filename(filename: str) -> str:
    """
    Return a safe version of *filename*.

    - Strips directory components (basename only)
    - Replaces non-alphanumeric characters (except `-`, `.`, ` `) with `_`
    - Limits total length to 128 chars
    - Rejects empty names
    """
    # Keep only the final component — prevents path-component smuggling
    name = Path(filename).name
    # Replace unsafe chars
    name = _UNSAFE_CHARS.sub("_", name)
    # Collapse multiple underscores/spaces
    name = re.sub(r"[_ ]{2,}", "_", name)
    name = name.strip("_. ")
    if not name:
        raise SecurityError("Filename is empty after sanitisation.")
    if len(name) > 128:
        stem, _, ext = name.rpartition(".")
        name = stem[: 120 - len(ext)] + "." + ext if ext else name[:128]
    return name


def validate_extension(filename: str, allowed: set[str]) -> str:
    """
    Validate that *filename* carries a permitted extension.

    Returns the lower-case extension.
    Raises SecurityError for rejected or disallowed extensions.
    """
    suffix = Path(filename).suffix.lower()
    if suffix in _REJECTED_EXTENSIONS:
        raise SecurityError(
            f"Executable-type extension '{suffix}' is not permitted."
        )
    if suffix not in allowed:
        raise SecurityError(
            f"Extension '{suffix}' is not in the allowed list: {sorted(allowed)}"
        )
    return suffix


def safe_resolve(base_dir: Path, relative: str | Path) -> Path:
    """
    Resolve *relative* inside *base_dir* and raise if the result
    escapes the base directory (path traversal prevention).
    """
    base_dir = base_dir.resolve()
    rel_str = str(relative)
    if ".." in rel_str or rel_str.startswith("/") or rel_str.startswith("\\"):
        # Explicit traversal / absolute paths
        candidate = (base_dir / relative).resolve()
    else:
        candidate = (base_dir / relative).resolve()

    try:
        candidate.relative_to(base_dir)
    except ValueError:
        logger.warning(
            "Path traversal attempt blocked: %s outside %s", candidate, base_dir
        )
        raise SecurityError(
            f"Access denied: the path '{relative}' resolves outside the permitted directory."
        )
    return candidate


def validate_upload_size(content: bytes, max_bytes: int) -> None:
    """Raise SecurityError if *content* exceeds *max_bytes*."""
    if len(content) > max_bytes:
        mb = max_bytes // (1024 * 1024)
        raise SecurityError(
            f"File size {len(content) // 1024} KiB exceeds the {mb} MiB limit."
        )


def sha256_of_bytes(data: bytes) -> str:
    """Return the hex SHA-256 digest of *data*."""
    return hashlib.sha256(data).hexdigest()


def sha256_of_file(path: Path) -> str:
    """Return the hex SHA-256 digest of the file at *path*."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_document_id() -> str:
    """Return a new UUID4 string for a document."""
    return str(uuid.uuid4())
