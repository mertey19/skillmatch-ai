"""Every sentence of the narrative must be traceable to a computed number."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.domain.enums import (
    EducationFitVerdict,
    ExperienceFitVerdict,
    ScoreComponent,
    SkillMatchStatus,
)
from app.matching.explanation_generator import (
    LOW_CONFIDENCE_THRESHOLD,
    MATCH_LEVEL_LABELS_TR,
    MAX_GAPS,
    MAX_STRENGTHS,
    TOP_ITEM_LIMIT,
    ExplanationGenerator,
)
from app.matching.score_calculator import COMPONENT_LABELS, ScoreCalculator
from app.schemas.matching import (
    MatchExplanation,
    MatchScoreBreakdown,
    ProjectRelevanceItem,
    ProjectRelevanceResult,
)
from tests.fixtures.scoring_factories import (
    job_skill,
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


def _generate(
    settings: Settings, **overrides: object
) -> tuple[MatchScoreBreakdown, MatchExplanation]:
    parts: dict[str, object] = {
        "semantic": make_semantic_result(),
        "skills": make_skill_report(
            matched_required=[make_skill_match("Python"), make_skill_match("FastAPI")],
            missing_required=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
            matched_preferred=[make_skill_match("Go")],
        ),
        "experience": make_experience_result(),
        "education": make_education_result(),
        "keywords": make_keyword_result(),
        "projects": make_project_result(),
    }
    parts.update(overrides)
    breakdown = ScoreCalculator(settings).calculate(**parts)  # type: ignore[arg-type]
    explanation = ExplanationGenerator().generate(
        breakdown=breakdown,
        cv=make_cv(summary="Backend geliştiricisiyim."),
        job=make_job(required=[job_skill("Python")]),
        **parts,  # type: ignore[arg-type]
    )
    return breakdown, explanation


# ------------------------------------------------------------------ summary
def test_summary_quotes_the_score_the_band_and_the_skill_counts(
    settings: Settings,
) -> None:
    breakdown, explanation = _generate(settings)

    assert f"{breakdown.overall_score:.1f}" in explanation.summary
    assert MATCH_LEVEL_LABELS_TR[breakdown.match_level] in explanation.summary
    assert "3 zorunlu yetkinlikten" in explanation.summary
    assert "2 tanesi CV'de doğrulandı" in explanation.summary
    assert "Python Backend Developer ilanı" in explanation.summary


def test_summary_says_so_when_no_component_had_data(settings: Settings) -> None:
    _, explanation = _generate(
        settings,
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

    assert "Hiçbir bileşen için yeterli veri bulunamadı" in explanation.summary
    assert "bir uyum ölçüsü olarak yorumlanmamalıdır" in explanation.summary
    assert explanation.top_contributors == []
    assert any("dağıtılacak ağırlık" in note for note in explanation.data_quality_notes)


def test_summary_names_the_components_that_were_dropped(settings: Settings) -> None:
    _, explanation = _generate(
        settings,
        education=make_education_result(
            verdict=EducationFitVerdict.NOT_REQUIRED, score=0.0, confidence=0.0
        ),
    )

    label = COMPONENT_LABELS[ScoreComponent.EDUCATION][0]
    assert f"1 bileşen ({label})" in explanation.summary


def test_summary_is_at_most_four_sentences(settings: Settings) -> None:
    _, explanation = _generate(settings)

    # Every sentence ends with a full stop; the generator caps the list at four.
    assert 2 <= explanation.summary.count(". ") + 1 <= 4


# ------------------------------------------------- contributors / detractors
def test_top_contributors_are_the_highest_weighted_points(settings: Settings) -> None:
    breakdown, explanation = _generate(settings)

    assert 0 < len(explanation.top_contributors) <= TOP_ITEM_LIMIT
    impacts = [item.impact for item in explanation.top_contributors]
    assert impacts == sorted(impacts, reverse=True)  # type: ignore[type-var]
    best = max(
        (sub for sub in breakdown.sub_scores if sub.data_available),
        key=lambda sub: sub.weighted_points,
    )
    assert explanation.top_contributors[0].component is best.component
    assert explanation.top_contributors[0].impact == pytest.approx(
        round(best.weighted_points, 2), abs=0.01
    )


def test_top_detractors_price_the_distance_to_a_perfect_component(
    settings: Settings,
) -> None:
    breakdown, explanation = _generate(settings)

    assert 0 < len(explanation.top_detractors) <= TOP_ITEM_LIMIT
    for item in explanation.top_detractors:
        assert item.impact is not None
        assert item.impact < 0.0
        sub = next(part for part in breakdown.sub_scores if part.component is item.component)
        assert item.impact == pytest.approx(-round((100.0 - sub.score) * sub.weight, 2), abs=0.01)


def test_a_perfect_analysis_has_no_detractors(settings: Settings) -> None:
    perfect = make_skill_report(
        matched_required=[make_skill_match("Python")],
        matched_preferred=[make_skill_match("Go")],
    )

    _, explanation = _generate(
        settings,
        skills=perfect,
        semantic=make_semantic_result(calibrated_score=100.0),
        experience=make_experience_result(score=100.0),
        education=make_education_result(score=100.0),
        keywords=make_keyword_result(covered=["a", "b", "c"], missing=[]),
        projects=make_project_result(score=100.0),
    )

    assert explanation.top_detractors == []
    assert explanation.gaps == []
    assert explanation.top_contributors


# ------------------------------------------------------------------- gaps
def test_each_missing_required_skill_gets_its_own_priced_gap(
    settings: Settings,
) -> None:
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        missing_required=[
            make_skill_match("Kafka", status=SkillMatchStatus.MISSING),
            make_skill_match("Redis", status=SkillMatchStatus.MISSING),
        ],
    )

    breakdown, explanation = _generate(settings, skills=report)

    titles = [item.title for item in explanation.gaps]
    assert "Eksik zorunlu yetkinlik: Kafka" in titles
    assert "Eksik zorunlu yetkinlik: Redis" in titles

    required = next(
        sub for sub in breakdown.sub_scores if sub.component is ScoreComponent.REQUIRED_SKILLS
    )
    unit = 100.0 * required.weight / report.required_total
    kafka = next(item for item in explanation.gaps if item.title.endswith("Kafka"))
    assert kafka.impact == pytest.approx(-round(unit, 2), abs=0.01)


def test_gaps_are_ordered_by_the_points_they_cost_and_capped(
    settings: Settings,
) -> None:
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        missing_required=[
            make_skill_match(name, status=SkillMatchStatus.MISSING)
            for name in ("Kafka", "Redis", "Terraform", "Go", "Rust", "Scala")
        ],
    )

    _, explanation = _generate(
        settings,
        skills=report,
        semantic=make_semantic_result(calibrated_score=20.0),
        projects=make_project_result(score=15.0),
    )

    assert len(explanation.gaps) <= MAX_GAPS
    impacts = [item.impact for item in explanation.gaps]
    assert impacts == sorted(impacts)  # type: ignore[type-var]


def test_keyword_gap_lists_the_terms_the_cv_never_uses(settings: Settings) -> None:
    keywords = make_keyword_result(
        covered=["mikroservis"],
        missing=["gözlemlenebilirlik", "olay tabanlı mimari", "yük testi"],
    )

    _, explanation = _generate(settings, keywords=keywords)

    keyword_gap = next(
        item for item in explanation.gaps if item.component is ScoreComponent.KEYWORD_COVERAGE
    )
    assert "CV'de geçmeyen terimler" in keyword_gap.detail
    assert "gözlemlenebilirlik" in keyword_gap.detail


def test_project_gap_counts_the_projects_without_a_measured_outcome(
    settings: Settings,
) -> None:
    projects = ProjectRelevanceResult(
        items=[
            ProjectRelevanceItem(project_name="A", similarity=0.4, has_quantified_outcome=False),
            ProjectRelevanceItem(project_name="B", similarity=0.3, has_quantified_outcome=False),
            ProjectRelevanceItem(project_name="C", similarity=0.2, has_quantified_outcome=True),
        ],
        best_similarity=0.4,
        technology_overlap_ratio=0.2,
        score=30.0,
        confidence=0.65,
        has_projects=True,
    )

    _, explanation = _generate(settings, projects=projects)

    project_gap = next(
        item for item in explanation.gaps if item.component is ScoreComponent.PROJECT_RELEVANCE
    )
    assert "3 projeden 2 tanesinde" in project_gap.detail


# ---------------------------------------------------------------- strengths
def test_matched_required_skills_are_reported_as_a_strength(
    settings: Settings,
) -> None:
    _, explanation = _generate(settings)

    strength = next(
        item for item in explanation.strengths if item.component is ScoreComponent.REQUIRED_SKILLS
    )
    assert "Python" in strength.detail
    assert "FastAPI" in strength.detail
    assert strength.impact is not None
    assert strength.impact > 0.0
    assert len(explanation.strengths) <= MAX_STRENGTHS


def test_extra_cv_skills_are_listed_without_claiming_they_earn_points(
    settings: Settings,
) -> None:
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        additional_cv_skills=[make_skill_match("Rust"), make_skill_match("Elixir")],
    )

    _, explanation = _generate(settings, skills=report)

    extras = next(
        item for item in explanation.strengths if item.title == "İlanda istenmeyen ek yetkinlikler"
    )
    assert extras.impact is None
    assert "puana katkı vermez" in extras.detail
    assert "Rust" in extras.detail


# ------------------------------------------------------------- data quality
def test_low_confidence_components_are_named_with_their_value(
    settings: Settings,
) -> None:
    breakdown, explanation = _generate(settings)

    low = [sub for sub in breakdown.sub_scores if sub.confidence < LOW_CONFIDENCE_THRESHOLD]
    assert len(explanation.low_confidence_areas) == len(low)
    for sub in low:
        assert any(area.startswith(sub.label_tr) for area in explanation.low_confidence_areas)


def test_the_lexical_fallback_is_disclosed_as_a_data_quality_note(
    settings: Settings,
) -> None:
    _, explanation = _generate(settings)

    assert any("yedek sözlüksel modelle" in note for note in explanation.data_quality_notes)


def test_undetermined_experience_and_education_are_disclosed(
    settings: Settings,
) -> None:
    _, explanation = _generate(
        settings,
        experience=make_experience_result(
            verdict=ExperienceFitVerdict.UNDETERMINED,
            score=0.0,
            confidence=0.0,
            detected_months=None,
        ),
        education=make_education_result(
            verdict=EducationFitVerdict.UNDETERMINED, score=0.0, confidence=0.0
        ),
    )

    notes = " ".join(explanation.data_quality_notes)
    assert "güvenilir bir deneyim süresi tespit edilemedi" in notes
    assert "eğitim bilgisi tespit edilemedi" in notes
    assert "Ağırlıkları kalan bileşenlere oranlarıyla dağıtıldı" in notes


def test_data_quality_notes_are_deduplicated(settings: Settings) -> None:
    _, explanation = _generate(settings)

    assert len(explanation.data_quality_notes) == len(set(explanation.data_quality_notes))


def test_generation_is_deterministic(settings: Settings) -> None:
    _, first = _generate(settings)
    _, second = _generate(settings)

    assert first.model_dump() == second.model_dump()
