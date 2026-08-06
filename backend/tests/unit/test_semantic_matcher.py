"""Section-level semantic comparison: renormalisation, confidence and views."""

from __future__ import annotations

import pytest

from app.domain.enums import EmbeddingBackendKind, EvidenceKind, RequirementLevel
from app.matching.semantic_matcher import (
    CONFIDENCE_BY_COMPARISONS,
    EXPERIENCE_WEIGHT,
    LEXICAL_CONFIDENCE_CAP,
    PROJECT_WEIGHT,
    SKILLS_CONTEXT_WEIGHT,
    SUMMARY_WEIGHT,
    TOP_PAIR_LIMIT,
    SemanticMatcher,
    build_experience_texts,
    build_job_technical_body,
    build_responsibility_texts,
    build_skills_context_text,
    clamp_similarity,
)
from app.nlp.embedding_service import EmbeddingService
from app.schemas.cv import ProjectEntry
from app.schemas.job import JobSection
from tests.fixtures.scoring_factories import (
    cv_skill,
    job_skill,
    make_cv,
    make_experience_entry,
    make_job,
)

_EVIDENCE = "Python ile üretim ortamında REST servisleri geliştirdim ve testlerini yazdım."
_RESPONSIBILITIES = [
    "Python ile REST API servisleri geliştirmek",
    "PostgreSQL veritabanı sorgularını optimize etmek",
]


def _rich_cv() -> object:
    return make_cv(
        summary="Python ve FastAPI ile mikroservis geliştiren bir backend geliştiricisiyim.",
        skills=[cv_skill("Python", evidence=_EVIDENCE), cv_skill("FastAPI")],
        experiences=[
            make_experience_entry(
                description=(
                    "- Python ile REST servisleri geliştirdim\n"
                    "- PostgreSQL sorgularını optimize ettim"
                )
            )
        ],
        projects=[
            ProjectEntry(
                name="Sipariş servisi",
                description="FastAPI ile sipariş yönetimi servisi geliştirdim.",
                technologies=["Python", "FastAPI"],
                confidence=0.8,
            )
        ],
    )


def _job() -> object:
    return make_job(
        required=[job_skill("Python"), job_skill("FastAPI")],
        responsibilities=list(_RESPONSIBILITIES),
    )


# --------------------------------------------------------------- aggregation
def test_four_comparisons_are_weighted_as_documented(
    embedding_service: EmbeddingService,
) -> None:
    matcher = SemanticMatcher(embedding_service=embedding_service)

    result = matcher.match(_rich_cv(), _job())  # type: ignore[arg-type]

    assert result.comparisons_made == 4
    assert result.summary_vs_job_similarity is not None
    assert result.experience_vs_responsibilities is not None
    assert result.projects_vs_responsibilities is not None
    assert result.skills_context_similarity is not None

    expected = (
        SUMMARY_WEIGHT * result.summary_vs_job_similarity
        + EXPERIENCE_WEIGHT * result.experience_vs_responsibilities
        + PROJECT_WEIGHT * result.projects_vs_responsibilities
        + SKILLS_CONTEXT_WEIGHT * result.skills_context_similarity
    )
    assert SUMMARY_WEIGHT + EXPERIENCE_WEIGHT + PROJECT_WEIGHT + SKILLS_CONTEXT_WEIGHT == 1.0
    assert result.aggregate_similarity == pytest.approx(expected, abs=1e-4)
    assert result.calibrated_score == pytest.approx(
        embedding_service.calibrated_score(result.aggregate_similarity), abs=0.05
    )


def test_missing_sections_renormalise_instead_of_costing_points(
    embedding_service: EmbeddingService,
) -> None:
    matcher = SemanticMatcher(embedding_service=embedding_service)
    cv = make_cv(
        summary="Backend geliştiricisiyim ve Python ile mikroservis geliştiriyorum.",
        skills=[cv_skill("Python", evidence=_EVIDENCE)],
    )

    result = matcher.match(cv, _job())  # type: ignore[arg-type]

    assert result.comparisons_made == 2
    assert result.experience_vs_responsibilities is None
    assert result.projects_vs_responsibilities is None
    available = SUMMARY_WEIGHT + SKILLS_CONTEXT_WEIGHT
    assert result.summary_vs_job_similarity is not None
    assert result.skills_context_similarity is not None
    expected = (
        SUMMARY_WEIGHT * result.summary_vs_job_similarity
        + SKILLS_CONTEXT_WEIGHT * result.skills_context_similarity
    ) / available
    assert result.aggregate_similarity == pytest.approx(expected, abs=1e-4)


def test_nothing_comparable_yields_a_zero_result_without_raising(
    embedding_service: EmbeddingService,
) -> None:
    matcher = SemanticMatcher(embedding_service=embedding_service)

    result = matcher.match(
        make_cv(),  # type: ignore[arg-type]
        make_job(title=None, required=[], responsibilities=[]),  # type: ignore[arg-type]
    )

    assert result.comparisons_made == 0
    assert result.aggregate_similarity == 0.0
    assert result.calibrated_score == 0.0
    assert result.confidence == 0.0
    assert result.top_pairs == []


