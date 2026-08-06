"""Small helpers shared by the API and integration tests.

They exist so that a test reads as "create, poll, read" rather than as three
paragraphs of multipart plumbing, and so the polling loop is written once with
a real bound instead of an open-ended ``while True``.
"""

from __future__ import annotations

from typing import Any, TypeVar

import httpx
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import get_settings
from app.schemas.common import ErrorResponse

__all__ = [
    "API_PREFIX",
    "MAX_STATUS_POLLS",
    "assert_error_envelope",
    "create_analysis",
    "poll_until_terminal",
    "read_result",
    "validate_response_model",
]

ModelT = TypeVar("ModelT", bound=BaseModel)

API_PREFIX = get_settings().api_v1_prefix

#: The pipeline runs as a FastAPI background task, which the test client
#: executes before the POST returns; a handful of polls is a generous bound.
MAX_STATUS_POLLS = 20


def create_analysis(
    client: TestClient,
    *,
    cv_bytes: bytes,
    cv_name: str = "cv.pdf",
    cv_type: str | None = "application/pdf",
    job_text: str | None = None,
    job_bytes: bytes | None = None,
    job_name: str = "ilan.txt",
    job_type: str | None = "text/plain",
    **form: str,
) -> httpx.Response:
    """POST one multipart analysis request and return the raw response."""
    files: dict[str, tuple[str, bytes, str] | tuple[str, bytes]] = {
        "cv_file": (cv_name, cv_bytes, cv_type) if cv_type else (cv_name, cv_bytes)
    }
    if job_bytes is not None:
        files["job_file"] = (job_name, job_bytes, job_type) if job_type else (job_name, job_bytes)
    data: dict[str, str] = dict(form)
    if job_text is not None:
        data["job_text"] = job_text
    return client.post(f"{API_PREFIX}/analyses", files=files, data=data)


def poll_until_terminal(client: TestClient, analysis_id: str) -> dict[str, Any]:
    """Poll ``/status`` until the run reports a terminal stage."""
    last: dict[str, Any] = {}
    for _ in range(MAX_STATUS_POLLS):
        response = client.get(f"{API_PREFIX}/analyses/{analysis_id}/status")
        assert response.status_code == 200, response.text
        last = response.json()
        if last["is_terminal"]:
            return last
    raise AssertionError(f"analysis never reached a terminal stage: {last}")


def read_result(client: TestClient, analysis_id: str) -> dict[str, Any]:
    """Fetch a finished result, failing loudly with the server's own message."""
    response = client.get(f"{API_PREFIX}/analyses/{analysis_id}")
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


def validate_response_model[ModelT: BaseModel](
    model: type[ModelT], payload: dict[str, Any]
) -> ModelT:
    """Validate a response body against its schema.

    The project's models forbid unknown fields, so the computed fields that the
    server *adds* on the way out have to be stripped before re-validating. They
    are asserted to be present first, because their absence would be a real
    contract break rather than a serialisation detail.
    """
    computed = set(model.model_computed_fields)
    missing = sorted(computed - set(payload))
    assert not missing, f"{model.__name__} response is missing computed fields: {missing}"
    fields = {key: value for key, value in payload.items() if key not in computed}
    return model.model_validate(fields)


def assert_error_envelope(response: httpx.Response, *, code: str, status: int) -> dict[str, Any]:
    """Assert the shared failure shape and return the parsed error detail."""
    assert response.status_code == status, response.text
    payload = response.json()
    envelope = ErrorResponse.model_validate(payload)
    assert envelope.error.code == code
    assert envelope.error.message.strip()
    request_id = response.headers.get("x-request-id")
    assert request_id, "every response must carry the correlation id header"
    assert envelope.error.request_id == request_id
    detail: dict[str, Any] = payload["error"]
    return detail
