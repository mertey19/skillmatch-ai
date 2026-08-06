"""Schemas describing a parsed CV."""

from __future__ import annotations

from datetime import date

from pydantic import Field, computed_field

from app.domain.enums import (
    CVSectionType,
    EducationLevel,
    EmploymentType,
    EvidenceKind,
    Language,
    SkillCategory,
)
from app.schemas.common import AppModel


class Skill(AppModel):
    """A skill occurrence detected in a document."""

    canonical_name: str = Field(description="Taksonomideki normalize edilmiş ad.")
    surface_form: str = Field(description="Belgede geçen ham ifade.")
    category: SkillCategory
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_kind: EvidenceKind = EvidenceKind.OTHER
    evidence: str | None = Field(default=None, description="Beceriyi destekleyen kısa alıntı.")
    occurrences: int = Field(default=1, ge=1)


class DateRange(AppModel):
    """A parsed start/end period with an explicit certainty flag."""

    start: date | None = None
    end: date | None = None
    is_current: bool = False
    raw_text: str = Field(description="Belgedeki ham tarih ifadesi.")
    confidence: float = Field(ge=0.0, le=1.0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def months(self) -> int | None:
        """Duration in whole months, or ``None`` when the range is unusable."""
        if self.start is None or self.end is None:
            return None
        if self.end < self.start:
            return None
        return (self.end.year - self.start.year) * 12 + (self.end.month - self.start.month)


class CVSection(AppModel):
    """A contiguous, classified block of the CV."""

    section_type: CVSectionType
    heading: str | None = None
    content: str
    start_line: int = Field(ge=0)
    end_line: int = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0)


class ExperienceEntry(AppModel):
    title: str | None = None
    organization: str | None = None
    location: str | None = None
    employment_type: EmploymentType = EmploymentType.UNKNOWN
    period: DateRange | None = None
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_internship(self) -> bool:
        return self.employment_type is EmploymentType.INTERNSHIP


class EducationEntry(AppModel):
    institution: str | None = None
    field_of_study: str | None = None
    degree_level: EducationLevel = EducationLevel.UNKNOWN
    degree_text: str | None = None
    period: DateRange | None = None
    is_ongoing: bool = False
    gpa: float | None = Field(default=None, ge=0.0, le=4.0)
    relevant_courses: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class ProjectEntry(AppModel):
    name: str | None = None
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    period: DateRange | None = None
    has_quantified_outcome: bool = Field(
        default=False,
        description="Açıklamada ölçülebilir bir sonuç (%, sayı, süre) geçiyor mu.",
    )
    confidence: float = Field(ge=0.0, le=1.0)


class CertificationEntry(AppModel):
    name: str
    issuer: str | None = None
    year: int | None = Field(default=None, ge=1950, le=2100)


class ExperienceSummary(AppModel):
    """Aggregated, de-overlapped experience figures."""

    total_months: int | None = Field(
        default=None,
        ge=0,
        description="Örtüşen dönemler tek kez sayılarak hesaplanan toplam süre.",
    )
    professional_months: int | None = Field(default=None, ge=0)
    internship_months: int | None = Field(default=None, ge=0)
    entries_with_dates: int = Field(default=0, ge=0)
    entries_without_dates: int = Field(default=0, ge=0)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    is_determinable: bool = Field(
        default=False,
        description="False ise CV'den güvenilir bir deneyim süresi çıkarılamadı.",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_years(self) -> float | None:
        if self.total_months is None:
            return None
        return round(self.total_months / 12, 2)


class PiiRedactionSummary(AppModel):
    """What the PII filter removed, reported as counts only — never values."""

    emails: int = Field(default=0, ge=0)
    phones: int = Field(default=0, ge=0)
    urls: int = Field(default=0, ge=0)
    addresses: int = Field(default=0, ge=0)
    identity_numbers: int = Field(default=0, ge=0)
    dates_of_birth: int = Field(default=0, ge=0)
    demographic_mentions: int = Field(default=0, ge=0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total(self) -> int:
        return (
            self.emails
            + self.phones
            + self.urls
            + self.addresses
            + self.identity_numbers
            + self.dates_of_birth
            + self.demographic_mentions
        )


class ParsedCV(AppModel):
    """Structured representation of an uploaded CV.

    The raw document text is intentionally *not* part of this model: nothing
    downstream (reports, logs, API responses) should be able to leak it.
    """

    language: Language
    language_confidence: float = Field(ge=0.0, le=1.0)
    sections: list[CVSection] = Field(default_factory=list)
    skills: list[Skill] = Field(default_factory=list)
    experiences: list[ExperienceEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)
    spoken_languages: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    experience_summary: ExperienceSummary = Field(default_factory=ExperienceSummary)
    pii_redactions: PiiRedactionSummary = Field(default_factory=PiiRedactionSummary)
    word_count: int = Field(default=0, ge=0)
    page_count: int | None = Field(default=None, ge=0)
    parse_warnings: list[str] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def skill_count(self) -> int:
        return len(self.skills)

    def section(self, section_type: CVSectionType) -> CVSection | None:
        for item in self.sections:
            if item.section_type is section_type:
                return item
        return None
