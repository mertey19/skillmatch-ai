"""The piecewise experience curve, its verdicts and the missing-data protocol."""

from __future__ import annotations

import pytest

from app.domain.enums import ExperienceFitVerdict
from app.matching.experience_matcher import (
    DETECTION_CONFIDENCE_WEIGHT,
    EXCEEDS_RATIO,
    INTERNSHIP_WEIGHT,
    MIN_AVAILABLE_CONFIDENCE,
    RELEVANCE_ADJUSTMENT_POINTS,
    REQUIREMENT_CONFIDENCE_WEIGHT,
    ExperienceMatcher,
)
from app.nlp.embedding_service import EmbeddingService
from app.schemas.cv import ExperienceSummary
from app.schemas.job import ExperienceRequirement
from app.schemas.matching import ExperienceMatchResult
from tests.fixtures.scoring_factories import make_cv, make_experience_entry, make_job


def _summary(
    *,
    professional: int | None = 36,
    internship: int = 0,
    total: int | None = None,
    confidence: float = 0.9,
    determinable: bool = True,
) -> ExperienceSummary:
    return ExperienceSummary(
        total_months=total if total is not None else ((professional or 0) + internship),
        professional_months=professional,
        internship_months=internship,
        entries_with_dates=1 if determinable else 0,
        entries_without_dates=0 if determinable else 2,
        confidence=confidence,
        is_determinable=determinable,
    )


def _run(
    embedding_service: EmbeddingService,
    *,
    summary: ExperienceSummary | None = None,
    min_years: float | None = 3.0,
    is_specified: bool = True,
    requirement_confidence: float = 0.9,
    experiences: list[object] | None = None,
    responsibilities: list[str] | None = None,
) -> ExperienceMatchResult:
    cv = make_cv(
        experiences=experiences or [],  # type: ignore[arg-type]
        experience_summary=summary or _summary(),
    )
    job = make_job(
        experience_requirement=ExperienceRequirement(
            min_years=min_years,
            is_specified=is_specified,
            confidence=requirement_confidence,
            raw_text="en az 3 yıl deneyim",
        ),
        responsibilities=responsibilities or [],
    )
    return ExperienceMatcher(embedding_service=embedding_service).match(cv, job)


# ------------------------------------------------------------------- curve
@pytest.mark.parametrize(
    ("professional_months", "expected_score", "expected_verdict"),
    [
        (45, 100.0, ExperienceFitVerdict.EXCEEDS),
        (36, 100.0, ExperienceFitVerdict.MEETS),
        (27, 77.5, ExperienceFitVerdict.PARTIAL),
        (18, 55.0, ExperienceFitVerdict.PARTIAL),
        (9, 27.5, ExperienceFitVerdict.INSUFFICIENT),
        (0, 0.0, ExperienceFitVerdict.INSUFFICIENT),
    ],
)
def test_duration_ratio_maps_onto_the_documented_curve(
    embedding_service: EmbeddingService,
    professional_months: int,
    expected_score: float,
    expected_verdict: ExperienceFitVerdict,
) -> None:
    result = _run(embedding_service, summary=_summary(professional=professional_months))

    assert result.score == pytest.approx(expected_score, abs=1e-9)
    assert result.verdict is expected_verdict
    assert result.detected_months == professional_months
    assert result.required_years == 3.0


def test_the_curve_is_continuous_at_the_half_ratio_breakpoint(
    embedding_service: EmbeddingService,
) -> None:
    just_below = _run(embedding_service, summary=_summary(professional=17))
    exactly_half = _run(embedding_service, summary=_summary(professional=18))

    assert exactly_half.score == 55.0
    assert just_below.score < exactly_half.score
    assert just_below.score == pytest.approx(round(110.0 * (17 / 36), 2), abs=1e-9)


def test_exceeding_the_requirement_never_scores_above_a_perfect_match(
    embedding_service: EmbeddingService,
) -> None:
    meets = _run(embedding_service, summary=_summary(professional=36))
    far_beyond = _run(embedding_service, summary=_summary(professional=240))

    assert meets.score == far_beyond.score == 100.0
    assert far_beyond.verdict is ExperienceFitVerdict.EXCEEDS
    assert EXCEEDS_RATIO <= 240 / 36


# -------------------------------------------------------------- internships
def test_internship_time_counts_at_half_weight_and_is_reported_separately(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        summary=_summary(professional=12, internship=12, total=24),
    )

    # effective = 12 + 0.5 * 12 = 18 months against a 36 month requirement.
    assert INTERNSHIP_WEIGHT == 0.5
    assert result.score == 55.0
    assert result.detected_months == 12
    assert result.internship_months == 12
    assert "staj hariç" in result.explanation
    assert "1,5 yıl" in result.explanation


