"""Schemas for CV improvement recommendations."""

from __future__ import annotations

from pydantic import Field

from app.domain.enums import (
    CVSectionType,
    RecommendationCategory,
    RecommendationPriority,
)
from app.schemas.common import AppModel


class Recommendation(AppModel):
    """A single, evidence-backed suggestion.

    Recommendations never instruct the user to add a skill they do not have.
    ``skill_gap`` items suggest *acquiring and then evidencing* the skill.
    """

    id: str
    title: str
    detail: str
    reason: str = Field(description="Bu önerinin neden verildiği.")
    priority: RecommendationPriority
    category: RecommendationCategory
    related_cv_section: CVSectionType | None = None
    related_job_requirement: str | None = None
    related_skills: list[str] = Field(default_factory=list)
    expected_impact: str | None = Field(
        default=None, description="Hangi alt skoru etkileyebileceği."
    )


class RecommendationBundle(AppModel):
    items: list[Recommendation] = Field(default_factory=list)
    critical_count: int = Field(default=0, ge=0)
    important_count: int = Field(default=0, ge=0)
    optional_count: int = Field(default=0, ge=0)
