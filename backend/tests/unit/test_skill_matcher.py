"""The six-technique skill matching cascade and its confidence ceilings."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.domain.enums import (
    MATCH_TYPE_CEILING,
    MatchType,
    RequirementLevel,
    SkillCategory,
    SkillMatchStatus,
)
from app.matching.skill_matcher import MAX_ADDITIONAL_CV_SKILLS, SkillMatcher
from app.nlp.embedding_service import EmbeddingService
from app.schemas.matching import SkillMatchReport
from tests.fixtures.scoring_factories import cv_skill, job_skill, make_cv, make_job


def _match(
    embedding_service: EmbeddingService,
    cv_skills: list[object],
    required: list[object],
    preferred: list[object] | None = None,
) -> SkillMatchReport:
    matcher = SkillMatcher(embedding_service=embedding_service)
    cv = make_cv(skills=cv_skills)  # type: ignore[arg-type]
    job = make_job(required=required, preferred=preferred or [])  # type: ignore[arg-type]
    return matcher.match(cv, job)


# ------------------------------------------------------------------ cascade
def test_canonical_identity_is_an_exact_match_at_full_confidence(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(embedding_service, [cv_skill("Python")], [job_skill("Python")])

    assert [item.canonical_skill for item in report.matched_required] == ["Python"]
    match = report.matched_required[0]
    assert match.match_type is MatchType.EXACT
    assert match.confidence == 1.0
    assert match.cv_skill == "Python"
    assert match.requirement_level is RequirementLevel.REQUIRED


def test_alias_resolution_matches_nodejs_against_node_js(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(
        embedding_service,
        [cv_skill("NodeJS", surface="NodeJS", category=SkillCategory.BACKEND)],
        [job_skill("Node.js", category=SkillCategory.BACKEND)],
    )

    match = report.matched_required[0]
    assert match.match_type is MatchType.ALIAS
    # An alias is strong evidence but never as strong as canonical identity.
    assert match.confidence == pytest.approx(MATCH_TYPE_CEILING[MatchType.ALIAS], abs=1e-9)
    assert match.confidence < MATCH_TYPE_CEILING[MatchType.EXACT]


def test_token_containment_matches_a_longer_cv_phrase(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(
        embedding_service,
        [
            cv_skill(
                "REST API tasarimi",
                surface="REST API tasarımı",
                category=SkillCategory.BACKEND,
            )
        ],
        [job_skill("REST API", category=SkillCategory.BACKEND)],
    )

    match = report.matched_required[0]
    assert match.match_type is MatchType.TOKEN
    assert match.confidence == pytest.approx(MATCH_TYPE_CEILING[MatchType.TOKEN], abs=1e-9)


def test_fuzzy_technique_absorbs_a_single_character_typo(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(
        embedding_service,
        [cv_skill("Kubernets", surface="Kubernets", category=SkillCategory.DEVOPS)],
        [job_skill("Kubernetes", category=SkillCategory.DEVOPS)],
    )

    match = report.matched_required[0]
    assert match.match_type is MatchType.FUZZY
    assert match.confidence == pytest.approx(MATCH_TYPE_CEILING[MatchType.FUZZY], abs=1e-9)
    assert match.status is SkillMatchStatus.MATCHED


def test_technique_ceilings_are_strictly_ordered() -> None:
    ordered = [
        MatchType.EXACT,
        MatchType.NORMALIZED,
        MatchType.ALIAS,
        MatchType.TOKEN,
        MatchType.FUZZY,
        MatchType.SEMANTIC,
    ]
    ceilings = [MATCH_TYPE_CEILING[technique] for technique in ordered]
    assert ceilings == sorted(ceilings, reverse=True)
    assert len(set(ceilings)) == len(ceilings)


# --------------------------------------------------------------- thresholds
def test_weak_cv_evidence_downgrades_a_canonical_hit_to_partial(
    embedding_service: EmbeddingService, settings: Settings
) -> None:
    report = _match(embedding_service, [cv_skill("Python", confidence=0.5)], [job_skill("Python")])

    match = report.partial_required[0]
    assert report.matched_required == []
    # confidence = ceiling(1.0) * sqrt(0.5)
    assert match.confidence == pytest.approx(0.7071, abs=1e-4)
    assert settings.partial_match_threshold <= match.confidence < settings.skill_match_threshold
    assert match.status is SkillMatchStatus.PARTIAL


def test_evidence_below_the_partial_threshold_is_reported_as_missing(
    embedding_service: EmbeddingService, settings: Settings
) -> None:
    report = _match(embedding_service, [cv_skill("Python", confidence=0.25)], [job_skill("Python")])

    match = report.missing_required[0]
    assert match.status is SkillMatchStatus.MISSING
    # A rejected candidate leaves no trace on the requirement.
    assert match.cv_skill is None
    assert match.match_type is None
    assert match.confidence == 0.0
    assert settings.partial_match_threshold > 0.5


def test_an_unrelated_cv_skill_never_satisfies_a_requirement(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(embedding_service, [cv_skill("Python")], [job_skill("Rust")])

    assert [item.canonical_skill for item in report.missing_required] == ["Rust"]
    # ...and it stays available as an extra strength instead of vanishing.
    assert [item.canonical_skill for item in report.additional_cv_skills] == ["Python"]


# ------------------------------------------------------------- bookkeeping
def test_a_skill_demanded_twice_is_scored_once_at_the_stronger_level(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(
        embedding_service,
        [cv_skill("Python")],
        [job_skill("Python")],
        [job_skill("Python", level=RequirementLevel.PREFERRED)],
    )

    assert report.required_total == 1
    assert report.preferred_total == 0
    assert report.matched_required[0].requirement_level is RequirementLevel.REQUIRED


def test_preferred_requirements_land_in_the_preferred_buckets(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(
        embedding_service,
        [cv_skill("Python")],
        [job_skill("Python")],
        [job_skill("Rust", level=RequirementLevel.PREFERRED)],
    )

    assert [item.canonical_skill for item in report.matched_required] == ["Python"]
    assert [item.canonical_skill for item in report.missing_preferred] == ["Rust"]
    assert report.required_total == 1
    assert report.preferred_total == 1


def test_matches_are_ordered_by_confidence_then_name(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(
        embedding_service,
        [
            cv_skill("Python"),
            cv_skill("Docker", category=SkillCategory.DEVOPS),
            cv_skill("Kubernets", surface="Kubernets", category=SkillCategory.DEVOPS),
        ],
        [
            job_skill("Python"),
            job_skill("Docker", category=SkillCategory.DEVOPS),
            job_skill("Kubernetes", category=SkillCategory.DEVOPS),
        ],
    )

    keys = [(-item.confidence, item.canonical_skill) for item in report.matched_required]
    assert keys == sorted(keys)
    assert [item.canonical_skill for item in report.matched_required] == [
        "Docker",
        "Python",
        "Kubernetes",
    ]


def test_additional_cv_skills_exclude_soft_skills_and_consumed_evidence(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(
        embedding_service,
        [
            cv_skill("Python"),
            cv_skill("Docker", confidence=0.9, category=SkillCategory.DEVOPS),
            cv_skill("Takım Çalışması", confidence=1.0, category=SkillCategory.SOFT_SKILLS),
        ],
        [job_skill("Python")],
    )

    extras = [item.canonical_skill for item in report.additional_cv_skills]
    assert extras == ["Docker"]  # Python was consumed, the soft skill is filtered out
    assert all(
        item.requirement_level is RequirementLevel.UNSPECIFIED
        for item in report.additional_cv_skills
    )


def test_additional_cv_skills_are_capped_and_ranked_by_confidence(
    embedding_service: EmbeddingService,
) -> None:
    extras = [
        cv_skill(f"Skill{index:02d}", confidence=1.0 - index / 100.0)
        for index in range(MAX_ADDITIONAL_CV_SKILLS + 5)
    ]

    report = _match(embedding_service, extras, [job_skill("Python")])

    reported = report.additional_cv_skills
    assert len(reported) == MAX_ADDITIONAL_CV_SKILLS
    confidences = [item.confidence for item in reported]
    assert confidences == sorted(confidences, reverse=True)
    assert reported[0].canonical_skill == "Skill00"


def test_a_posting_without_requirements_produces_an_empty_report(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(embedding_service, [cv_skill("Python")], [])

    assert report.required_total == 0
    assert report.preferred_total == 0
    assert [item.canonical_skill for item in report.additional_cv_skills] == ["Python"]


def test_a_cv_without_skills_reports_every_requirement_as_missing(
    embedding_service: EmbeddingService,
) -> None:
    report = _match(embedding_service, [], [job_skill("Python"), job_skill("Docker")])

    assert sorted(item.canonical_skill for item in report.missing_required) == [
        "Docker",
        "Python",
    ]
    assert report.matched_required == []
    assert report.additional_cv_skills == []


def test_matching_is_deterministic_across_two_runs(
    embedding_service: EmbeddingService,
) -> None:
    cv_skills = [
        cv_skill("Python"),
        cv_skill("Docker", category=SkillCategory.DEVOPS),
        cv_skill("PostgreSQL", category=SkillCategory.DATABASES),
    ]
    required = [
        job_skill("Python"),
        job_skill("Kubernetes", category=SkillCategory.DEVOPS),
        job_skill("PostgreSQL", category=SkillCategory.DATABASES),
    ]

    first = _match(embedding_service, cv_skills, required)
    second = _match(embedding_service, cv_skills, required)

    assert first.model_dump() == second.model_dump()
