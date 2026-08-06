"""Schemas for the analysis lifecycle and its final result."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, computed_field

from app.domain.enums import (
    AnalysisStage,
    ConfidenceLevel,
    DocumentFormat,
    EmbeddingBackendKind,
    Language,
    LanguagePreference,
)
from app.schemas.common import AppModel, ErrorDetail
from app.schemas.cv import ParsedCV
from app.schemas.job import ParsedJobDescription
from app.schemas.matching import (
    EducationMatchResult,
    ExperienceMatchResult,
    KeywordCoverageResult,
    MatchExplanation,
    MatchScoreBreakdown,
    ProjectRelevanceResult,
    SemanticMatchResult,
    SkillMatchReport,
)
from app.schemas.recommendations import RecommendationBundle


class AnalysisOptions(AppModel):
    """User-selectable knobs for a single analysis run."""

    language_preference: LanguagePreference = LanguagePreference.AUTO
    include_optional_skills: bool = True
    include_semantic_details: bool = True


class DocumentMetadata(AppModel):
    """Non-identifying facts about an uploaded document."""

    file_format: DocumentFormat
    size_bytes: int = Field(ge=0)
    page_count: int | None = Field(default=None, ge=0)
    character_count: int = Field(ge=0)
    detected_language: Language


class ModelInfo(AppModel):
    """Exactly which machinery produced the numbers, for reproducibility."""

    embedding_backend: EmbeddingBackendKind
    model_name: str
    embedding_dimension: int | None = None
    taxonomy_version: str
    scoring_version: str
    is_degraded: bool = Field(
        default=False,
        description="True ise transformer modeli yerine sözlüksel yedek kullanıldı.",
    )
    degradation_reason: str | None = None


class AnalysisMetadata(AppModel):
    analysis_id: str
    created_at: datetime
    completed_at: datetime | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    expires_at: datetime
    options: AnalysisOptions
    cv_document: DocumentMetadata | None = None
    job_document: DocumentMetadata | None = None
    model_info: ModelInfo
    demo_scenario_id: str | None = None


class AnalysisStatusResponse(AppModel):
    """Polled by the client while the pipeline runs."""

    analysis_id: str
    stage: AnalysisStage
    progress: float = Field(ge=0.0, le=1.0)
    stage_label_tr: str
    stage_label_en: str
    started_at: datetime
    updated_at: datetime
    expires_at: datetime
    error: ErrorDetail | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_terminal(self) -> bool:
        return self.stage.is_terminal


class AnalysisCreatedResponse(AppModel):
    analysis_id: str
    stage: AnalysisStage
    status_url: str
    result_url: str
    expires_at: datetime


class AnalysisResult(AppModel):
    """The complete, self-contained analysis outcome.

    Note the absence of any raw document text: the parsed structures carry
    only short, PII-redacted evidence excerpts.
    """

    analysis_id: str
    metadata: AnalysisMetadata
    score: MatchScoreBreakdown
    skills: SkillMatchReport
    semantic: SemanticMatchResult
    experience: ExperienceMatchResult
    education: EducationMatchResult
    keywords: KeywordCoverageResult
    projects: ProjectRelevanceResult
    explanation: MatchExplanation
    recommendations: RecommendationBundle
    cv: ParsedCV
    job: ParsedJobDescription

    @computed_field  # type: ignore[prop-decorator]
    @property
    def overall_score(self) -> float:
        return self.score.overall_score

    @computed_field  # type: ignore[prop-decorator]
    @property
    def confidence_level(self) -> ConfidenceLevel:
        return ConfidenceLevel.from_score(self.score.overall_confidence)


#: Localised labels for every pipeline stage, shown verbatim by the UI.
STAGE_LABELS: dict[AnalysisStage, tuple[str, str]] = {
    AnalysisStage.QUEUED: ("Sıraya alındı", "Queued"),
    AnalysisStage.EXTRACTING_TEXT: ("Metin çıkarılıyor", "Extracting text"),
    AnalysisStage.PARSING_DOCUMENTS: ("Belgeler ayrıştırılıyor", "Parsing documents"),
    AnalysisStage.EXTRACTING_FEATURES: (
        "Yetkinlikler çıkarılıyor",
        "Extracting features",
    ),
    AnalysisStage.MATCHING: ("Eşleştirme yapılıyor", "Matching"),
    AnalysisStage.GENERATING_RECOMMENDATIONS: (
        "Öneriler oluşturuluyor",
        "Generating recommendations",
    ),
    AnalysisStage.GENERATING_REPORT: ("Rapor hazırlanıyor", "Generating report"),
    AnalysisStage.COMPLETED: ("Tamamlandı", "Completed"),
    AnalysisStage.FAILED: ("Başarısız", "Failed"),
}
