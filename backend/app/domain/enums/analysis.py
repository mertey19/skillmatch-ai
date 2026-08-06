"""Enumerations describing the lifecycle and outcome of an analysis."""

from __future__ import annotations

from enum import StrEnum


class AnalysisStage(StrEnum):
    """Ordered pipeline stages reported to the client while work is running.

    The order of declaration is meaningful: :func:`progress_ratio` uses it to
    derive a *real* progress percentage from the currently executing stage.
    No stage is ever emitted unless the pipeline actually entered it.
    """

    QUEUED = "queued"
    EXTRACTING_TEXT = "extracting_text"
    PARSING_DOCUMENTS = "parsing_documents"
    EXTRACTING_FEATURES = "extracting_features"
    MATCHING = "matching"
    GENERATING_RECOMMENDATIONS = "generating_recommendations"
    GENERATING_REPORT = "generating_report"
    COMPLETED = "completed"
    FAILED = "failed"

    @property
    def is_terminal(self) -> bool:
        return self in (AnalysisStage.COMPLETED, AnalysisStage.FAILED)


#: Stages that represent real work, in execution order.
WORKING_STAGES: tuple[AnalysisStage, ...] = (
    AnalysisStage.QUEUED,
    AnalysisStage.EXTRACTING_TEXT,
    AnalysisStage.PARSING_DOCUMENTS,
    AnalysisStage.EXTRACTING_FEATURES,
    AnalysisStage.MATCHING,
    AnalysisStage.GENERATING_RECOMMENDATIONS,
    AnalysisStage.GENERATING_REPORT,
)


def progress_ratio(stage: AnalysisStage) -> float:
    """Return a 0..1 progress ratio for ``stage``.

    The value is derived from the pipeline's stage ordering, never from a
    timer, so the client can display a progress bar that reflects real work.
    """
    if stage is AnalysisStage.COMPLETED:
        return 1.0
    if stage is AnalysisStage.FAILED:
        return 1.0
    index = WORKING_STAGES.index(stage)
    return round(index / len(WORKING_STAGES), 4)


class MatchLevel(StrEnum):
    """Human readable band for the overall compatibility score."""

    LOW = "low"
    IMPROVABLE = "improvable"
    MODERATE = "moderate"
    STRONG = "strong"
    EXCELLENT = "excellent"

    @classmethod
    def from_score(cls, score: float) -> MatchLevel:
        """Map a 0..100 score to its band (see docs/scoring.md)."""
        if score < 40:
            return cls.LOW
        if score < 60:
            return cls.IMPROVABLE
        if score < 75:
            return cls.MODERATE
        if score < 90:
            return cls.STRONG
        return cls.EXCELLENT


class ScoreComponent(StrEnum):
    """Identifiers of the seven weighted sub-scores."""

    SEMANTIC_SIMILARITY = "semantic_similarity"
    REQUIRED_SKILLS = "required_skills"
    PREFERRED_SKILLS = "preferred_skills"
    EXPERIENCE = "experience"
    EDUCATION = "education"
    KEYWORD_COVERAGE = "keyword_coverage"
    PROJECT_RELEVANCE = "project_relevance"
