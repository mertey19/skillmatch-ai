"""The logging layer must stay content-free; the guard makes that testable."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest

from app.core.logging import (
    FORBIDDEN_LOG_FIELDS,
    JsonFormatter,
    KeyValueFormatter,
    RequestIdFilter,
    assert_no_document_text,
    get_request_id,
    new_request_id,
    set_request_id,
)


def _record(**extra: Any) -> logging.LogRecord:
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="analysis_completed",
        args=None,
        exc_info=None,
    )
    for key, value in extra.items():
        setattr(record, key, value)
    return record


# ------------------------------------------------------------------- guard
def test_the_guard_rejects_a_payload_that_carries_document_text() -> None:
    payload = {"analysis_id": "abc12345", "cv_text": "Aday A - Yazılım Geliştirici"}

    with pytest.raises(AssertionError) as excinfo:
        assert_no_document_text(payload)

    assert "cv_text" in str(excinfo.value)
    # The offending value itself is never echoed by the guard.
    assert "Aday A" not in str(excinfo.value)


@pytest.mark.parametrize("field", sorted(FORBIDDEN_LOG_FIELDS))
def test_every_forbidden_field_is_rejected(field: str) -> None:
    with pytest.raises(AssertionError, match=field):
        assert_no_document_text({field: "değer", "analysis_id": "abc12345"})


def test_the_guard_reports_every_offending_field_sorted() -> None:
    with pytest.raises(AssertionError) as excinfo:
        assert_no_document_text({"phone": "x", "cv_text": "y", "size_bytes": 12})

    message = str(excinfo.value)
    assert message.index("cv_text") < message.index("phone")
    assert "size_bytes" not in message


def test_a_metadata_only_payload_passes_the_guard() -> None:
    payload = {
        "analysis_id": "abc12345",
        "duration_ms": 1234,
        "overall_score": 71.5,
        "document_format": "pdf",
        "size_bytes": 24_000,
        "error_code": "CORRUPT_PDF",
    }

    assert_no_document_text(payload)  # must not raise
    assert set(payload) & FORBIDDEN_LOG_FIELDS == set()


def test_the_forbidden_set_covers_the_obvious_leak_vectors() -> None:
    assert {"cv_text", "job_text", "raw_text", "email", "phone", "full_name"} <= (
        FORBIDDEN_LOG_FIELDS
    )


# ------------------------------------------------------------ correlation id
def test_request_ids_are_short_opaque_and_unique() -> None:
    first = new_request_id()
    second = new_request_id()

    assert first != second
    assert len(first) == 16
    assert first.isalnum()


def test_the_request_id_is_attached_to_every_record() -> None:
    set_request_id("abcdef0123456789")
    record = _record()

    assert RequestIdFilter().filter(record) is True

    assert record.request_id == "abcdef0123456789"  # type: ignore[attr-defined]
    assert get_request_id() == "abcdef0123456789"


# -------------------------------------------------------------- formatters
def test_the_json_formatter_emits_one_object_with_the_extras() -> None:
    set_request_id("0123456789abcdef")
    record = _record(analysis_id="abc12345", duration_ms=42)
    RequestIdFilter().filter(record)

    payload = json.loads(JsonFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert payload["message"] == "analysis_completed"
    assert payload["request_id"] == "0123456789abcdef"
    assert payload["analysis_id"] == "abc12345"
    assert payload["duration_ms"] == 42
    assert_no_document_text(payload)


def test_the_key_value_formatter_renders_the_extras_inline() -> None:
    set_request_id("fedcba9876543210")
    record = _record(analysis_id="abc12345", size_bytes=100)
    RequestIdFilter().filter(record)

    line = KeyValueFormatter().format(record)

    assert "[fedcba9876543210]" in line
    assert "app.test: analysis_completed" in line
    assert "analysis_id='abc12345'" in line
    assert "size_bytes=100" in line


def test_the_formatters_do_not_invent_fields_of_their_own() -> None:
    set_request_id("1111111122222222")
    record = _record()
    RequestIdFilter().filter(record)

    payload = json.loads(JsonFormatter().format(record))

    assert set(payload) == {"ts", "level", "logger", "request_id", "message"}
