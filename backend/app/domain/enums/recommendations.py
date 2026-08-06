"""Enumerations for the CV improvement recommendation engine."""

from __future__ import annotations

from enum import StrEnum


class RecommendationPriority(StrEnum):
    """How urgently the user should act on a recommendation."""

    CRITICAL = "critical"
    IMPORTANT = "important"
    OPTIONAL = "optional"

    @property
    def rank(self) -> int:
        return _PRIORITY_RANK[self]


_PRIORITY_RANK: dict[RecommendationPriority, int] = {
    RecommendationPriority.CRITICAL: 0,
    RecommendationPriority.IMPORTANT: 1,
    RecommendationPriority.OPTIONAL: 2,
}


class RecommendationCategory(StrEnum):
    """Thematic grouping of a recommendation.

    ``SKILL_GAP`` recommendations never tell the user to *claim* a skill; they
    suggest acquiring it and evidencing it afterwards.
    """

    SKILL_GAP = "skill_gap"
    SKILL_VISIBILITY = "skill_visibility"
    KEYWORD_COVERAGE = "keyword_coverage"
    EXPERIENCE_FRAMING = "experience_framing"
    PROJECT_EVIDENCE = "project_evidence"
    EDUCATION = "education"
    STRUCTURE = "structure"
