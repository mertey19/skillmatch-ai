"""Project relevance: the two-signal formula, the overlap set and the caps."""

from __future__ import annotations

import pytest

from app.domain.enums import RequirementLevel, SkillCategory
from app.matching.project_matcher import (
    LEXICAL_SIMILARITY_TERM_CONFIDENCE,
    MAX_PROJECTS,
    SIMILARITY_WEIGHT,
    TECHNOLOGY_TERM_CONFIDENCE,
    TECHNOLOGY_WEIGHT,
    ProjectMatcher,
)
from app.nlp.embedding_service import EmbeddingService
from app.schemas.cv import ProjectEntry
from tests.fixtures.scoring_factories import job_skill, make_cv, make_job

_ORDER_SERVICE = ProjectEntry(
    name="Sipariş servisi",
    description="FastAPI ile sipariş yönetimi servisi geliştirdim; gecikme %30 azaldı.",
    technologies=["Python", "FastAPI", "PostgreSQL"],
    has_quantified_outcome=True,
    confidence=0.8,
)
_STATIC_BLOG = ProjectEntry(
    name="Blog",
    description="Statik blog sitesi hazırladım.",
    technologies=["HTML"],
    has_quantified_outcome=False,
    confidence=0.6,
)


def _job() -> object:
    return make_job(
        required=[
            job_skill("Python"),
            job_skill("FastAPI", category=SkillCategory.BACKEND),
            job_skill("Docker", category=SkillCategory.DEVOPS),
            job_skill("PostgreSQL", category=SkillCategory.DATABASES),
        ],
        responsibilities=["Python ve FastAPI ile sipariş servisleri geliştirmek"],
    )


# ------------------------------------------------------------------ formula
def test_score_is_the_documented_blend_of_similarity_and_overlap(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)

    result = matcher.match(make_cv(projects=[_ORDER_SERVICE, _STATIC_BLOG]), _job())  # type: ignore[arg-type]

    assert result.best_similarity is not None
    expected = 100.0 * (
        SIMILARITY_WEIGHT * embedding_service.calibrate(result.best_similarity)
        + TECHNOLOGY_WEIGHT * result.technology_overlap_ratio
    )
    assert SIMILARITY_WEIGHT + TECHNOLOGY_WEIGHT == 1.0
    assert result.score == pytest.approx(round(expected, 2), abs=0.01)


def test_technology_overlap_is_measured_against_the_required_skills(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)

    result = matcher.match(make_cv(projects=[_ORDER_SERVICE, _STATIC_BLOG]), _job())  # type: ignore[arg-type]

    # Three of the four required skills are used by a project.
    assert result.technology_overlap_ratio == pytest.approx(0.75)
    order_service = next(item for item in result.items if item.project_name == "Sipariş servisi")
    assert order_service.shared_technologies == ["FastAPI", "PostgreSQL", "Python"]
    assert order_service.has_quantified_outcome is True


def test_a_separator_free_spelling_still_counts_as_the_same_technology(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)
    project = ProjectEntry(
        name="Gerçek zamanlı panel",
        description="NodeJS tabanlı bir panel geliştirdim.",
        technologies=["NodeJS"],
        confidence=0.7,
    )
    job = make_job(
        required=[job_skill("Node.js", category=SkillCategory.BACKEND)],
        responsibilities=["Node.js servisleri geliştirmek"],
    )

    result = matcher.match(make_cv(projects=[project]), job)  # type: ignore[arg-type]

    assert result.items[0].shared_technologies == ["Node.js"]
    assert result.technology_overlap_ratio == 1.0


def test_preferred_skills_define_the_denominator_when_nothing_is_required(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)
    job = make_job(
        required=[],
        preferred=[
            job_skill("Python", level=RequirementLevel.PREFERRED),
            job_skill("Docker", level=RequirementLevel.PREFERRED, category=SkillCategory.DEVOPS),
        ],
        responsibilities=["Python servisleri geliştirmek"],
    )

    result = matcher.match(make_cv(projects=[_ORDER_SERVICE]), job)  # type: ignore[arg-type]

    assert result.technology_overlap_ratio == pytest.approx(0.5)


def test_a_posting_without_any_skill_disables_the_overlap_term(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)
    job = make_job(required=[], preferred=[], responsibilities=["Bir şeyler yapmak"])

    result = matcher.match(make_cv(projects=[_ORDER_SERVICE]), job)  # type: ignore[arg-type]

    assert result.technology_overlap_ratio == 0.0
    assert result.confidence == pytest.approx(
        round(SIMILARITY_WEIGHT * LEXICAL_SIMILARITY_TERM_CONFIDENCE, 4)
    )


# --------------------------------------------------------------- no projects
def test_a_cv_without_projects_disables_the_component(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)

    result = matcher.match(make_cv(projects=[]), _job())  # type: ignore[arg-type]

    assert result.has_projects is False
    assert result.score == 0.0
    assert result.confidence == 0.0
    assert result.items == []
    assert result.best_similarity is None


# --------------------------------------------------------------- confidence
def test_confidence_sums_the_available_term_trust(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)

    result = matcher.match(make_cv(projects=[_ORDER_SERVICE]), _job())  # type: ignore[arg-type]

    expected = (
        SIMILARITY_WEIGHT * LEXICAL_SIMILARITY_TERM_CONFIDENCE
        + TECHNOLOGY_WEIGHT * TECHNOLOGY_TERM_CONFIDENCE
    )
    assert result.confidence == pytest.approx(round(expected, 4))
    # The lexical fallback is trusted far less than the exact set intersection.
    assert LEXICAL_SIMILARITY_TERM_CONFIDENCE < TECHNOLOGY_TERM_CONFIDENCE


# ------------------------------------------------------------------ ordering
def test_items_are_ordered_by_similarity_with_a_stable_tie_break(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)

    result = matcher.match(make_cv(projects=[_STATIC_BLOG, _ORDER_SERVICE]), _job())  # type: ignore[arg-type]

    similarities = [item.similarity for item in result.items]
    assert similarities == sorted(similarities, reverse=True)
    assert result.items[0].project_name == "Sipariş servisi"
    assert result.best_similarity == max(similarities)


def test_only_the_first_projects_are_scored(embedding_service: EmbeddingService) -> None:
    projects = [
        ProjectEntry(
            name=f"Proje {index:02d}",
            description="Python ile küçük bir servis geliştirdim.",
            technologies=["Python"],
            confidence=0.5,
        )
        for index in range(MAX_PROJECTS + 7)
    ]
    matcher = ProjectMatcher(embedding_service=embedding_service)

    result = matcher.match(make_cv(projects=projects), _job())  # type: ignore[arg-type]

    assert len(result.items) == MAX_PROJECTS


def test_an_off_topic_project_scores_lower_than_an_on_topic_one(
    embedding_service: EmbeddingService,
) -> None:
    matcher = ProjectMatcher(embedding_service=embedding_service)

    on_topic = matcher.match(make_cv(projects=[_ORDER_SERVICE]), _job())  # type: ignore[arg-type]
    off_topic = matcher.match(make_cv(projects=[_STATIC_BLOG]), _job())  # type: ignore[arg-type]

    assert on_topic.score > off_topic.score
    assert on_topic.best_similarity is not None
    assert off_topic.best_similarity is not None
    assert on_topic.best_similarity > off_topic.best_similarity
