"""The JSON and PDF exports: what they contain and what they must never contain."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from app.core.config import Settings
from app.domain.enums import SkillMatchStatus
from app.matching.explanation_generator import ExplanationGenerator
from app.matching.score_calculator import ScoreCalculator
from app.recommendations.recommendation_engine import RecommendationEngine
from app.reports.json_report import REPORT_VERSION, build_json_report
from app.reports.pdf_report import render_pdf_report
from app.schemas.analysis import AnalysisResult
from app.schemas.reports import JsonReport
from tests.fixtures.scoring_factories import (
    cv_skill,
    job_skill,
    make_analysis_result,
    make_cv,
    make_education_result,
    make_experience_result,
    make_job,
    make_keyword_result,
    make_project_result,
    make_semantic_result,
    make_skill_match,
    make_skill_report,
)

#: Only ever placed inside the CV's section content, never in a match result.
CV_SENTINEL = "GIZLIBELGEMETNI-42"

_PDF_MAGIC = b"%PDF"


def _analysis(settings: Settings, *, empty: bool = False) -> AnalysisResult:
    """A realistic finished analysis, or a deliberately empty one."""
    skills = (
        make_skill_report()
        if empty
        else make_skill_report(
            matched_required=[make_skill_match("Python"), make_skill_match("FastAPI")],
            partial_required=[
                make_skill_match("Docker", status=SkillMatchStatus.PARTIAL, confidence=0.6)
            ],
            missing_required=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
            matched_preferred=[make_skill_match("Go")],
            missing_preferred=[make_skill_match("Rust", status=SkillMatchStatus.MISSING)],
            additional_cv_skills=[make_skill_match("Elixir")],
        )
    )
    parts = {
        "semantic": make_semantic_result(),
        "skills": skills,
        "experience": make_experience_result(),
        "education": make_education_result(),
        "keywords": make_keyword_result(),
        "projects": make_project_result(),
    }
    breakdown = ScoreCalculator(settings).calculate(**parts)  # type: ignore[arg-type]
    cv = make_cv(
        summary=f"Backend geliştiricisiyim. {CV_SENTINEL}",
        skills=[cv_skill("Python"), cv_skill("FastAPI")],
    )
    job = make_job(required=[job_skill("Python")])
    explanation = ExplanationGenerator().generate(breakdown=breakdown, cv=cv, job=job, **parts)  # type: ignore[arg-type]
    scoring = {key: value for key, value in parts.items() if key != "semantic"}
    recommendations = RecommendationEngine(settings).generate(
        breakdown=breakdown, cv=cv, job=job, **scoring
    )
    return make_analysis_result(
        breakdown=breakdown,
        skills=skills,
        explanation=explanation,
        recommendations=recommendations,
        cv=cv,
        job=job,
    )


# --------------------------------------------------------------- json report
def test_json_report_copies_the_analysis_without_recomputing_it(
    settings: Settings,
) -> None:
    result = _analysis(settings)

    report = build_json_report(result, settings=settings)

    assert isinstance(report, JsonReport)
    assert report.report_version == REPORT_VERSION
    assert report.score.overall_score == result.score.overall_score
    assert report.score.model_dump() == result.score.model_dump()
    assert report.skills.model_dump() == result.skills.model_dump()
    assert report.recommendations.model_dump() == result.recommendations.model_dump()
    assert report.explanation.model_dump() == result.explanation.model_dump()
    assert report.metadata.analysis_id == result.analysis_id


def test_json_report_never_carries_the_parsed_documents(settings: Settings) -> None:
    result = _analysis(settings)

    report = build_json_report(result, settings=settings)

    assert "cv" not in JsonReport.model_fields
    assert "job" not in JsonReport.model_fields
    assert "semantic" not in JsonReport.model_fields
    payload = json.dumps(report.model_dump(mode="json"), ensure_ascii=False)
    assert CV_SENTINEL in json.dumps(result.model_dump(mode="json"), ensure_ascii=False)
    assert CV_SENTINEL not in payload
    for forbidden in ('"cv_text"', '"job_text"', '"raw_text"', '"sections"'):
        assert forbidden not in payload


def test_json_report_declares_that_no_raw_text_is_included(settings: Settings) -> None:
    result = _analysis(settings)

    report = build_json_report(result, settings=settings)

    assert report.privacy.raw_text_included is False
    assert report.privacy.pii_redacted is settings.redact_pii_in_reports
    assert "ham metni" in report.privacy.statement_tr
    assert "raw text" in report.privacy.statement_en
    assert "işe alım kararı yerine" in report.disclaimer_tr


def test_the_privacy_notice_warns_when_masking_is_switched_off(
    settings: Settings,
) -> None:
    result = _analysis(settings)
    unmasked = Settings(redact_pii_in_reports=False)

    report = build_json_report(result, settings=unmasked)

    assert report.privacy.pii_redacted is False
    assert "REDACT_PII_IN_REPORTS=false" in report.privacy.statement_tr
    assert "gözden geçirin" in report.privacy.statement_tr
    assert "review the content" in report.privacy.statement_en


def test_the_report_is_stamped_with_a_timezone_aware_generation_time(
    settings: Settings,
) -> None:
    before = datetime.now(UTC)

    report = build_json_report(_analysis(settings), settings=settings)

    assert report.generated_at.tzinfo is not None
    assert before <= report.generated_at <= datetime.now(UTC)


def test_two_reports_of_one_analysis_agree_on_every_number(
    settings: Settings,
) -> None:
    result = _analysis(settings)

    first = build_json_report(result, settings=settings)
    second = build_json_report(result, settings=settings)

    excluded = {"generated_at"}
    assert first.model_dump(exclude=excluded) == second.model_dump(exclude=excluded)


# ---------------------------------------------------------------- pdf report
def test_pdf_report_starts_with_the_pdf_magic_bytes(settings: Settings) -> None:
    report = build_json_report(_analysis(settings), settings=settings)

    payload = render_pdf_report(report, settings=settings)

    assert isinstance(payload, bytes)
    assert payload.startswith(_PDF_MAGIC)
    assert payload.rstrip().endswith(b"%%EOF")
    assert len(payload) > 2_000


def test_pdf_report_renders_an_analysis_with_no_matches_at_all(
    settings: Settings,
) -> None:
    report = build_json_report(_analysis(settings, empty=True), settings=settings)

    payload = render_pdf_report(report, settings=settings)

    assert payload.startswith(_PDF_MAGIC)
    assert report.skills.required_total == 0
    assert report.score.components_without_data


def test_pdf_report_size_grows_with_the_amount_of_content(
    settings: Settings,
) -> None:
    rich = build_json_report(_analysis(settings), settings=settings)
    sparse = build_json_report(_analysis(settings, empty=True), settings=settings)

    assert len(render_pdf_report(rich, settings=settings)) > len(
        render_pdf_report(sparse, settings=settings)
    )


def test_pdf_report_contains_no_raw_document_text(settings: Settings) -> None:
    report = build_json_report(_analysis(settings), settings=settings)

    payload = render_pdf_report(report, settings=settings)

    # The sentinel only ever lived in ParsedCV.sections, which the report drops.
    assert CV_SENTINEL.encode("utf-8") not in payload
    assert CV_SENTINEL.encode("utf-16-be") not in payload


@pytest.mark.parametrize("redact", [True, False])
def test_pdf_report_renders_under_both_privacy_settings(settings: Settings, redact: bool) -> None:
    active = Settings(redact_pii_in_reports=redact)
    report = build_json_report(_analysis(settings), settings=active)

    payload = render_pdf_report(report, settings=active)

    assert payload.startswith(_PDF_MAGIC)
    assert report.privacy.pii_redacted is redact
