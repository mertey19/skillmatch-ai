"""Domain enumerations, re-exported for convenient importing."""

from __future__ import annotations

from app.domain.enums.analysis import (
    WORKING_STAGES,
    AnalysisStage,
    MatchLevel,
    ScoreComponent,
    progress_ratio,
)
from app.domain.enums.common import (
    ConfidenceLevel,
    DocumentFormat,
    EmbeddingBackendKind,
    Language,
    LanguagePreference,
)
from app.domain.enums.profile import (
    CVSectionType,
    EducationFitVerdict,
    EducationLevel,
    EmploymentType,
    ExperienceFitVerdict,
    SeniorityLevel,
)
from app.domain.enums.recommendations import (
    RecommendationCategory,
    RecommendationPriority,
)
from app.domain.enums.skills import (
    MATCH_TYPE_CEILING,
    EvidenceKind,
    MatchType,
    RequirementLevel,
    SkillCategory,
    SkillMatchStatus,
)

__all__ = [
    "MATCH_TYPE_CEILING",
    "WORKING_STAGES",
    "AnalysisStage",
    "CVSectionType",
    "ConfidenceLevel",
    "DocumentFormat",
    "EducationFitVerdict",
    "EducationLevel",
    "EmbeddingBackendKind",
    "EmploymentType",
    "EvidenceKind",
    "ExperienceFitVerdict",
    "Language",
    "LanguagePreference",
    "MatchLevel",
    "MatchType",
    "RecommendationCategory",
    "RecommendationPriority",
    "RequirementLevel",
    "ScoreComponent",
    "SeniorityLevel",
    "SkillCategory",
    "SkillMatchStatus",
    "progress_ratio",
]
