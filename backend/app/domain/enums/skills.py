"""Skill taxonomy and skill-matching enumerations."""

from __future__ import annotations

from enum import StrEnum


class SkillCategory(StrEnum):
    """Top level buckets of the skill taxonomy."""

    PROGRAMMING_LANGUAGES = "Programming Languages"
    FRONTEND = "Frontend"
    BACKEND = "Backend"
    MOBILE = "Mobile"
    DATABASES = "Databases"
    DATA_SCIENCE = "Data Science"
    MACHINE_LEARNING = "Machine Learning"
    DEEP_LEARNING = "Deep Learning"
    NLP = "NLP"
    COMPUTER_VISION = "Computer Vision"
    CLOUD = "Cloud"
    DEVOPS = "DevOps"
    TESTING = "Testing"
    VERSION_CONTROL = "Version Control"
    OPERATING_SYSTEMS = "Operating Systems"
    EMBEDDED_SYSTEMS = "Embedded Systems"
    PROJECT_MANAGEMENT = "Project Management"
    SOFT_SKILLS = "Soft Skills"


class RequirementLevel(StrEnum):
    """How strongly the job posting demands a skill."""

    REQUIRED = "required"
    PREFERRED = "preferred"
    UNSPECIFIED = "unspecified"


class MatchType(StrEnum):
    """Technique that produced a skill match, ordered from strongest to weakest."""

    EXACT = "exact"
    NORMALIZED = "normalized"
    ALIAS = "alias"
    TOKEN = "token"  # noqa: S105 - a matching technique, not a credential
    FUZZY = "fuzzy"
    SEMANTIC = "semantic"


#: Confidence ceiling per match technique. A fuzzy hit can never claim the
#: certainty of an exact string match, regardless of the raw similarity value.
MATCH_TYPE_CEILING: dict[MatchType, float] = {
    MatchType.EXACT: 1.0,
    MatchType.NORMALIZED: 0.99,
    MatchType.ALIAS: 0.98,
    MatchType.TOKEN: 0.92,
    MatchType.FUZZY: 0.88,
    MatchType.SEMANTIC: 0.82,
}


class SkillMatchStatus(StrEnum):
    """Bucket a job requirement falls into after matching."""

    MATCHED = "matched"
    PARTIAL = "partial"
    MISSING = "missing"


class EvidenceKind(StrEnum):
    """Where in the CV the supporting evidence for a match was found."""

    SUMMARY = "summary"
    SKILLS = "skills"
    EXPERIENCE = "experience"
    PROJECT = "project"
    EDUCATION = "education"
    CERTIFICATION = "certification"
    OTHER = "other"
