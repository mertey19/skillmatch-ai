"""Schemas describing a parsed job posting."""

from __future__ import annotations

from pydantic import Field, computed_field

from app.domain.enums import (
    EducationLevel,
    Language,
    RequirementLevel,
    SeniorityLevel,
    SkillCategory,
)
from app.schemas.common import AppModel


class SkillRequirement(AppModel):
    """A single skill demanded (or preferred) by the posting."""

    canonical_name: str
    surface_form: str
    category: SkillCategory
    requirement_level: RequirementLevel
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: str | None = Field(default=None, description="İlan içindeki kısa kanıt alıntısı.")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_required(self) -> bool:
        return self.requirement_level is RequirementLevel.REQUIRED


class ExperienceRequirement(AppModel):
    """Years-of-experience expectation extracted from the posting."""

    min_years: float | None = Field(default=None, ge=0, le=50)
    max_years: float | None = Field(default=None, ge=0, le=50)
    raw_text: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    is_specified: bool = False


class EducationRequirement(AppModel):
    """Education expectation extracted from the posting."""

    minimum_level: EducationLevel = EducationLevel.UNKNOWN
    preferred_level: EducationLevel = EducationLevel.UNKNOWN
    fields_of_study: list[str] = Field(default_factory=list)
    accepts_students: bool = False
    accepts_new_graduates: bool = False
    raw_text: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    is_specified: bool = False


class JobSection(AppModel):
    heading: str | None = None
    content: str
    requirement_level: RequirementLevel = RequirementLevel.UNSPECIFIED


class ParsedJobDescription(AppModel):
    """Structured representation of a job posting."""

    language: Language
    language_confidence: float = Field(ge=0.0, le=1.0)
    title: str | None = None
    seniority: SeniorityLevel = SeniorityLevel.UNKNOWN
    sections: list[JobSection] = Field(default_factory=list)
    required_skills: list[SkillRequirement] = Field(default_factory=list)
    preferred_skills: list[SkillRequirement] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    soft_skill_expectations: list[str] = Field(default_factory=list)
    domain_keywords: list[str] = Field(default_factory=list)
    language_requirements: list[str] = Field(default_factory=list)
    experience_requirement: ExperienceRequirement = Field(default_factory=ExperienceRequirement)
    education_requirement: EducationRequirement = Field(default_factory=EducationRequirement)
    word_count: int = Field(default=0, ge=0)
    parse_warnings: list[str] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def required_skill_count(self) -> int:
        return len(self.required_skills)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def preferred_skill_count(self) -> int:
        return len(self.preferred_skills)

    @property
    def all_skills(self) -> list[SkillRequirement]:
        return [*self.required_skills, *self.preferred_skills]
