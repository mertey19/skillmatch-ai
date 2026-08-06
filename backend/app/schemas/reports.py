"""Schemas for exportable reports."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.schemas.analysis import AnalysisMetadata
from app.schemas.common import AppModel
from app.schemas.matching import (
    EducationMatchResult,
    ExperienceMatchResult,
    KeywordCoverageResult,
    MatchExplanation,
    MatchScoreBreakdown,
    ProjectRelevanceResult,
    SkillMatchReport,
)
from app.schemas.recommendations import RecommendationBundle


class ReportPrivacyNotice(AppModel):
    statement_tr: str
    statement_en: str
    pii_redacted: bool
    raw_text_included: bool = False


class JsonReport(AppModel):
    """The downloadable JSON artefact.

    Deliberately excludes ``ParsedCV.sections`` content and any raw text; it
    is a *result* export, not a document export.
    """

    report_version: str = "1.0"
    generated_at: datetime
    metadata: AnalysisMetadata
    score: MatchScoreBreakdown
    skills: SkillMatchReport
    experience: ExperienceMatchResult
    education: EducationMatchResult
    keywords: KeywordCoverageResult
    projects: ProjectRelevanceResult
    explanation: MatchExplanation
    recommendations: RecommendationBundle
    privacy: ReportPrivacyNotice
    disclaimer_tr: str = Field(
        default=(
            "Bu rapor otomatik bir uyum analizidir; işe alım kararı yerine "
            "geçmez ve kişisel özellikler puanlamaya dahil edilmemiştir."
        )
    )
