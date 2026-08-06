"""The two download endpoints: shape, headers and what they refuse to serve."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_repository
from app.api.routes.reports import REPORT_FILENAME_STEM, SHORT_ID_LENGTH
from app.core.exceptions import ErrorCode
from app.domain.enums import AnalysisStage
from app.reports.json_report import REPORT_VERSION
from app.schemas.analysis import AnalysisOptions
from tests.fixtures.api_helpers import API_PREFIX, assert_error_envelope, create_analysis

MakePdf = Callable[..., bytes]

_PDF_MAGIC = b"%PDF"


@pytest.fixture
def completed_analysis_id(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> str:
    response = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    )
    assert response.status_code == 202, response.text
    analysis_id: str = response.json()["analysis_id"]
    assert client.get(f"{API_PREFIX}/analyses/{analysis_id}").status_code == 200
    return analysis_id


# ---------------------------------------------------------------- json report
def test_the_json_report_mirrors_the_stored_result(
    client: TestClient, completed_analysis_id: str
) -> None:
    result = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}").json()

    response = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/json")

    assert response.status_code == 200
    report = response.json()
    assert report["report_version"] == REPORT_VERSION
    assert report["score"] == result["score"]
    assert report["skills"] == result["skills"]
    assert report["recommendations"] == result["recommendations"]
    assert report["metadata"]["analysis_id"] == completed_analysis_id


def test_the_json_report_drops_the_parsed_documents(
    client: TestClient, completed_analysis_id: str
) -> None:
    response = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/json")

    report = response.json()
    assert "cv" not in report
    assert "job" not in report
    assert report["privacy"]["raw_text_included"] is False
    assert report["privacy"]["pii_redacted"] is True
    assert "aday.a@ornek-mail.com" not in response.text
    assert "12345678901" not in response.text


def test_the_json_report_is_marked_as_a_download(
    client: TestClient, completed_analysis_id: str
) -> None:
    response = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/json")

    disposition = response.headers["content-disposition"]
    short_id = completed_analysis_id[:SHORT_ID_LENGTH]
    assert disposition == f'attachment; filename="{REPORT_FILENAME_STEM}-{short_id}.json"'
    assert response.headers["cache-control"] == "no-store"


# ----------------------------------------------------------------- pdf report
def test_the_pdf_report_is_a_real_pdf(client: TestClient, completed_analysis_id: str) -> None:
    response = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/pdf")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(_PDF_MAGIC)
    assert response.content.rstrip().endswith(b"%%EOF")
    assert len(response.content) > 2_000


def test_the_pdf_report_is_marked_as_a_download(
    client: TestClient, completed_analysis_id: str
) -> None:
    response = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/pdf")

    disposition = response.headers["content-disposition"]
    short_id = completed_analysis_id[:SHORT_ID_LENGTH]
    assert disposition == f'attachment; filename="{REPORT_FILENAME_STEM}-{short_id}.pdf"'
    assert len(short_id) == SHORT_ID_LENGTH


def test_the_pdf_report_carries_no_raw_document_text(
    client: TestClient, completed_analysis_id: str
) -> None:
    response = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/pdf")

    payload = response.content
    for secret in (b"aday.a@ornek-mail.com", b"12345678901", b"0532 111 22 33"):
        assert secret not in payload


# ------------------------------------------------------------------ refusals
def test_reports_of_an_unknown_analysis_are_not_found(client: TestClient) -> None:
    for suffix in ("json", "pdf"):
        response = client.get(f"{API_PREFIX}/analyses/deadbeefdeadbeef/reports/{suffix}")
        assert_error_envelope(response, code=ErrorCode.ANALYSIS_NOT_FOUND.value, status=404)


def test_reports_of_a_running_analysis_are_a_conflict(client: TestClient) -> None:
    repository = get_repository()
    record = repository.create(options=AnalysisOptions())
    repository.set_stage(record.analysis_id, AnalysisStage.GENERATING_REPORT)

    for suffix in ("json", "pdf"):
        response = client.get(f"{API_PREFIX}/analyses/{record.analysis_id}/reports/{suffix}")
        detail = assert_error_envelope(
            response, code=ErrorCode.ANALYSIS_NOT_READY.value, status=409
        )
        assert detail["details"]["stage"] == AnalysisStage.GENERATING_REPORT.value


def test_reports_of_a_failed_analysis_report_the_failure(client: TestClient) -> None:
    from app.schemas.common import ErrorDetail

    repository = get_repository()
    record = repository.create(options=AnalysisOptions())
    repository.set_error(
        record.analysis_id,
        ErrorDetail(
            code=ErrorCode.SCANNED_PDF_UNSUPPORTED.value,
            message="Taranmış PDF desteklenmiyor.",
            details=None,
            request_id="req-test-0002",
        ),
    )

    response = client.get(f"{API_PREFIX}/analyses/{record.analysis_id}/reports/pdf")

    detail = assert_error_envelope(response, code=ErrorCode.ANALYSIS_FAILED.value, status=422)
    assert detail["details"]["cause_code"] == ErrorCode.SCANNED_PDF_UNSUPPORTED.value


def test_reports_are_rebuilt_rather_than_cached(
    client: TestClient, completed_analysis_id: str
) -> None:
    first = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/json").json()
    second = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/json").json()

    assert first["generated_at"] <= second["generated_at"]
    assert first["score"] == second["score"]

    client.delete(f"{API_PREFIX}/analyses/{completed_analysis_id}")
    gone = client.get(f"{API_PREFIX}/analyses/{completed_analysis_id}/reports/json")
    assert gone.status_code == 404
