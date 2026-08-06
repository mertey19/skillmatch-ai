"""Schemas produced by the matching engine and the score calculator."""

from __future__ import annotations

from pydantic import Field, computed_field

from app.domain.enums import (
    ConfidenceLevel,
    EducationFitVerdict,
    EmbeddingBackendKind,
    EvidenceKind,
    ExperienceFitVerdict,
    MatchLevel,
    MatchType,
    RequirementLevel,
    ScoreComponent,
    SkillCategory,
    SkillMatchStatus,
)
from app.schemas.common import AppModel


class SkillMatch(AppModel):
    """The outcome of comparing one job requirement against the CV."""

    canonical_skill: str
    job_skill: str
    cv_skill: str | None = None
    category: SkillCategory
    requirement_level: RequirementLevel
    status: SkillMatchStatus
    match_type: MatchType | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: str | None = None
    evidence_kind: EvidenceKind | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def confidence_level(self) -> ConfidenceLevel:
        return ConfidenceLevel.from_score(self.confidence)


class SkillMatchReport(AppModel):
    """All skill comparisons plus the CV's extra strengths."""

    matched_required: list[SkillMatch] = Field(default_factory=list)
    partial_required: list[SkillMatch] = Field(default_factory=list)
    missing_required: list[SkillMatch] = Field(default_factory=list)
    matched_preferred: list[SkillMatch] = Field(default_factory=list)
    partial_preferred: list[SkillMatch] = Field(default_factory=list)
    missing_preferred: list[SkillMatch] = Field(default_factory=list)
    additional_cv_skills: list[SkillMatch] = Field(
        default_factory=list,
        description="İlanda istenmeyen ancak CV'de bulunan güçlü teknik beceriler.",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def required_total(self) -> int:
        return len(self.matched_required) + len(self.partial_required) + len(self.missing_required)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def preferred_total(self) -> int:
        return (
            len(self.matched_preferred) + len(self.partial_preferred) + len(self.missing_preferred)
        )


class SemanticPair(AppModel):
    """A single CV-fragment / job-fragment similarity observation."""

    cv_text: str
    job_text: str
    similarity: float = Field(ge=-1.0, le=1.0)
    cv_source: EvidenceKind


class SemanticMatchResult(AppModel):
    """Section- and sentence-level semantic comparison output."""

    backend: EmbeddingBackendKind
    model_name: str
    summary_vs_job_similarity: float | None = Field(default=None, ge=-1.0, le=1.0)
    experience_vs_responsibilities: float | None = Field(default=None, ge=-1.0, le=1.0)
    projects_vs_responsibilities: float | None = Field(default=None, ge=-1.0, le=1.0)
    skills_context_similarity: float | None = Field(default=None, ge=-1.0, le=1.0)
    aggregate_similarity: float = Field(ge=-1.0, le=1.0)
    calibrated_score: float = Field(ge=0.0, le=100.0)
    top_pairs: list[SemanticPair] = Field(default_factory=list)
    comparisons_made: int = Field(default=0, ge=0)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class ExperienceMatchResult(AppModel):
    verdict: ExperienceFitVerdict
    required_years: float | None = None
    detected_years: float | None = None
    detected_months: int | None = None
    internship_months: int | None = None
    score: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str
    relevant_experience_similarity: float | None = Field(default=None, ge=-1.0, le=1.0)


class EducationMatchResult(AppModel):
    verdict: EducationFitVerdict
    required_level: str | None = None
    detected_level: str | None = None
    field_match: bool | None = None
    matched_fields: list[str] = Field(default_factory=list)
    is_ongoing: bool = False
    score: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str


class KeywordCoverageResult(AppModel):
    covered_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    coverage_ratio: float = Field(ge=0.0, le=1.0)
    score: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(ge=0.0, le=1.0)


class ProjectRelevanceItem(AppModel):
    project_name: str | None = None
    similarity: float = Field(ge=-1.0, le=1.0)
    shared_technologies: list[str] = Field(default_factory=list)
    has_quantified_outcome: bool = False


class ProjectRelevanceResult(AppModel):
    items: list[ProjectRelevanceItem] = Field(default_factory=list)
    best_similarity: float | None = Field(default=None, ge=-1.0, le=1.0)
    technology_overlap_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    score: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(ge=0.0, le=1.0)
    has_projects: bool = False


class SubScore(AppModel):
    """One weighted component of the overall score."""

    component: ScoreComponent
    label_tr: str
    label_en: str
    score: float = Field(ge=0.0, le=100.0)
    weight: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str
    data_available: bool = True

    @computed_field  # type: ignore[prop-decorator]
    @property
    def weighted_points(self) -> float:
        return round(self.score * self.weight, 4)


class MatchScoreBreakdown(AppModel):
    """The full, reproducible score decomposition."""

    overall_score: float = Field(ge=0.0, le=100.0)
    match_level: MatchLevel
    sub_scores: list[SubScore]
    overall_confidence: float = Field(ge=0.0, le=1.0)
    weights_used: dict[str, float]
    components_without_data: list[ScoreComponent] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def confidence_level(self) -> ConfidenceLevel:
        return ConfidenceLevel.from_score(self.overall_confidence)

    def score_of(self, component: ScoreComponent) -> float:
        for item in self.sub_scores:
            if item.component is component:
                return item.score
        raise KeyError(component)


class ExplanationItem(AppModel):
    """One bullet of the human readable explanation."""

    title: str
    detail: str
    impact: float | None = Field(
        default=None,
        description="Toplam puana katkısı (pozitif) veya kaybı (negatif), 0-100 üzerinden.",
    )
    component: ScoreComponent | None = None


class MatchExplanation(AppModel):
    """Everything the results page needs to justify the score."""

    summary: str
    strengths: list[ExplanationItem] = Field(default_factory=list)
    gaps: list[ExplanationItem] = Field(default_factory=list)
    top_contributors: list[ExplanationItem] = Field(default_factory=list)
    top_detractors: list[ExplanationItem] = Field(default_factory=list)
    low_confidence_areas: list[str] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
