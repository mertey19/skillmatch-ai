"""Weighted aggregation, missing-data redistribution and the weight contract."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_MATCHING_WEIGHTS, Settings
from app.domain.enums import (
    EducationFitVerdict,
    ExperienceFitVerdict,
    MatchLevel,
    ScoreComponent,
    SkillMatchStatus,
)
from app.matching.score_calculator import (
    MISSING_ITEM_CERTAINTY,
    PARTIAL_ITEM_CERTAINTY,
    RELIABLE_REQUIREMENT_COUNT,
    ScoreCalculator,
)
from app.schemas.matching import MatchScoreBreakdown
from tests.fixtures.scoring_factories import (
    make_education_result,
    make_experience_result,
    make_keyword_result,
    make_project_result,
    make_semantic_result,
    make_skill_match,
    make_skill_report,
)


def _breakdown(calculator: ScoreCalculator, **overrides: object) -> MatchScoreBreakdown:
    """Score a fully available component set, overriding one part at a time."""
    parts: dict[str, object] = {
        "semantic": make_semantic_result(),
        "skills": make_skill_report(matched_required=[make_skill_match("Python")]),
        "experience": make_experience_result(),
        "education": make_education_result(),
        "keywords": make_keyword_result(),
        "projects": make_project_result(),
    }
    parts.update(overrides)
    return calculator.calculate(**parts)  # type: ignore[arg-type]


# ------------------------------------------------------------ weight contract
def test_default_weights_sum_to_one() -> None:
    total = sum(DEFAULT_MATCHING_WEIGHTS.values())
    assert total == pytest.approx(1.0, abs=1e-12)
    assert set(DEFAULT_MATCHING_WEIGHTS) == set(ScoreComponent)


def test_settings_reject_weights_that_do_not_sum_to_one() -> None:
    skewed = dict(DEFAULT_MATCHING_WEIGHTS)
    skewed[ScoreComponent.EDUCATION] = 0.30  # 0.08 -> 0.30, total becomes 1.22

    with pytest.raises(ValidationError) as excinfo:
        Settings(matching_weights=skewed)

    assert "must sum to 1.0" in str(excinfo.value)


def test_settings_reject_unknown_and_missing_weight_keys() -> None:
    incomplete = {
        key: value
        for key, value in DEFAULT_MATCHING_WEIGHTS.items()
        if key != ScoreComponent.EDUCATION
    }

    with pytest.raises(ValidationError) as excinfo:
        Settings(matching_weights=incomplete)

    assert "key mismatch" in str(excinfo.value)
    assert ScoreComponent.EDUCATION.value in str(excinfo.value)


def test_settings_reject_negative_weight() -> None:
    negative = dict(DEFAULT_MATCHING_WEIGHTS)
    negative[ScoreComponent.EDUCATION] = -0.08
    negative[ScoreComponent.EXPERIENCE] = 0.31

    with pytest.raises(ValidationError) as excinfo:
        Settings(matching_weights=negative)

    assert "non-negative" in str(excinfo.value)


# ---------------------------------------------------------- skill sub-scores
def test_required_skill_score_is_unavailable_without_requirements(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)

    score, confidence, available = calculator.required_skill_score(make_skill_report())

    assert (score, confidence, available) == (0.0, 0.0, False)


def test_required_skill_score_all_matched_is_full_marks(settings: Settings) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        matched_required=[
            make_skill_match(name) for name in ("Python", "FastAPI", "Docker", "Git", "SQL")
        ]
    )

    score, confidence, available = calculator.required_skill_score(report)

    assert score == 100.0
    assert confidence == 1.0
    assert available is True


def test_required_skill_score_all_missing_scores_zero_but_stays_certain(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        missing_required=[
            make_skill_match(name, status=SkillMatchStatus.MISSING)
            for name in ("Kubernetes", "Terraform", "Go", "Kafka", "Redis")
        ]
    )

    score, confidence, available = calculator.required_skill_score(report)

    assert score == 0.0
    # Being sure a skill is absent is itself a measurement.
    assert confidence == pytest.approx(MISSING_ITEM_CERTAINTY, abs=1e-9)
    assert available is True


def test_required_skill_score_half_partial_uses_the_status_factor(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        matched_required=[make_skill_match("Python"), make_skill_match("Docker")],
        partial_required=[
            make_skill_match("Kubernetes", status=SkillMatchStatus.PARTIAL, confidence=0.6),
            make_skill_match("Redis", status=SkillMatchStatus.PARTIAL, confidence=0.6),
        ],
    )

    score, confidence, available = calculator.required_skill_score(report)

    # (1.0 + 1.0 + 0.5*0.6 + 0.5*0.6) / 4 * 100
    assert score == pytest.approx(65.0, abs=1e-9)
    expected_certainty = (1.0 + 1.0 + 2 * PARTIAL_ITEM_CERTAINTY) / 4
    count_factor = 4 / RELIABLE_REQUIREMENT_COUNT
    assert confidence == pytest.approx(expected_certainty * count_factor, abs=1e-4)
    assert available is True


def test_preferred_skill_score_uses_the_preferred_buckets_only(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        missing_preferred=[make_skill_match("Go", status=SkillMatchStatus.MISSING)],
    )

    required_score, _, required_available = calculator.required_skill_score(report)
    preferred_score, _, preferred_available = calculator.preferred_skill_score(report)

    assert (required_score, required_available) == (100.0, True)
    assert (preferred_score, preferred_available) == (0.0, True)


# ------------------------------------------------------- weight distribution
def test_all_components_available_keeps_the_nominal_weights(settings: Settings) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        matched_preferred=[make_skill_match("Go")],
    )

    breakdown = _breakdown(calculator, skills=report)

    assert breakdown.components_without_data == []
    for component in ScoreComponent:
        assert breakdown.weights_used[component.value] == pytest.approx(
            settings.weight_of(component), abs=1e-6
        )


def test_unavailable_education_redistributes_weight_proportionally(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        matched_preferred=[make_skill_match("Go")],
    )

    breakdown = _breakdown(
        calculator,
        skills=report,
        education=make_education_result(
            verdict=EducationFitVerdict.NOT_REQUIRED, score=0.0, confidence=0.0
        ),
    )

    weights = breakdown.weights_used
    assert breakdown.components_without_data == [ScoreComponent.EDUCATION]
    assert weights[ScoreComponent.EDUCATION.value] == 0.0
    assert sum(weights.values()) == pytest.approx(1.0, abs=1e-9)

    # Every surviving component is scaled by the same factor, so all pairwise
    # ratios are exactly the nominal ones.
    available_nominal = 1.0 - settings.weight_of(ScoreComponent.EDUCATION)
    for component in ScoreComponent:
        if component is ScoreComponent.EDUCATION:
            continue
        expected = settings.weight_of(component) / available_nominal
        assert weights[component.value] == pytest.approx(expected, abs=1e-5)

    ratio = (
        weights[ScoreComponent.SEMANTIC_SIMILARITY.value] / weights[ScoreComponent.EXPERIENCE.value]
    )
    nominal_ratio = settings.weight_of(ScoreComponent.SEMANTIC_SIMILARITY) / settings.weight_of(
        ScoreComponent.EXPERIENCE
    )
    assert ratio == pytest.approx(nominal_ratio, rel=1e-5)


def test_several_unavailable_components_still_sum_to_one(settings: Settings) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(matched_required=[make_skill_match("Python")])

    breakdown = _breakdown(
        calculator,
        skills=report,  # no preferred bucket -> preferred component unavailable
        education=make_education_result(
            verdict=EducationFitVerdict.UNDETERMINED, score=0.0, confidence=0.0
        ),
        keywords=make_keyword_result(covered=[], missing=[], confidence=0.0),
        projects=make_project_result(score=0.0, confidence=0.0, has_projects=False),
    )

    assert set(breakdown.components_without_data) == {
        ScoreComponent.PREFERRED_SKILLS,
        ScoreComponent.EDUCATION,
        ScoreComponent.KEYWORD_COVERAGE,
        ScoreComponent.PROJECT_RELEVANCE,
    }
    assert sum(breakdown.weights_used.values()) == pytest.approx(1.0, abs=1e-9)
    for component in breakdown.components_without_data:
        assert breakdown.weights_used[component.value] == 0.0


def test_all_components_unavailable_scores_zero_without_raising(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)

    breakdown = calculator.calculate(
        semantic=make_semantic_result(
            calibrated_score=0.0, confidence=0.0, comparisons_made=0, aggregate_similarity=0.0
        ),
        skills=make_skill_report(),
        experience=make_experience_result(
            verdict=ExperienceFitVerdict.NOT_REQUIRED,
            score=0.0,
            confidence=0.0,
            required_years=None,
            detected_months=None,
        ),
        education=make_education_result(
            verdict=EducationFitVerdict.NOT_REQUIRED, score=0.0, confidence=0.0
        ),
        keywords=make_keyword_result(covered=[], missing=[], confidence=0.0),
        projects=make_project_result(score=0.0, confidence=0.0, has_projects=False),
    )

    assert breakdown.overall_score == 0.0
    assert breakdown.overall_confidence == 0.0
    assert breakdown.match_level is MatchLevel.LOW
    assert set(breakdown.components_without_data) == set(ScoreComponent)
    assert set(breakdown.weights_used.values()) == {0.0}
    assert all(not sub.data_available for sub in breakdown.sub_scores)


def test_excluded_component_explanation_states_it_was_dropped(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)

    breakdown = _breakdown(
        calculator,
        education=make_education_result(
            verdict=EducationFitVerdict.NOT_REQUIRED,
            score=0.0,
            confidence=0.0,
            explanation="İlan belirli bir eğitim seviyesi istemiyor.",
        ),
    )

    education = next(
        sub for sub in breakdown.sub_scores if sub.component is ScoreComponent.EDUCATION
    )
    assert education.data_available is False
    assert education.weight == 0.0
    assert "puanlamaya dahil edilmedi" in education.explanation
    assert "etkin ağırlığı 0" in education.explanation


# ---------------------------------------------------------------- arithmetic
def test_overall_score_equals_the_weighted_sum_of_sub_scores(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        matched_required=[make_skill_match("Python"), make_skill_match("FastAPI")],
        missing_required=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
        matched_preferred=[make_skill_match("Go")],
    )

    breakdown = _breakdown(
        calculator,
        skills=report,
        semantic=make_semantic_result(calibrated_score=71.5),
        experience=make_experience_result(score=88.0),
        education=make_education_result(score=75.0),
        projects=make_project_result(score=42.5),
    )

    manual = sum(sub.score * sub.weight for sub in breakdown.sub_scores)
    assert breakdown.overall_score == pytest.approx(round(manual, 2), abs=0.01)
    assert breakdown.match_level is MatchLevel.from_score(breakdown.overall_score)


def test_overall_confidence_is_the_weighted_confidence_of_usable_components(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        matched_preferred=[make_skill_match("Go")],
    )

    breakdown = _breakdown(
        calculator,
        skills=report,
        education=make_education_result(
            verdict=EducationFitVerdict.NOT_REQUIRED, score=0.0, confidence=0.0
        ),
    )

    manual = sum(sub.confidence * sub.weight for sub in breakdown.sub_scores if sub.data_available)
    assert breakdown.overall_confidence == pytest.approx(round(manual, 4), abs=1e-4)
    # The dropped component must not drag the confidence down.
    assert breakdown.overall_confidence > 0.0


def test_unavailable_component_keeps_its_measured_score_but_earns_no_points(
    settings: Settings,
) -> None:
    calculator = ScoreCalculator(settings)

    with_projects = _breakdown(calculator, projects=make_project_result(score=90.0))
    without_projects = _breakdown(
        calculator,
        projects=make_project_result(score=90.0, confidence=0.0, has_projects=False),
    )

    dropped = next(
        sub
        for sub in without_projects.sub_scores
        if sub.component is ScoreComponent.PROJECT_RELEVANCE
    )
    assert dropped.score == 90.0  # measurement preserved for transparency
    assert dropped.weight == 0.0  # but it contributes nothing
    assert dropped.weighted_points == 0.0
    assert with_projects.overall_score != without_projects.overall_score


def test_sub_scores_cover_every_component_exactly_once(settings: Settings) -> None:
    calculator = ScoreCalculator(settings)

    breakdown = _breakdown(calculator)

    components = [sub.component for sub in breakdown.sub_scores]
    assert sorted(components, key=lambda item: item.value) == sorted(
        ScoreComponent, key=lambda item: item.value
    )
    assert len(components) == len(set(components))
    for sub in breakdown.sub_scores:
        assert breakdown.score_of(sub.component) == sub.score
        assert sub.label_tr and sub.label_en and sub.label_tr != sub.label_en
