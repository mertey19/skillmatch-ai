"""One envelope, one correlation id and one header policy for every response."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.core.security import (
    API_CONTENT_SECURITY_POLICY,
    PROCESS_TIME_HEADER,
    REQUEST_ID_HEADER,
    SECURITY_HEADERS,
)
from app.schemas.common import ErrorResponse
from tests.fixtures.api_helpers import API_PREFIX, assert_error_envelope, create_analysis

MakePdf = Callable[..., bytes]


def _failing_requests(client: TestClient) -> list[tuple[str, object]]:
    """One request per documented failure class."""
    return [
        ("unknown route", client.get(f"{API_PREFIX}/nope")),
        ("unknown analysis", client.get(f"{API_PREFIX}/analyses/deadbeefdeadbeef")),
        ("wrong method", client.put(f"{API_PREFIX}/health")),
        ("missing body", client.post(f"{API_PREFIX}/analyses")),
        ("unknown demo", client.post(f"{API_PREFIX}/demo-scenarios/nope-nope/analyses")),
    ]


# ------------------------------------------------------------------ envelope
def test_every_failure_uses_the_same_envelope(client: TestClient) -> None:
    for label, response in _failing_requests(client):
        payload = response.json()  # type: ignore[union-attr]
        assert set(payload) == {"error"}, label
        envelope = ErrorResponse.model_validate(payload)
        assert envelope.error.code in set(ErrorCode), label
        assert envelope.error.message.strip(), label
        assert envelope.error.request_id, label


def test_every_error_carries_the_request_id_header(client: TestClient) -> None:
    for label, response in _failing_requests(client):
        header = response.headers.get(REQUEST_ID_HEADER)  # type: ignore[union-attr]
        assert header, label
        assert response.json()["error"]["request_id"] == header, label  # type: ignore[union-attr]


def test_an_unknown_route_is_a_not_found_envelope(client: TestClient) -> None:
    response = client.get(f"{API_PREFIX}/there-is-no-such-endpoint")

    detail = assert_error_envelope(response, code=ErrorCode.ANALYSIS_NOT_FOUND.value, status=404)
    assert detail["message"] == "İstenen kaynak bulunamadı."


def test_a_wrong_method_is_reported_without_a_traceback(client: TestClient) -> None:
    response = client.put(f"{API_PREFIX}/health")

    assert response.status_code == 405
    payload = ErrorResponse.model_validate(response.json())
    assert payload.error.message == "Bu adres için kullanılan HTTP metodu desteklenmiyor."
    assert "Traceback" not in response.text


def test_validation_details_name_the_field_but_never_its_value(
    client: TestClient,
) -> None:
    response = client.post(
        f"{API_PREFIX}/analyses", data={"job_text": "x", "language_preference": "klingon"}
    )

    detail = assert_error_envelope(response, code=ErrorCode.VALIDATION_ERROR.value, status=422)
    fields = detail["details"]["fields"]
    assert fields
    assert all({"field", "type", "message"} == set(item) for item in fields)
    assert "klingon" not in response.text


def test_an_error_response_never_leaks_a_file_name(
    client: TestClient, turkish_job_text: str
) -> None:
    response = create_analysis(
        client,
        cv_bytes=b"MZ\x90\x00",
        cv_name="Ayse-Yilmaz-Ozgecmis.exe",
        cv_type="application/octet-stream",
        job_text=turkish_job_text,
    )

    assert_error_envelope(response, code=ErrorCode.UNSUPPORTED_FILE_TYPE.value, status=415)
    # A CV is usually named after its owner; only the extension may be echoed.
    assert "Ayse" not in response.text
    assert "Yilmaz" not in response.text
    assert ".exe" in response.text


# ------------------------------------------------------------- request ids
def test_a_safe_client_supplied_request_id_is_echoed(client: TestClient) -> None:
    response = client.get(
        f"{API_PREFIX}/health", headers={REQUEST_ID_HEADER: "client-correlation-01"}
    )

    assert response.headers[REQUEST_ID_HEADER] == "client-correlation-01"


@pytest.mark.parametrize(
    "forged",
    ["short", "has space", "a" * 65, "line\nbreak", "<script>alert(1)</script>"],
)
def test_an_unsafe_client_supplied_request_id_is_replaced(client: TestClient, forged: str) -> None:
    response = client.get(f"{API_PREFIX}/health", headers={REQUEST_ID_HEADER: forged})

    echoed = response.headers[REQUEST_ID_HEADER]
    assert echoed != forged
    assert len(echoed) == 16
    assert echoed.isalnum()


def test_two_requests_get_two_different_correlation_ids(client: TestClient) -> None:
    first = client.get(f"{API_PREFIX}/health").headers[REQUEST_ID_HEADER]
    second = client.get(f"{API_PREFIX}/health").headers[REQUEST_ID_HEADER]

    assert first != second


# --------------------------------------------------------- security headers
def test_security_headers_are_present_on_a_normal_response(client: TestClient) -> None:
    response = client.get(f"{API_PREFIX}/health")

    assert response.status_code == 200
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value
    assert response.headers["content-security-policy"] == API_CONTENT_SECURITY_POLICY
    assert PROCESS_TIME_HEADER in response.headers
    assert float(response.headers[PROCESS_TIME_HEADER]) >= 0.0


def test_security_headers_are_present_on_an_error_response(client: TestClient) -> None:
    response = client.get(f"{API_PREFIX}/analyses/deadbeefdeadbeef")

    assert response.status_code == 404
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value
    assert response.headers["content-security-policy"] == API_CONTENT_SECURITY_POLICY


def test_analysis_results_are_never_cached_by_an_intermediary(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    created = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    )
    analysis_id = created.json()["analysis_id"]

    for path in (
        f"{API_PREFIX}/analyses/{analysis_id}",
        f"{API_PREFIX}/analyses/{analysis_id}/status",
        f"{API_PREFIX}/analyses/{analysis_id}/reports/json",
        f"{API_PREFIX}/analyses/{analysis_id}/reports/pdf",
    ):
        assert client.get(path).headers["cache-control"] == "no-store", path


def test_the_documentation_pages_get_their_own_narrower_policy(
    client: TestClient,
) -> None:
    from app.core.security import DOCUMENTATION_CONTENT_SECURITY_POLICY

    docs = client.get("/docs")

    assert docs.status_code == 200
    assert docs.headers["content-security-policy"] == DOCUMENTATION_CONTENT_SECURITY_POLICY
    assert docs.headers["content-security-policy"] != API_CONTENT_SECURITY_POLICY
