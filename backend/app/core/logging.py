"""Structured logging with a request-scoped correlation id.

The logger is deliberately *content free*: helpers in this module only ever
receive metadata (sizes, durations, error codes). Document text, file
contents and personal data must never be passed to a log call — see
``docs/privacy.md`` and the guard in :func:`assert_no_document_text`.
"""

from __future__ import annotations

import json
import logging
import sys
import uuid
from contextvars import ContextVar
from typing import Any

_request_id: ContextVar[str] = ContextVar("request_id", default="-")

#: Field names that must never appear in a log record's extra payload.
FORBIDDEN_LOG_FIELDS = frozenset(
    {
        "cv_text",
        "job_text",
        "raw_text",
        "text",
        "content",
        "email",
        "phone",
        "address",
        "full_name",
        "name",
    }
)


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


def set_request_id(value: str) -> None:
    _request_id.set(value)


def get_request_id() -> str:
    return _request_id.get()


class RequestIdFilter(logging.Filter):
    """Attach the current request id to every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


class KeyValueFormatter(logging.Formatter):
    """Human friendly ``key=value`` formatter used in development."""

    _BASE_KEYS = frozenset(logging.LogRecord("", 0, "", 0, "", None, None).__dict__)

    def format(self, record: logging.LogRecord) -> str:
        base = (
            f"{self.formatTime(record, '%Y-%m-%dT%H:%M:%S')} "
            f"{record.levelname:<8} "
            f"[{getattr(record, 'request_id', '-')}] "
            f"{record.name}: {record.getMessage()}"
        )
        extras = _extract_extras(record, self._BASE_KEYS)
        if extras:
            base += " " + " ".join(f"{key}={value!r}" for key, value in extras.items())
        if record.exc_info:
            base += "\n" + self.formatException(record.exc_info)
        return base


class JsonFormatter(logging.Formatter):
    """One JSON object per line; used when ``LOG_JSON=true``."""

    _BASE_KEYS = frozenset(logging.LogRecord("", 0, "", 0, "", None, None).__dict__)

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        payload.update(_extract_extras(record, self._BASE_KEYS))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def _extract_extras(record: logging.LogRecord, base_keys: frozenset[str]) -> dict[str, Any]:
    reserved = base_keys | {"request_id", "message", "asctime", "taskName"}
    return {
        key: value
        for key, value in record.__dict__.items()
        if key not in reserved and not key.startswith("_")
    }


def configure_logging(level: str = "INFO", *, json_output: bool = False) -> None:
    """Install the root handler. Safe to call more than once."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if json_output else KeyValueFormatter())
    handler.addFilter(RequestIdFilter())
    root.addHandler(handler)
    root.setLevel(level)

    # Uvicorn ships its own noisy handlers; funnel them through ours.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def assert_no_document_text(payload: dict[str, Any]) -> None:
    """Raise if a log payload contains a field known to hold user content.

    Used by unit tests to keep the privacy guarantee enforceable rather than
    aspirational.
    """
    offending = sorted(FORBIDDEN_LOG_FIELDS & set(payload))
    if offending:
        raise AssertionError(f"Log payload contains user content fields: {offending}")