def test_overlapping_internship_cannot_inflate_the_effective_duration(
    embedding_service: EmbeddingService,
) -> None:
    # The internship ran inside the full-time job, so the merged total is 24.
    overlapping = _run(
        embedding_service,
        summary=_summary(professional=24, internship=12, total=24),
    )
    disjoint = _run(
        embedding_service,
        summary=_summary(professional=24, internship=12, total=36),
    )

    # 24 + 0.5*12 = 30 would be the naive figure; the merged total caps it at 24.
    assert overlapping.score == pytest.approx(70.0, abs=1e-9)  # ratio 24/36
    assert disjoint.score == pytest.approx(85.0, abs=1e-9)  # ratio 30/36
    assert overlapping.detected_months == disjoint.detected_months == 24


# ------------------------------------------------------------ missing data
def test_a_posting_without_a_duration_is_reported_as_not_required(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(embedding_service, is_specified=False, min_years=None)

    assert result.verdict is ExperienceFitVerdict.NOT_REQUIRED
    assert result.score == 0.0
    assert result.confidence == 0.0  # the "no data" flag for the score calculator
    assert result.required_years is None
    assert "puanlamaya dahil edilmedi" in result.explanation


def test_a_zero_year_requirement_is_treated_as_no_requirement(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(embedding_service, min_years=0.0, is_specified=True)

    assert result.verdict is ExperienceFitVerdict.NOT_REQUIRED
    assert result.score == 0.0
    assert result.confidence == 0.0


def test_undeterminable_experience_is_never_reported_as_zero_years(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        summary=_summary(professional=None, total=None, confidence=0.0, determinable=False),
    )

    assert result.verdict is ExperienceFitVerdict.UNDETERMINED
    assert "tespit edilemedi" in result.explanation
    assert "0 yıl" not in result.explanation
    assert "0 ay" not in result.explanation
    assert result.detected_years is None
    assert result.detected_months is None
    assert result.internship_months is None
    assert result.score == 0.0
    assert result.confidence == 0.0


def test_a_determinable_zero_duration_is_scored_not_dropped(
    embedding_service: EmbeddingService,
) -> None:
    """A candidate with no experience is a real verdict; unparseable dates are not."""
    result = _run(embedding_service, summary=_summary(professional=0, total=0))

    assert result.verdict is ExperienceFitVerdict.INSUFFICIENT
    assert result.score == 0.0
    assert result.confidence > 0.0


# -------------------------------------------------------------- relevance
def test_relevant_history_raises_the_score_within_the_documented_bound(
    embedding_service: EmbeddingService,
) -> None:
    baseline = _run(embedding_service, summary=_summary(professional=18))
    on_topic = _run(
        embedding_service,
        summary=_summary(professional=18),
        experiences=[
            make_experience_entry(
                description="Python ile REST API servisleri geliştirdim ve testlerini yazdım."
            )
        ],
        responsibilities=["Python ile REST API servisleri geliştirmek"],
    )

    assert on_topic.relevant_experience_similarity is not None
    assert on_topic.score > baseline.score
    assert abs(on_topic.score - baseline.score) <= RELEVANCE_ADJUSTMENT_POINTS + 1e-9
    assert "benzerliği puanı" in on_topic.explanation


def test_unrelated_history_costs_at_most_the_documented_penalty(
    embedding_service: EmbeddingService,
) -> None:
    baseline = _run(embedding_service, summary=_summary(professional=18))
    off_topic = _run(
        embedding_service,
        summary=_summary(professional=18),
        experiences=[
            make_experience_entry(
                title="Garson",
                description="Restoran siparişlerini aldım ve masa düzenini yönettim.",
            )
        ],
        responsibilities=["Kubernetes kümelerini yönetmek ve Terraform modülleri yazmak"],
    )

    assert off_topic.score == pytest.approx(baseline.score - RELEVANCE_ADJUSTMENT_POINTS, abs=1e-9)
    assert "düşürdü" in off_topic.explanation


def test_relevance_is_not_applied_when_the_posting_lists_no_responsibilities(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        summary=_summary(professional=18),
        experiences=[make_experience_entry()],
        responsibilities=[],
    )

    assert result.relevant_experience_similarity is None
    assert result.score == 55.0


# ------------------------------------------------------------- confidence
def test_confidence_blends_both_sides_and_never_reaches_the_no_data_flag(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        summary=_summary(professional=36, confidence=0.8),
        requirement_confidence=0.5,
    )

    expected = DETECTION_CONFIDENCE_WEIGHT * 0.8 + REQUIREMENT_CONFIDENCE_WEIGHT * 0.5
    assert result.confidence == pytest.approx(expected, abs=1e-4)

    weak = _run(
        embedding_service,
        summary=_summary(professional=36, confidence=0.0),
        requirement_confidence=0.0,
    )
    assert weak.confidence == MIN_AVAILABLE_CONFIDENCE
    assert weak.confidence > 0.0