# ---------------------------------------------------------------- confidence
def test_lexical_backend_caps_the_confidence(embedding_service: EmbeddingService) -> None:
    matcher = SemanticMatcher(embedding_service=embedding_service)

    result = matcher.match(_rich_cv(), _job())  # type: ignore[arg-type]

    assert result.backend is EmbeddingBackendKind.LEXICAL_TFIDF
    # The table would allow 0.90 for four comparisons; the fallback backend may not.
    assert CONFIDENCE_BY_COMPARISONS[4] > LEXICAL_CONFIDENCE_CAP
    assert result.confidence == LEXICAL_CONFIDENCE_CAP


def test_confidence_grows_with_the_number_of_comparisons(
    embedding_service: EmbeddingService,
) -> None:
    matcher = SemanticMatcher(embedding_service=embedding_service)
    one_comparison = make_cv(skills=[cv_skill("Python", evidence=_EVIDENCE)])
    two_comparisons = make_cv(
        summary="Backend geliştiricisiyim ve Python ile mikroservis geliştiriyorum.",
        skills=[cv_skill("Python", evidence=_EVIDENCE)],
    )

    thin = matcher.match(one_comparison, _job())  # type: ignore[arg-type]
    thicker = matcher.match(two_comparisons, _job())  # type: ignore[arg-type]

    assert thin.comparisons_made == 1
    assert thicker.comparisons_made == 2
    assert thin.confidence == min(CONFIDENCE_BY_COMPARISONS[1], LEXICAL_CONFIDENCE_CAP)
    assert thicker.confidence == min(CONFIDENCE_BY_COMPARISONS[2], LEXICAL_CONFIDENCE_CAP)
    assert thin.confidence < thicker.confidence


# ------------------------------------------------------------------- pairs
def test_top_pairs_are_capped_and_sorted_by_similarity(
    embedding_service: EmbeddingService,
) -> None:
    matcher = SemanticMatcher(embedding_service=embedding_service)

    result = matcher.match(_rich_cv(), _job())  # type: ignore[arg-type]

    assert 0 < len(result.top_pairs) <= TOP_PAIR_LIMIT
    similarities = [pair.similarity for pair in result.top_pairs]
    assert similarities == sorted(similarities, reverse=True)
    assert {pair.cv_source for pair in result.top_pairs} <= set(EvidenceKind)


def test_clamp_similarity_bounds_and_rounds() -> None:
    assert clamp_similarity(1.4) == 1.0
    assert clamp_similarity(-2.0) == -1.0
    assert clamp_similarity(0.123456) == 0.1235


# -------------------------------------------------------------- text views
def test_responsibilities_are_used_verbatim_when_present() -> None:
    job = make_job(responsibilities=list(_RESPONSIBILITIES))

    assert build_responsibility_texts(job) == _RESPONSIBILITIES  # type: ignore[arg-type]


def test_responsibility_fallback_reads_unspecified_section_bullets_only() -> None:
    job = make_job(
        responsibilities=[],
        sections=[
            JobSection(
                heading="Genel",
                content="- Ekip ile birlikte servis geliştirmek\n- Kod incelemesi yapmak",
                requirement_level=RequirementLevel.UNSPECIFIED,
            ),
            JobSection(
                heading="Aranan nitelikler",
                content="- En az 3 yıl Python deneyimi",
                requirement_level=RequirementLevel.REQUIRED,
            ),
        ],
    )

    fallback = build_responsibility_texts(job)  # type: ignore[arg-type]

    assert fallback == ["Ekip ile birlikte servis geliştirmek", "Kod incelemesi yapmak"]
    # Requirement blocks stay out: the skill matcher already scores them.
    assert not any("3 yıl" in item for item in fallback)


def test_technical_body_deduplicates_surface_forms() -> None:
    job = make_job(
        required=[job_skill("Python", surface="Python"), job_skill("Python", surface="python")],
        preferred=[job_skill("Docker", surface="Docker", level=RequirementLevel.PREFERRED)],
        responsibilities=["Servis geliştirmek"],
    )

    body = build_job_technical_body(job, ["Servis geliştirmek"], max_chars=500)  # type: ignore[arg-type]

    assert body.splitlines()[0] == "Python, Docker"
    assert "Servis geliştirmek" in body


def test_skills_context_lists_the_strongest_skills_first() -> None:
    cv = make_cv(
        skills=[
            cv_skill("Docker", confidence=0.4, evidence="Docker ile imaj hazırladım."),
            cv_skill("Python", confidence=0.95, evidence="Python ile servis yazdım."),
        ]
    )

    context = build_skills_context_text(cv, max_chars=500)  # type: ignore[arg-type]

    assert context.splitlines() == [
        "Python: Python ile servis yazdım.",
        "Docker: Docker ile imaj hazırladım.",
    ]


def test_experience_texts_deduplicate_repeated_bullets() -> None:
    repeated = "- Python ile REST servisleri geliştirdim\n- Python ile REST servisleri geliştirdim"
    cv = make_cv(
        experiences=[
            make_experience_entry(description=repeated),
            make_experience_entry(description="- python ile rest servisleri geliştirdim"),
        ]
    )

    fragments = build_experience_texts(cv, max_chars=500)  # type: ignore[arg-type]

    assert fragments == ["Python ile REST servisleri geliştirdim"]
