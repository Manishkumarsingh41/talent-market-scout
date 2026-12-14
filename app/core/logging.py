"""Logging setup with a filter that scrubs credentials from every record."""

from __future__ import annotations

import logging
import re

_SECRET_PATTERNS = [
    re.compile(r"(app_key=)[^&\s'\"]+", re.IGNORECASE),
    re.compile(r"(app_id=)[^&\s'\"]+", re.IGNORECASE),
    re.compile(r"(key=)[A-Za-z0-9_\-]{16,}", re.IGNORECASE),
    re.compile(r"(api[_-]?key['\"]?\s*[:=]\s*['\"]?)[^\s'\",}]+", re.IGNORECASE),
]


def redact(text: str) -> str:
    """Replace credential values in URLs, query strings and key=value pairs."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(r"\1***", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if record.args:
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    # httpx logs full request URLs (including query-string credentials) at INFO.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
