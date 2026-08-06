"""Builders for the matching-stage schemas used by the AGENT C / AGENT D tests.

Every matcher consumes fully populated pydantic models, so a unit test that
wants to probe one arithmetic branch would otherwise have to spell out six
unrelated structures. These helpers keep the *interesting* value in the test
body and everything else at a neutral default.

Nothing here is random: identical arguments always produce identical objects,
which is what makes the determinism assertions meaningful.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.domain.enums import (
    CVSectionType,
    DocumentFormat,
    EducationFitVerdict,
    EducationLevel,
    EmbeddingBackendKind,
    EmploymentType,
    EvidenceKind,
    ExperienceFitVerdict,
    Language,
    MatchType,
    RequirementLevel,
    SeniorityLevel,
    SkillCategory,
    SkillMatchStatus,
)
from app.schemas.analysis import (
    AnalysisMetadata,
    AnalysisOptions,
    AnalysisResult,
    DocumentMetadata,
    ModelInfo,
)
from app.schemas.cv import (
    CVSection,
    DateRange,
    EducationEntry,
    ExperienceEntry,
    ExperienceSummary,
    ParsedCV,
    ProjectEntry,
    Skill,
)
from app.schemas.job import (
    EducationRequirement,
    ExperienceRequirement,
    JobSection,
    ParsedJobDescription,
    SkillRequirement,
)
from app.schemas.matching import (
    EducationMatchResult,
    ExperienceMatchResult,
    KeywordCoverageResult,
    MatchExplanation,
    MatchScoreBreakdown,
    ProjectRelevanceResult,
    SemanticMatchResult,
    SkillMatch,
    SkillMatchReport,
)
from app.schemas.recommendations import RecommendationBundle

__all__ = [
    "FIXED_NOW",
    "cv_skill",
    "job_skill",
    "make_analysis_result",
    "make_cv",
    "make_education_entry",
    "make_education_result",
    "make_experience_entry",
    "make_experience_result",
    "make_job",
    "make_keyword_result",
    "make_project_result",
    "make_semantic_result",
    "make_skill_match",
    "make_skill_report",
]

#: Frozen clock so that a rendered report is byte-comparable across runs.
FIXED_NOW = datetime(2025, 3, 1, 9, 30, tzinfo=UTC)


# --------------------------------------------------------------- match parts
def make_skill_match(
    canonical: str,
    *,
    status: SkillMatchStatus = SkillMatchStatus.MATCHED,
    confidence: float = 1.0,
    level: RequirementLevel = RequirementLevel.REQUIRED,
    category: SkillCategory = SkillCategory.PROGRAMMING_LANGUAGES,
    cv_skill_name: str | None = None,
    match_type: MatchType | None = MatchType.EXACT,
    job_skill_name: str | None = None,
) -> SkillMatch:
    """One requirement/CV comparison outcome."""
    missing = status is SkillMatchStatus.MISSING
    return SkillMatch(
        canonical_skill=canonical,
        job_skill=job_skill_name or canonical,
        cv_skill=None if missing else (cv_skill_name or canonical),
        category=category,
        requirement_level=level,
        status=status,
        match_type=None if missing else match_type,
        confidence=0.0 if missing else confidence,
        evidence=None if missing else f"{canonical} ile üretim servisi geliştirdim.",
        evidence_kind=None if missing else EvidenceKind.EXPERIENCE,
    )


def make_skill_report(
    *,
    matched_required: list[SkillMatch] | None = None,
    partial_required: list[SkillMatch] | None = None,
    missing_required: list[SkillMatch] | None = None,
    matched_preferred: list[SkillMatch] | None = None,
    partial_preferred: list[SkillMatch] | None = None,
    missing_preferred: list[SkillMatch] | None = None,
    additional_cv_skills: list[SkillMatch] | None = None,
) -> SkillMatchReport:
    """A skill report whose unspecified buckets are genuinely empty."""
    return SkillMatchReport(
        matched_required=matched_required or [],
        partial_required=partial_required or [],
        missing_required=missing_required or [],
        matched_preferred=matched_preferred or [],
        partial_preferred=partial_preferred or [],
        missing_preferred=missing_preferred or [],
        additional_cv_skills=additional_cv_skills or [],
    )


def make_semantic_result(
    *,
    calibrated_score: float = 70.0,
    confidence: float = 0.45,
    comparisons_made: int = 4,
    aggregate_similarity: float = 0.62,
    backend: EmbeddingBackendKind = EmbeddingBackendKind.LEXICAL_TFIDF,
) -> SemanticMatchResult:
    return SemanticMatchResult(
        backend=backend,
        model_name="hashing-char3-5+word1-2",
        summary_vs_job_similarity=aggregate_similarity,
        experience_vs_responsibilities=aggregate_similarity,
        projects_vs_responsibilities=aggregate_similarity,
        skills_context_similarity=aggregate_similarity,
        aggregate_similarity=aggregate_similarity,
        calibrated_score=calibrated_score,
        top_pairs=[],
        comparisons_made=comparisons_made,
        confidence=confidence,
    )


def make_experience_result(
    *,
    verdict: ExperienceFitVerdict = ExperienceFitVerdict.MEETS,
    score: float = 100.0,
    confidence: float = 0.8,
    required_years: float | None = 3.0,
    detected_months: int | None = 40,
    explanation: str = "Deneyim uyum puanı hesaplandı.",
) -> ExperienceMatchResult:
    return ExperienceMatchResult(
        verdict=verdict,
        required_years=required_years,
        detected_years=None if detected_months is None else round(detected_months / 12, 2),
        detected_months=detected_months,
        internship_months=0,
        score=score,
        confidence=confidence,
        explanation=explanation,
    )


def make_education_result(
    *,
    verdict: EducationFitVerdict = EducationFitVerdict.MEETS,
    score: float = 100.0,
    confidence: float = 0.8,
    explanation: str = "Eğitim uyum puanı hesaplandı.",
) -> EducationMatchResult:
    return EducationMatchResult(
        verdict=verdict,
        required_level=EducationLevel.BACHELOR.value,
        detected_level=EducationLevel.BACHELOR.value,
        field_match=True,
        matched_fields=["Bilgisayar Mühendisliği"],
        is_ongoing=False,
        score=score,
        confidence=confidence,
        explanation=explanation,
    )


def make_keyword_result(
    *,
    covered: list[str] | None = None,
    missing: list[str] | None = None,
    confidence: float = 0.75,
) -> KeywordCoverageResult:
    covered_list = covered if covered is not None else ["mikroservis", "ölçeklenebilirlik"]
    missing_list = missing if missing is not None else ["olay tabanlı mimari", "gözlemlenebilirlik"]
    total = len(covered_list) + len(missing_list)
    ratio = (len(covered_list) / total) if total else 0.0
    return KeywordCoverageResult(
        covered_keywords=covered_list,
        missing_keywords=missing_list,
        coverage_ratio=round(ratio, 4),
        score=round(100.0 * ratio, 2),
        confidence=confidence,
    )


def make_project_result(
    *,
    score: float = 60.0,
    confidence: float = 0.65,
    has_projects: bool = True,
    best_similarity: float | None = 0.55,
    technology_overlap_ratio: float = 0.5,
) -> ProjectRelevanceResult:
    return ProjectRelevanceResult(
        items=[],
        best_similarity=best_similarity,
        technology_overlap_ratio=technology_overlap_ratio,
        score=score,
        confidence=confidence,
        has_projects=has_projects,
    )


# ---------------------------------------------------------------- documents
def cv_skill(
    canonical: str,
    *,
    surface: str | None = None,
    confidence: float = 1.0,
    category: SkillCategory = SkillCategory.PROGRAMMING_LANGUAGES,
    evidence: str | None = None,
) -> Skill:
    """One skill occurrence as the CV parser would have produced it."""
    return Skill(
        canonical_name=canonical,
        surface_form=surface or canonical,
        category=category,
        confidence=confidence,
        evidence_kind=EvidenceKind.SKILLS,
        evidence=evidence,
        occurrences=1,
    )


def job_skill(
    canonical: str,
    *,
    surface: str | None = None,
    level: RequirementLevel = RequirementLevel.REQUIRED,
    category: SkillCategory = SkillCategory.PROGRAMMING_LANGUAGES,
    confidence: float = 0.9,
) -> SkillRequirement:
    """One demanded skill as the job parser would have produced it."""
    return SkillRequirement(
        canonical_name=canonical,
        surface_form=surface or canonical,
        category=category,
        requirement_level=level,
        confidence=confidence,
        evidence=None,
    )


def make_experience_entry(
    *,
    title: str = "Backend Developer",
    organization: str = "Kurgu Yazılım",
    description: str = "Python ve FastAPI ile REST servisleri geliştirdim.",
    start: date | None = date(2021, 1, 1),
    end: date | None = date(2023, 1, 1),
    employment_type: EmploymentType = EmploymentType.FULL_TIME,
    technologies: list[str] | None = None,
) -> ExperienceEntry:
    period = (
        DateRange(
            start=start,
            end=end,
            is_current=False,
            raw_text="01/2021 - 01/2023",
            confidence=0.9,
        )
        if start is not None and end is not None
        else None
    )
    return ExperienceEntry(
        title=title,
        organization=organization,
        employment_type=employment_type,
        period=period,
        description=description,
        technologies=technologies or ["Python", "FastAPI"],
        confidence=0.85,
    )


def make_education_entry(
    *,
    institution: str | None = "Kurgu Üniversitesi",
    field_of_study: str | None = "Bilgisayar Mühendisliği",
    degree_level: EducationLevel = EducationLevel.BACHELOR,
    is_ongoing: bool = False,
    confidence: float = 0.9,
) -> EducationEntry:
    return EducationEntry(
        institution=institution,
        field_of_study=field_of_study,
        degree_level=degree_level,
        degree_text="Lisans",
        is_ongoing=is_ongoing,
        gpa=3.2,
        relevant_courses=[],
        confidence=confidence,
    )


def make_cv(
    *,
    skills: list[Skill] | None = None,
    experiences: list[ExperienceEntry] | None = None,
    education: list[EducationEntry] | None = None,
    projects: list[ProjectEntry] | None = None,
    summary: str | None = None,
    keywords: list[str] | None = None,
    experience_summary: ExperienceSummary | None = None,
    language: Language = Language.TR,
) -> ParsedCV:
    """A parsed CV with only the parts a given test cares about."""
    sections: list[CVSection] = []
    if summary is not None:
        sections.append(
            CVSection(
                section_type=CVSectionType.SUMMARY,
                heading="Özet",
                content=summary,
                start_line=0,
                end_line=2,
                confidence=0.9,
            )
        )
    return ParsedCV(
        language=language,
        language_confidence=0.95,
        sections=sections,
        skills=skills or [],
        experiences=experiences or [],
        education=education or [],
        projects=projects or [],
        keywords=keywords or [],
        experience_summary=experience_summary or ExperienceSummary(),
        word_count=320,
    )


def make_job(
    *,
    title: str | None = "Python Backend Developer",
    required: list[SkillRequirement] | None = None,
    preferred: list[SkillRequirement] | None = None,
    responsibilities: list[str] | None = None,
    domain_keywords: list[str] | None = None,
    experience_requirement: ExperienceRequirement | None = None,
    education_requirement: EducationRequirement | None = None,
    sections: list[JobSection] | None = None,
    language: Language = Language.TR,
) -> ParsedJobDescription:
    """A parsed posting with only the parts a given test cares about."""
    return ParsedJobDescription(
        language=language,
        language_confidence=0.95,
        title=title,
        seniority=SeniorityLevel.MID,
        sections=sections or [],
        required_skills=required or [],
        preferred_skills=preferred or [],
        responsibilities=responsibilities or [],
        domain_keywords=domain_keywords or [],
        experience_requirement=experience_requirement or ExperienceRequirement(),
        education_requirement=education_requirement or EducationRequirement(),
        word_count=280,
    )


# ------------------------------------------------------------- full result
def make_analysis_result(
    *,
    analysis_id: str = "a1b2c3d4e5f60718",
    breakdown: MatchScoreBreakdown,
    skills: SkillMatchReport | None = None,
    explanation: MatchExplanation | None = None,
    recommendations: RecommendationBundle | None = None,
    cv: ParsedCV | None = None,
    job: ParsedJobDescription | None = None,
) -> AnalysisResult:
    """A complete stored result, suitable for the report builders."""
    metadata = AnalysisMetadata(
        analysis_id=analysis_id,
        created_at=FIXED_NOW,
        completed_at=FIXED_NOW + timedelta(seconds=4),
        duration_ms=4000,
        expires_at=FIXED_NOW + timedelta(minutes=30),
        options=AnalysisOptions(),
        cv_document=DocumentMetadata(
            file_format=DocumentFormat.PDF,
            size_bytes=24_000,
            page_count=2,
            character_count=3_200,
            detected_language=Language.TR,
        ),
        job_document=DocumentMetadata(
            file_format=DocumentFormat.TXT,
            size_bytes=1_800,
            page_count=None,
            character_count=1_800,
            detected_language=Language.TR,
        ),
        model_info=ModelInfo(
            embedding_backend=EmbeddingBackendKind.LEXICAL_TFIDF,
            model_name="hashing-char3-5+word1-2",
            embedding_dimension=24_576,
            taxonomy_version="1.0.0",
            scoring_version="1.0",
            is_degraded=True,
            degradation_reason="ENABLE_TRANSFORMER_EMBEDDINGS=false",
        ),
        demo_scenario_id=None,
    )
    return AnalysisResult(
        analysis_id=analysis_id,
        metadata=metadata,
        score=breakdown,
        skills=skills or make_skill_report(matched_required=[make_skill_match("Python")]),
        semantic=make_semantic_result(),
        experience=make_experience_result(),
        education=make_education_result(),
        keywords=make_keyword_result(),
        projects=make_project_result(),
        explanation=explanation or MatchExplanation(summary="Örnek özet."),
        recommendations=recommendations or RecommendationBundle(),
        cv=cv or make_cv(summary="Backend geliştirici."),
        job=job or make_job(required=[job_skill("Python")]),
    )
