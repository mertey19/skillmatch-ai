"""Domain-keyword coverage: the availability gate, folding and fuzzy containment."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.matching.keyword_matcher import (
    KEYWORD_CONFIDENCE_SATURATION,
    MIN_JOB_KEYWORDS,
    KeywordMatcher,
    keyword_component_available,
)
from app.schemas.matching import KeywordCoverageResult
from tests.fixtures.scoring_factories import cv_skill, make_cv, make_job


def _match(
    settings: Settings,
    *,
    job_keywords: list[str],
    cv_keywords: list[str] | None = None,
    cv_text_keywords: list[str] | None = None,
    cv_skills: list[str] | None = None,
) -> KeywordCoverageResult:
    cv = make_cv(
        keywords=cv_keywords or [],
        skills=[cv_skill(name) for name in (cv_skills or [])],
    )
    job = make_job(domain_keywords=job_keywords)
    return KeywordMatcher(settings=settings).match(cv, job, cv_text_keywords or [])


# ------------------------------------------------------------ availability
def test_too_few_job_keywords_disables_the_component(settings: Settings) -> None:
    result = _match(
        settings,
        job_keywords=["mikroservis", "gözlemlenebilirlik"],
        cv_keywords=["mikroservis"],
    )

    assert len(["mikroservis", "gözlemlenebilirlik"]) < MIN_JOB_KEYWORDS
    assert result.confidence == 0.0
    assert keyword_component_available(result) is False
    # Nothing downstream may report a gap the component cannot substantiate.
    assert result.covered_keywords == []
    assert result.missing_keywords == []
    assert result.coverage_ratio == 0.0
    assert result.score == 0.0


def test_exactly_the_minimum_number_of_keywords_enables_the_component(
    settings: Settings,
) -> None:
    result = _match(
        settings,
        job_keywords=["mikroservis", "gözlemlenebilirlik", "olay tabanlı mimari"],
        cv_keywords=["mikroservis"],
    )

    assert keyword_component_available(result) is True
    assert result.confidence == pytest.approx(MIN_JOB_KEYWORDS / KEYWORD_CONFIDENCE_SATURATION)
    assert result.covered_keywords == ["mikroservis"]
    assert result.missing_keywords == ["gözlemlenebilirlik", "olay tabanlı mimari"]


def test_repeating_one_term_does_not_buy_availability(settings: Settings) -> None:
    result = _match(
        settings,
        job_keywords=["mikroservis", "Mikroservis", "MİKROSERVİS", "mikroservis "],
        cv_keywords=["mikroservis"],
    )

    # Four raw entries, one distinct topic.
    assert result.confidence == 0.0
    assert keyword_component_available(result) is False


def test_confidence_saturates_once_enough_terms_are_present(settings: Settings) -> None:
    many = [f"terim-{index}" for index in range(KEYWORD_CONFIDENCE_SATURATION + 4)]

    result = _match(settings, job_keywords=many, cv_keywords=[])

    assert result.confidence == 1.0
    assert result.coverage_ratio == 0.0
    assert result.score == 0.0
    assert len(result.missing_keywords) == len(many)


# ---------------------------------------------------------------- coverage
def test_coverage_ratio_and_score_follow_the_covered_fraction(
    settings: Settings,
) -> None:
    result = _match(
        settings,
        job_keywords=["mikroservis", "kubernetes", "ölçeklenebilirlik", "kafka"],
        cv_keywords=["mikroservis", "ölçeklenebilirlik"],
    )

    assert result.covered_keywords == ["mikroservis", "ölçeklenebilirlik"]
    assert result.missing_keywords == ["kubernetes", "kafka"]
    assert result.coverage_ratio == pytest.approx(0.5)
    assert result.score == pytest.approx(50.0)


def test_full_coverage_scores_one_hundred(settings: Settings) -> None:
    keywords = ["mikroservis", "kubernetes", "ölçeklenebilirlik"]

    result = _match(settings, job_keywords=keywords, cv_keywords=keywords)

    assert result.missing_keywords == []
    assert result.coverage_ratio == 1.0
    assert result.score == 100.0


def test_the_haystack_includes_extracted_terms_and_canonical_skills(
    settings: Settings,
) -> None:
    result = _match(
        settings,
        job_keywords=["mikroservis", "PostgreSQL", "olay tabanlı mimari"],
        cv_keywords=[],
        cv_text_keywords=["mikroservis"],
        cv_skills=["PostgreSQL"],
    )

    assert sorted(result.covered_keywords) == ["PostgreSQL", "mikroservis"]
    assert result.missing_keywords == ["olay tabanlı mimari"]


def test_matching_is_case_and_accent_insensitive(settings: Settings) -> None:
    result = _match(
        settings,
        job_keywords=["Ölçeklenebilirlik", "SÜREKLİ ENTEGRASYON", "gözlemlenebilirlik"],
        cv_keywords=["ölçeklenebilirlik", "sürekli entegrasyon", "gözlemlenebilirlik"],
    )

    assert result.coverage_ratio == 1.0
    # The posting's own spelling is what gets reported back.
    assert result.covered_keywords == [
        "Ölçeklenebilirlik",
        "SÜREKLİ ENTEGRASYON",
        "gözlemlenebilirlik",
    ]


def test_a_near_identical_cv_term_still_counts_as_covered(settings: Settings) -> None:
    result = _match(
        settings,
        job_keywords=["mikroservis mimarisi", "kafka", "grafana"],
        cv_keywords=["mikroservis mimarisi kurulumu"],
    )

    assert "mikroservis mimarisi" in result.covered_keywords


def test_an_unrelated_cv_term_does_not_cover_a_job_keyword(settings: Settings) -> None:
    result = _match(
        settings,
        job_keywords=["mikroservis", "kubernetes", "kafka"],
        cv_keywords=["restoran yönetimi", "müşteri ilişkileri"],
    )

    assert result.covered_keywords == []
    assert result.coverage_ratio == 0.0
    assert result.score == 0.0
    assert result.confidence > 0.0  # the measurement itself is valid


def test_the_result_is_deterministic(settings: Settings) -> None:
    arguments = {
        "job_keywords": ["mikroservis", "kubernetes", "kafka", "grafana"],
        "cv_keywords": ["mikroservis", "grafana"],
    }

    first = _match(settings, **arguments)  # type: ignore[arg-type]
    second = _match(settings, **arguments)  # type: ignore[arg-type]

    assert first.model_dump() == second.model_dump()
