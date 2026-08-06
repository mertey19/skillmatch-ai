"""Create / poll / read / delete, and every documented rejection of the upload."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_repository
from app.core.config import Settings
from app.core.exceptions import ErrorCode
from app.domain.enums import AnalysisStage, progress_ratio
from app.domain.services.analysis_service import BOTH_JOB_INPUTS_WARNING
from app.schemas.analysis import (
    AnalysisCreatedResponse,
    AnalysisOptions,
    AnalysisResult,
    AnalysisStatusResponse,
)
from app.schemas.common import ErrorDetail
from tests.fixtures.api_helpers import (
    API_PREFIX,
    assert_error_envelope,
    create_analysis,
    poll_until_terminal,
    read_result,
    validate_response_model,
)

MakePdf = Callable[..., bytes]
MakeDocx = Callable[..., bytes]


# ------------------------------------------------------------------- create
def test_a_valid_upload_is_accepted_with_a_follow_up_contract(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    response = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    )

    assert response.status_code == 202
    created = AnalysisCreatedResponse.model_validate(response.json())
    assert created.analysis_id
    assert created.status_url == f"{API_PREFIX}/analyses/{created.analysis_id}/status"
    assert created.result_url == f"{API_PREFIX}/analyses/{created.analysis_id}"
    assert created.expires_at > created.expires_at.replace(year=2000)
    # Both advertised URLs must actually resolve.
    assert client.get(created.status_url).status_code == 200
    assert client.get(created.result_url).status_code == 200


def test_a_docx_cv_is_accepted_too(
    client: TestClient, make_docx_bytes: MakeDocx, turkish_cv_text: str, turkish_job_text: str
) -> None:
    docx_bytes = make_docx_bytes(turkish_cv_text.split("\n"))

    response = create_analysis(
        client,
        cv_bytes=docx_bytes,
        cv_name="ozgecmis.docx",
        cv_type=("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        job_text=turkish_job_text,
    )

    assert response.status_code == 202
    result = read_result(client, response.json()["analysis_id"])
    assert result["metadata"]["cv_document"]["file_format"] == "docx"


def test_a_missing_cv_file_is_a_validation_error(client: TestClient, turkish_job_text: str) -> None:
    response = client.post(f"{API_PREFIX}/analyses", data={"job_text": turkish_job_text})

    detail = assert_error_envelope(response, code=ErrorCode.VALIDATION_ERROR.value, status=422)
    assert detail["details"]["error_count"] >= 1
    fields = [item["field"] for item in detail["details"]["fields"]]
    assert any("cv_file" in field for field in fields)


def test_neither_job_text_nor_job_file_is_rejected(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str
) -> None:
    response = create_analysis(client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2))

    assert_error_envelope(response, code=ErrorCode.JOB_INPUT_REQUIRED.value, status=400)


def test_a_blank_job_text_counts_as_no_job_input(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str
) -> None:
    response = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text="    \n  "
    )

    assert_error_envelope(response, code=ErrorCode.JOB_INPUT_REQUIRED.value, status=400)


def test_an_executable_upload_is_refused_by_extension(
    client: TestClient, turkish_job_text: str
) -> None:
    response = create_analysis(
        client,
        cv_bytes=b"MZ\x90\x00\x03\x00\x00\x00",
        cv_name="cv.exe",
        cv_type="application/octet-stream",
        job_text=turkish_job_text,
    )

    detail = assert_error_envelope(response, code=ErrorCode.UNSUPPORTED_FILE_TYPE.value, status=415)
    assert detail["details"]["extension"] == ".exe"
    assert sorted(detail["details"]["supported_formats"]) == ["docx", "pdf"]


def test_an_oversized_cv_is_refused_before_it_is_parsed(
    client: TestClient, settings: Settings, turkish_job_text: str
) -> None:
    oversized = b"%PDF-" + b"0" * (settings.max_cv_file_bytes + 1024)

    response = create_analysis(client, cv_bytes=oversized, job_text=turkish_job_text)

    detail = assert_error_envelope(response, code=ErrorCode.FILE_TOO_LARGE.value, status=413)
    assert detail["details"]["max_bytes"] == settings.max_cv_file_bytes


def test_pdf_magic_bytes_are_verified_against_the_extension(
    client: TestClient, make_docx_bytes: MakeDocx, turkish_job_text: str
) -> None:
    # A genuine DOCX package renamed to .pdf and declared as a PDF.
    response = create_analysis(
        client,
        cv_bytes=make_docx_bytes(["Aday A", "Backend Geliştirici"]),
        cv_name="cv.pdf",
        cv_type="application/pdf",
        job_text=turkish_job_text,
    )

    detail = assert_error_envelope(
        response, code=ErrorCode.FILE_SIGNATURE_MISMATCH.value, status=400
    )
    assert detail["details"]["reason"] == "pdf_magic_missing"


def test_a_traversal_file_name_is_refused(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    response = create_analysis(
        client,
        cv_bytes=make_pdf_bytes(turkish_cv_text, 2),
        cv_name="../../etc/passwd.pdf",
        job_text=turkish_job_text,
    )

    assert_error_envelope(response, code=ErrorCode.UNSAFE_FILE_NAME.value, status=400)


def test_an_empty_cv_part_is_refused(client: TestClient, turkish_job_text: str) -> None:
    response = create_analysis(client, cv_bytes=b"", job_text=turkish_job_text)

    assert_error_envelope(response, code=ErrorCode.EMPTY_FILE.value, status=400)


# ----------------------------------------------------------- both job inputs
def test_the_job_file_wins_over_the_pasted_text_and_says_so(
    client: TestClient,
    make_pdf_bytes: MakePdf,
    turkish_cv_text: str,
    turkish_job_text: str,
    english_job_text: str,
) -> None:
    response = create_analysis(
        client,
        cv_bytes=make_pdf_bytes(turkish_cv_text, 2),
        job_text=turkish_job_text,
        job_bytes=english_job_text.encode("utf-8"),
        job_name="posting.txt",
    )

    assert response.status_code == 202
    result = read_result(client, response.json()["analysis_id"])
    assert BOTH_JOB_INPUTS_WARNING in result["job"]["parse_warnings"]
    # The English file, not the Turkish paste, is what was analysed.
    assert result["job"]["language"] == "en"
    assert result["metadata"]["job_document"]["detected_language"] == "en"
    assert result["metadata"]["job_document"]["size_bytes"] == len(english_job_text.encode("utf-8"))


def test_a_job_file_alone_is_enough(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    response = create_analysis(
        client,
        cv_bytes=make_pdf_bytes(turkish_cv_text, 2),
        job_bytes=turkish_job_text.encode("utf-8"),
    )

    assert response.status_code == 202
    result = read_result(client, response.json()["analysis_id"])
    assert BOTH_JOB_INPUTS_WARNING not in result["job"]["parse_warnings"]
    assert result["metadata"]["job_document"]["file_format"] == "txt"


# --------------------------------------------------------------- happy path
def test_create_poll_and_read_produces_a_real_score(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    created = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    )
    analysis_id = created.json()["analysis_id"]

    status = poll_until_terminal(client, analysis_id)
    assert status["stage"] == AnalysisStage.COMPLETED.value
    assert status["progress"] == 1.0
    assert status["error"] is None
    validate_response_model(AnalysisStatusResponse, status)

    payload = read_result(client, analysis_id)
    score = payload["score"]

    assert set(AnalysisResult.model_fields) <= set(payload)
    assert isinstance(score["overall_score"], float)
    assert 0.0 < score["overall_score"] <= 100.0
    assert payload["overall_score"] == score["overall_score"]
    assert len(score["sub_scores"]) == 7
    assert sum(score["weights_used"].values()) == pytest.approx(1.0, abs=1e-6)
    assert payload["skills"]["required_total"] > 0
    assert payload["skills"]["matched_required"]
    assert payload["explanation"]["summary"]
    assert payload["recommendations"]["items"]
    assert payload["metadata"]["duration_ms"] is not None
    assert payload["metadata"]["model_info"]["scoring_version"] == "1.0"
    for sub in score["sub_scores"]:
        assert 0.0 <= sub["score"] <= 100.0
        assert 0.0 <= sub["weight"] <= 1.0
        assert sub["explanation"].strip()


def test_the_result_carries_no_raw_document_text(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    created = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    )

    payload = read_result(client, created.json()["analysis_id"])

    body = client.get(f"{API_PREFIX}/analyses/{created.json()['analysis_id']}").text
    assert "aday.a@ornek-mail.com" not in body
    assert "0532 111 22 33" not in body
    assert "12345678901" not in body
    assert payload["cv"]["pii_redactions"]["total"] > 0


def test_excluding_optional_skills_drops_the_preferred_component(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    created = create_analysis(
        client,
        cv_bytes=make_pdf_bytes(turkish_cv_text, 2),
        job_text=turkish_job_text,
        include_optional_skills="false",
    )

    payload = read_result(client, created.json()["analysis_id"])

    assert payload["job"]["preferred_skills"] == []
    assert "preferred_skills" in payload["score"]["components_without_data"]
    assert payload["score"]["weights_used"]["preferred_skills"] == 0.0
    assert sum(payload["score"]["weights_used"].values()) == pytest.approx(1.0, abs=1e-6)


# -------------------------------------------------------------- status/read
def test_reading_a_running_analysis_is_a_conflict(client: TestClient) -> None:
    repository = get_repository()
    record = repository.create(options=AnalysisOptions())
    repository.set_stage(record.analysis_id, AnalysisStage.MATCHING)

    response = client.get(f"{API_PREFIX}/analyses/{record.analysis_id}")

    detail = assert_error_envelope(response, code=ErrorCode.ANALYSIS_NOT_READY.value, status=409)
    assert detail["details"]["stage"] == AnalysisStage.MATCHING.value
    assert detail["details"]["progress"] == progress_ratio(AnalysisStage.MATCHING)


def test_status_reports_a_stage_derived_progress(client: TestClient) -> None:
    repository = get_repository()
    record = repository.create(options=AnalysisOptions())

    queued = client.get(f"{API_PREFIX}/analyses/{record.analysis_id}/status").json()
    repository.set_stage(record.analysis_id, AnalysisStage.EXTRACTING_FEATURES)
    working = client.get(f"{API_PREFIX}/analyses/{record.analysis_id}/status").json()

    assert queued["stage"] == AnalysisStage.QUEUED.value
    assert queued["progress"] == progress_ratio(AnalysisStage.QUEUED)
    assert queued["is_terminal"] is False
    assert working["progress"] > queued["progress"]
    assert working["stage_label_tr"] == "Yetkinlikler çıkarılıyor"
    assert working["stage_label_en"] == "Extracting features"


def test_a_failed_analysis_is_reported_on_the_status_and_the_result(
    client: TestClient,
) -> None:
    repository = get_repository()
    record = repository.create(options=AnalysisOptions())
    repository.set_error(
        record.analysis_id,
        ErrorDetail(
            code=ErrorCode.CORRUPT_PDF.value,
            message="PDF dosyası okunamadı.",
            details=None,
            request_id="req-test-0001",
        ),
    )

    status = client.get(f"{API_PREFIX}/analyses/{record.analysis_id}/status").json()
    assert status["stage"] == AnalysisStage.FAILED.value
    assert status["is_terminal"] is True
    assert status["error"]["code"] == ErrorCode.CORRUPT_PDF.value

    response = client.get(f"{API_PREFIX}/analyses/{record.analysis_id}")
    detail = assert_error_envelope(response, code=ErrorCode.ANALYSIS_FAILED.value, status=422)
    assert detail["details"]["cause_code"] == ErrorCode.CORRUPT_PDF.value


def test_an_unknown_identifier_is_a_not_found_envelope(client: TestClient) -> None:
    response = client.get(f"{API_PREFIX}/analyses/deadbeefdeadbeef")

    detail = assert_error_envelope(response, code=ErrorCode.ANALYSIS_NOT_FOUND.value, status=404)
    assert detail["request_id"]


@pytest.mark.parametrize("analysis_id", ["short", "has space", "../etc/passwd", "a" * 65])
def test_a_malformed_identifier_never_reaches_the_store(
    client: TestClient, analysis_id: str
) -> None:
    response = client.get(f"{API_PREFIX}/analyses/{analysis_id}")

    assert response.status_code in {404, 422}
    assert response.json()["error"]["code"] in {
        ErrorCode.VALIDATION_ERROR.value,
        ErrorCode.ANALYSIS_NOT_FOUND.value,
    }


# ------------------------------------------------------------------- delete
def test_delete_removes_the_analysis_immediately(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    created = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    )
    analysis_id = created.json()["analysis_id"]
    assert client.get(f"{API_PREFIX}/analyses/{analysis_id}").status_code == 200

    deleted = client.delete(f"{API_PREFIX}/analyses/{analysis_id}")

    assert deleted.status_code == 204
    assert deleted.content == b""
    assert_error_envelope(
        client.get(f"{API_PREFIX}/analyses/{analysis_id}"),
        code=ErrorCode.ANALYSIS_NOT_FOUND.value,
        status=404,
    )
    assert_error_envelope(
        client.delete(f"{API_PREFIX}/analyses/{analysis_id}"),
        code=ErrorCode.ANALYSIS_NOT_FOUND.value,
        status=404,
    )


def test_delete_also_removes_the_reports(
    client: TestClient, make_pdf_bytes: MakePdf, turkish_cv_text: str, turkish_job_text: str
) -> None:
    created = create_analysis(
        client, cv_bytes=make_pdf_bytes(turkish_cv_text, 2), job_text=turkish_job_text
    )
    analysis_id = created.json()["analysis_id"]
    assert client.get(f"{API_PREFIX}/analyses/{analysis_id}/reports/json").status_code == 200

    client.delete(f"{API_PREFIX}/analyses/{analysis_id}")

    assert client.get(f"{API_PREFIX}/analyses/{analysis_id}/reports/json").status_code == 404
    assert client.get(f"{API_PREFIX}/analyses/{analysis_id}/reports/pdf").status_code == 404
