"""
Structured logging configuration for DocSense.
Uses Python's standard logging with JSON-style formatting.
Secrets and system prompts are never logged.
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from contextvars import ContextVar
from typing import Any

# Per-request correlation ID stored in async context
_request_id: ContextVar[str] = ContextVar("request_id", default="")


def get_request_id() -> str:
    """Return the current request correlation ID."""
    return _request_id.get()


def set_request_id(rid: str | None = None) -> str:
    """Set (or generate) a request correlation ID."""
    rid = rid or str(uuid.uuid4())[:8]
    _request_id.set(rid)
    return rid


class StructuredFormatter(logging.Formatter):
    """Emit log records as compact JSON lines."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        rid = get_request_id()
        if rid:
            payload["request_id"] = rid

        # Attach any extra structured fields passed by the caller
        for key in ("document_id", "query", "model", "latency_ms", "tool"):
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val

        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    """Configure root logger.  Call once at application startup."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredFormatter())

    root = logging.getLogger()
    root.setLevel(numeric_level)

    # Replace any existing handlers
    root.handlers.clear()
    root.addHandler(handler)

    # Silence noisy third-party loggers
    for noisy in ("httpx", "httpcore", "chromadb.telemetry", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger.  Use module __name__ as the name."""
    return logging.getLogger(name)


class TimedBlock:
    """Context manager that logs elapsed milliseconds on exit."""

    def __init__(self, logger: logging.Logger, label: str, **extra: Any) -> None:
        self._logger = logger
        self._label = label
        self._extra = extra
        self._start: float = 0.0

    def __enter__(self) -> "TimedBlock":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *_: Any) -> None:
        elapsed_ms = int((time.perf_counter() - self._start) * 1000)
        self._logger.info(
            self._label,
            extra={"latency_ms": elapsed_ms, **self._extra},
        )
