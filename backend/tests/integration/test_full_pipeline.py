"""End-to-end: upload a CV, send a posting, wait, read, download both reports."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.domain.enums import AnalysisStage, MatchLevel, ScoreComponent
from app.schemas.analysis import AnalysisCreatedResponse
from tests.fixtures.api_helpers import (
    API_PREFIX,
    assert_error_envelope,
    create_analysis,
    poll_until_terminal,
)

pytestmark = pytest.mark.integration

MakePdf = Callable[..., bytes]
MakeDocx = Callable[..., bytes]
MakeScannedPdf = Callable[..., bytes]

_PDF_MAGIC = b"%PDF"


def _assert_score_is_decomposed(result: dict[str, Any]) -> None:
    """The overall score must equal its own decomposition, to two decimals."""
    score = result["score"]
    weights = score["weights_used"]
    assert set(weights) == {component.value for component in ScoreComponent}
    assert sum(weights.values()) == pytest.approx(1.0, abs=1e-6)

    recomputed = sum(
        sub["score"] * sub["weight"] for sub in score["sub_scores"] if sub["data_available"]
    )
    assert score["overall_score"] == pytest.approx(round(recomputed, 2), abs=0.01)
    assert score["match_level"] == MatchLevel.from_score(score["overall_score"]).value
    for sub in score["sub_scores"]:
        assert weights[sub["component"]] == sub["weight"]
        assert sub["weighted_points"] == pytest.approx(
            round(sub["score"] * sub["weight"], 4), abs=1e-4
        )


def test_upload_cv_send_job_wait_read_and_download_both_reports(
    client: TestClient,
    make_pdf_bytes: MakePdf,
    turkish_cv_text: str,
    turkish_job_text: str,
) -> None:
    # 1. upload the CV together with the posting text
    created_response = create_analysis(
        client,
        cv_bytes=make_pdf_bytes(turkish_cv_text, 2),
        cv_name="ozgecmis.pdf",
        job_text=turkish_job_text,
    )
    assert created_response.status_code == 202, created_response.text
    created = AnalysisCreatedResponse.model_validate(created_response.json())
    analysis_id = created.analysis_id

    # 2. poll the status endpoint until the pipeline reports a terminal stage
    status = poll_until_terminal(client, analysis_id)
    assert status["stage"] == AnalysisStage.COMPLETED.value
    assert status["progress"] == 1.0
    assert status["error"] is None

    # 3. fetch the result
    result_response = client.get(created.result_url)
    assert result_response.status_code == 200, result_response.text
    result = result_response.json()

    assert result["analysis_id"] == analysis_id
    assert 0.0 < result["score"]["overall_score"] <= 100.0
    _assert_score_is_decomposed(result)
    assert result["skills"]["required_total"] > 0
    assert result["skills"]["matched_required"]
    assert result["experience"]["verdict"]
    assert result["education"]["verdict"]
    assert result["explanation"]["summary"]
    assert result["explanation"]["top_contributors"]
    assert result["recommendations"]["items"]
    assert result["metadata"]["cv_document"]["page_count"] == 2
    assert result["metadata"]["cv_document"]["detected_language"] == "tr"
    assert result["cv"]["pii_redactions"]["total"] > 0

    # 4. download the JSON report
    json_report = client.get(f"{API_PREFIX}/analyses/{analysis_id}/reports/json")
    assert json_report.status_code == 200
    report = json_report.json()
    assert report["score"] == result["score"]
    assert report["recommendations"] == result["recommendations"]
    assert "cv" not in report and "job" not in report
    assert report["privacy"]["raw_text_included"] is False
    assert "attachment" in json_report.headers["content-disposition"]

    # 5. download the PDF report
    pdf_report = client.get(f"{API_PREFIX}/analyses/{analysis_id}/reports/pdf")
    assert pdf_report.status_code == 200
    assert pdf_report.headers["content-type"] == "application/pdf"
    assert pdf_report.content.startswith(_PDF_MAGIC)
    assert pdf_report.content.rstrip().endswith(b"%%EOF")
    assert len(pdf_report.content) > 5_000

    # 6. neither artefact leaks the personal data that was redacted on the way in
    for payload in (json_report.text.encode("utf-8"), pdf_report.content):
        for secret in (b"aday.a@ornek-mail.com", b"12345678901", b"0532 111 22 33"):
            assert secret not in payload

    # 7. the user's delete request really forgets everything
    assert client.delete(f"{API_PREFIX}/analyses/{analysis_id}").status_code == 204
    assert client.get(created.result_url).status_code == 404
    assert client.get(f"{API_PREFIX}/analyses/{analysis_id}/reports/pdf").status_code == 404


def test_a_docx_cv_and_a_docx_posting_travel_the_same_pipeline(
    client: TestClient,
    make_docx_bytes: MakeDocx,
    english_cv_text: str,
    english_job_text: str,
) -> None:
    created = create_analysis(
        client,
        cv_bytes=make_docx_bytes(english_cv_text.split("\n")),
        cv_name="resume.docx",
        cv_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        job_bytes=make_docx_bytes(english_job_text.split("\n")),
        job_name="posting.docx",
        job_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert created.status_code == 202, created.text
    analysis_id = created.json()["analysis_id"]

    poll_until_terminal(client, analysis_id)
    result = client.get(f"{API_PREFIX}/analyses/{analysis_id}").json()

    assert result["metadata"]["cv_document"]["file_format"] == "docx"
    assert result["metadata"]["job_document"]["file_format"] == "docx"
    assert result["cv"]["language"] == "en"
    assert result["job"]["language"] == "en"
    _assert_score_is_decomposed(result)
    assert client.get(f"{API_PREFIX}/analyses/{analysis_id}/reports/pdf").content.startswith(
        _PDF_MAGIC
    )


def test_a_cross_language_pair_is_analysed_without_a_crash(
    client: TestClient,
    make_pdf_bytes: MakePdf,
    turkish_cv_text: str,
    english_job_text: str,
) -> None:
    created = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=english_job_text
    )
    assert created.status_code == 202
    analysis_id = created.json()["analysis_id"]

    poll_until_terminal(client, analysis_id)
    result = client.get(f"{API_PREFIX}/analyses/{analysis_id}").json()

    assert result["cv"]["language"] == "tr"
    assert result["job"]["language"] == "en"
    _assert_score_is_decomposed(result)
    assert result["explanation"]["summary"]


def test_a_scanned_pdf_fails_the_run_with_an_actionable_error(
    client: TestClient, make_scanned_pdf_bytes: MakeScannedPdf, turkish_job_text: str
) -> None:
    created = create_analysis(client, cv_bytes=make_scanned_pdf_bytes(2), job_text=turkish_job_text)
    assert created.status_code == 202, created.text
    analysis_id = created.json()["analysis_id"]

    status = poll_until_terminal(client, analysis_id)

    assert status["stage"] == AnalysisStage.FAILED.value
    assert status["error"]["code"] == ErrorCode.SCANNED_PDF_UNSUPPORTED.value
    assert "OCR" in status["error"]["message"]

    detail = assert_error_envelope(
        client.get(f"{API_PREFIX}/analyses/{analysis_id}"),
        code=ErrorCode.ANALYSIS_FAILED.value,
        status=422,
    )
    assert detail["details"]["cause_code"] == ErrorCode.SCANNED_PDF_UNSUPPORTED.value


def test_two_analyses_of_the_same_pair_agree_on_every_number(
    client: TestClient,
    make_pdf_bytes: MakePdf,
    turkish_cv_text: str,
    turkish_job_text: str,
) -> None:
    cv_bytes = make_pdf_bytes(turkish_cv_text, 2)
    results = []
    for _ in range(2):
        created = create_analysis(client, cv_bytes=cv_bytes, job_text=turkish_job_text)
        analysis_id = created.json()["analysis_id"]
        poll_until_terminal(client, analysis_id)
        results.append(client.get(f"{API_PREFIX}/analyses/{analysis_id}").json())

    first, second = results
    assert first["score"] == second["score"]
    assert first["skills"] == second["skills"]
    assert first["explanation"] == second["explanation"]
    assert [item["id"] for item in first["recommendations"]["items"]] == [
        item["id"] for item in second["recommendations"]["items"]
    ]


def test_concurrent_analyses_do_not_interfere(
    client: TestClient,
    make_pdf_bytes: MakePdf,
    turkish_cv_text: str,
    english_cv_text: str,
    turkish_job_text: str,
) -> None:
    turkish = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    ).json()["analysis_id"]
    english = create_analysis(
        client, cv_bytes=make_pdf_bytes(english_cv_text, 2), job_text=turkish_job_text
    ).json()["analysis_id"]

    poll_until_terminal(client, turkish)
    poll_until_terminal(client, english)
    turkish_result = client.get(f"{API_PREFIX}/analyses/{turkish}").json()
    english_result = client.get(f"{API_PREFIX}/analyses/{english}").json()

    assert turkish_result["analysis_id"] != english_result["analysis_id"]
    assert turkish_result["cv"]["language"] == "tr"
    assert english_result["cv"]["language"] == "en"
    _assert_score_is_decomposed(turkish_result)
    _assert_score_is_decomposed(english_result)
