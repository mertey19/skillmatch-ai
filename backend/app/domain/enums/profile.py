"""Enumerations describing CV structure, seniority and education."""

from __future__ import annotations

from enum import StrEnum


class CVSectionType(StrEnum):
    """Canonical CV section identifiers detected by the section detector."""

    SUMMARY = "summary"
    SKILLS = "skills"
    EXPERIENCE = "experience"
    INTERNSHIP = "internship"
    PROJECTS = "projects"
    EDUCATION = "education"
    CERTIFICATIONS = "certifications"
    LANGUAGES = "languages"
    PUBLICATIONS = "publications"
    AWARDS = "awards"
    VOLUNTEERING = "volunteering"
    REFERENCES = "references"
    CONTACT = "contact"
    UNKNOWN = "unknown"


class SeniorityLevel(StrEnum):
    """Seniority ladder used for both job postings and CV inference."""

    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"

    @property
    def rank(self) -> int:
        return _SENIORITY_RANK[self]


_SENIORITY_RANK: dict[SeniorityLevel, int] = {
    SeniorityLevel.INTERN: 0,
    SeniorityLevel.JUNIOR: 1,
    SeniorityLevel.MID: 2,
    SeniorityLevel.SENIOR: 3,
    SeniorityLevel.LEAD: 4,
    SeniorityLevel.UNKNOWN: -1,
}


class EducationLevel(StrEnum):
    """Formal education degrees, ordered by :pyattr:`rank`."""

    HIGH_SCHOOL = "high_school"
    ASSOCIATE = "associate"
    BACHELOR = "bachelor"
    MASTER = "master"
    PHD = "phd"
    UNKNOWN = "unknown"

    @property
    def rank(self) -> int:
        return _EDUCATION_RANK[self]


_EDUCATION_RANK: dict[EducationLevel, int] = {
    EducationLevel.HIGH_SCHOOL: 0,
    EducationLevel.ASSOCIATE: 1,
    EducationLevel.BACHELOR: 2,
    EducationLevel.MASTER: 3,
    EducationLevel.PHD: 4,
    EducationLevel.UNKNOWN: -1,
}


class EmploymentType(StrEnum):
    """Nature of an experience entry, when it can be determined."""

    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    INTERNSHIP = "internship"
    FREELANCE = "freelance"
    CONTRACT = "contract"
    UNKNOWN = "unknown"


class ExperienceFitVerdict(StrEnum):
    """Outcome of comparing required years against detected years."""

    EXCEEDS = "exceeds"
    MEETS = "meets"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"
    NOT_REQUIRED = "not_required"
    UNDETERMINED = "undetermined"


class EducationFitVerdict(StrEnum):
    """Outcome of comparing the posting's education demand against the CV."""

    MEETS = "meets"
    IN_PROGRESS = "in_progress"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"
    NOT_REQUIRED = "not_required"
    UNDETERMINED = "undetermined"
