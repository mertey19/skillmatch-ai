"""Years-of-experience and education demands read out of a posting."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.enums import EducationLevel, RequirementLevel
from app.nlp.experience_extractor import aligned_fold, clean_segment, compile_markers
from app.nlp.section_detector import HeadingVocabulary
from app.nlp.text_preprocessor import fold
from app.parsers.job.blocks import Block, Item
from app.parsers.job.text import alternation_pattern, lookup, matched_keys, unique_folded
from app.privacy.pii_filter import PiiFilter
from app.schemas.job import EducationRequirement, ExperienceRequirement

# ------------------------------------------------------------------- tuning
MAX_FIELDS_OF_STUDY = 8
MAX_FIELD_CHARS = 60
#: Longest evidence quote kept on a requirement.
EVIDENCE_MAX_CHARS = 200
#: Upper bound of a believable years-of-experience demand (schema allows 50).
MAX_REQUIRED_YEARS = 50.0

#: Confidence per years-of-experience pattern, strongest wording first.
EXPERIENCE_EXPLICIT_MINIMUM_CONFIDENCE = 0.95
EXPERIENCE_RANGE_CONFIDENCE = 0.9
EXPERIENCE_OPEN_ENDED_CONFIDENCE = 0.85
EXPERIENCE_IMPLIED_CONFIDENCE = 0.8

#: Confidence of an education demand, by how explicitly it was stated.
EDUCATION_REQUIRED_CONFIDENCE = 0.9
EDUCATION_UNSPECIFIED_CONFIDENCE = 0.65
EDUCATION_PREFERRED_ONLY_CONFIDENCE = 0.6
EDUCATION_FIELD_ONLY_CONFIDENCE = 0.5

# ------------------------------------------------------------------ regexes
#: A leading article on a captured field name ("a quantitative field").
_FIELD_ARTICLE_RE = re.compile(r"^(?:an?|the|bir)\s+", re.IGNORECASE)

_YEAR_UNIT = r"(?:yil\w*|sene\w*|years?|yrs?)"
_MINIMUM_LABEL = r"(?:en az(?:indan)?|asgari|minimum|min\.|at least|over|more than|no less than)"
#: "en az 3 yıl" / "minimum 3 years".
EXPERIENCE_MINIMUM_RE = re.compile(rf"{_MINIMUM_LABEL}\s*(?P<min>\d{{1,2}})\s*\+?\s*{_YEAR_UNIT}")
#: "3-5 yıl" / "3 to 5 years" / "2 ile 4 yıl".
EXPERIENCE_RANGE_RE = re.compile(
    rf"(?<!\d)(?P<min>\d{{1,2}})\s*(?:-|–|—|to|ile|ila)\s*(?P<max>\d{{1,2}})\s*\+?\s*{_YEAR_UNIT}"
)
#: "3 yıl ve üzeri".
EXPERIENCE_OVER_RE = re.compile(
    rf"(?<!\d)(?P<min>\d{{1,2}})\s*{_YEAR_UNIT}\s*(?:ve\s+)?(?:uzeri|uzerinde|ustu|ve ustu)"
)
#: "5+ yıl".
EXPERIENCE_PLUS_RE = re.compile(rf"(?<!\d)(?P<min>\d{{1,2}})\s*\+\s*{_YEAR_UNIT}")
#: "3 yıl yazılım geliştirme deneyimi" / "3 years of experience".
EXPERIENCE_IMPLIED_RE = re.compile(
    rf"(?<!\d)(?P<min>\d{{1,2}})\s*{_YEAR_UNIT}(?:\s+[\w.+#/-]+){{0,3}}?"
    r"\s*(?:deneyim\w*|tecrube\w*|experience)"
)
_EXPERIENCE_PATTERNS: tuple[tuple[re.Pattern[str], float], ...] = (
    (EXPERIENCE_MINIMUM_RE, EXPERIENCE_EXPLICIT_MINIMUM_CONFIDENCE),
    (EXPERIENCE_RANGE_RE, EXPERIENCE_RANGE_CONFIDENCE),
    (EXPERIENCE_OVER_RE, EXPERIENCE_RANGE_CONFIDENCE),
    (EXPERIENCE_PLUS_RE, EXPERIENCE_OPEN_ENDED_CONFIDENCE),
    (EXPERIENCE_IMPLIED_RE, EXPERIENCE_IMPLIED_CONFIDENCE),
)

STUDENT_RE = re.compile(
    r"(?<!\w)(?:ogrenci\w*|devam eden|okumakta|son sinif|student\w*"
    r"|currently enrolled|still enrolled)(?!\w)"
)
NEW_GRADUATE_RE = re.compile(
    r"(?<!\w)(?:yeni mezun\w*|new grad|new graduates?|entry[\s-]level)(?!\w)"
)
RELATED_FIELD_RE = re.compile(
    r"(?<!\w)(?:ilgili (?:bolum|muhendislik|alan|dal)\w{0,8}"
    r"|benzer (?:bolum|alan)\w{0,8}"
    r"|related (?:field|discipline|area|department)s?"
    r"|similar fields?|quantitative fields?)(?!\w)"
)
RELATED_FIELD_LABEL = "İlgili bölümler"

#: Study fields recognised by name. Only the vocabulary is static: an entry
#: reaches the output solely because the posting names it.
FIELD_NAMES: tuple[str, ...] = (
    "Bilgisayar Mühendisliği",
    "Yazılım Mühendisliği",
    "Bilgisayar Bilimleri",
    "Elektrik-Elektronik Mühendisliği",
    "Elektronik Mühendisliği",
    "Endüstri Mühendisliği",
    "Matematik Mühendisliği",
    "Yönetim Bilişim Sistemleri",
    "Bilişim Sistemleri Mühendisliği",
    "İstatistik",
    "Matematik",
    "Fizik",
    "Veri Bilimi",
    "Computer Engineering",
    "Computer Science",
    "Software Engineering",
    "Electrical Engineering",
    "Electronics Engineering",
    "Industrial Engineering",
    "Information Systems",
    "Data Science",
    "Statistics",
    "Mathematics",
    "Physics",
)
#: Generic nouns a field name may not consist of on its own.
_FIELD_NOISE: frozenset[str] = frozenset(
    {
        "muhendisligi",
        "muhendislik",
        "bolumu",
        "bolum",
        "ilgili",
        "benzer",
        "related",
        "similar",
        "engineering",
        "department",
    }
)
#: Coordinating words that end a captured field name.
_FIELD_STOP_SEQUENCES: tuple[str, ...] = (" veya ", " ya da ", " ve ", " or ", " and ")

#: "Bilgisayar Mühendisliği" style names, including ones outside the vocabulary.
TR_ENGINEERING_FIELD_RE = re.compile(r"(?<!\w)(?:[a-z0-9]+[\s-]){0,2}muhendisligi(?!\w)")
#: "Bilgisayar Bilimleri bölümünden mezun".
TR_DEPARTMENT_FIELD_RE = re.compile(r"(?<!\w)(?P<field>(?:[a-z0-9]+\s){1,3})bolum\w{0,8}(?!\w)")
#: "degree in Computer Science", "Department of Statistics".
EN_FIELD_RE = re.compile(
    r"(?<!\w)(?:department of|degree in|bachelor(?:'s)?(?:\s+degree)?\s+in"
    r"|master(?:'s)?(?:\s+degree)?\s+in|b\.?sc\.?\s+in|m\.?sc\.?\s+in"
    r"|major(?:ing)?\s+in|graduated?\s+in|studies\s+in)\s+"
    r"(?P<field>[a-z0-9][^,;.|\n]{2,60})"
)

_FIELD_LOOKUP = lookup(FIELD_NAMES)
FIELD_VOCABULARY_RE = alternation_pattern(_FIELD_LOOKUP)


# ------------------------------------------------------------ value objects
@dataclass(frozen=True, slots=True)
class _YearsCandidate:
    """One years-of-experience reading, ranked against the other readings."""

    min_years: float
    max_years: float | None
    raw_text: str
    confidence: float
    offset: int


class EducationReader:
    """Reads the degree and the field of study a posting asks for."""

    def __init__(self, vocabulary: HeadingVocabulary, pii: PiiFilter) -> None:
        self._markers = compile_markers(vocabulary.education_markers)
        self._pii = pii

    def read(self, items: Sequence[Item]) -> EducationRequirement:
        """Degree, field and student/new-graduate acceptance of the posting."""
        required: list[EducationLevel] = []
        unspecified: list[EducationLevel] = []
        preferred: list[EducationLevel] = []
        fields: list[str] = []
        evidence: str | None = None
        accepts_students = False
        accepts_new_graduates = False

        for item in items:
            if not item.is_body:
                continue
            source, folded = aligned_fold(item.text)
            accepts_students = accepts_students or STUDENT_RE.search(folded) is not None
            accepts_new_graduates = (
                accepts_new_graduates or NEW_GRADUATE_RE.search(folded) is not None
            )
            item_fields = _fields_of_study(source, folded)
            fields.extend(item_fields)
            levels = matched_keys(self._markers, folded)
            if not levels and not item_fields:
                continue
            if evidence is None:
                evidence = self._pii.redact_excerpt(item.text, max_chars=EVIDENCE_MAX_CHARS)
            if item.level is RequirementLevel.PREFERRED:
                preferred.extend(levels)
            elif item.level is RequirementLevel.REQUIRED:
                required.extend(levels)
            else:
                unspecified.extend(levels)

        demanded = required or unspecified
        minimum = min(demanded, key=_level_rank) if demanded else EducationLevel.UNKNOWN
        preferred_level = max(preferred, key=_level_rank) if preferred else EducationLevel.UNKNOWN
        if preferred_level is not EducationLevel.UNKNOWN and (
            minimum is not EducationLevel.UNKNOWN and preferred_level.rank <= minimum.rank
        ):
            # A "preferred" degree that is not above the minimum adds nothing.
            preferred_level = EducationLevel.UNKNOWN

        unique_fields = unique_folded(fields)[:MAX_FIELDS_OF_STUDY]
        is_specified = bool(
            demanded or preferred_level is not EducationLevel.UNKNOWN or unique_fields
        )
        return EducationRequirement(
            minimum_level=minimum,
            preferred_level=preferred_level,
            fields_of_study=unique_fields,
            accepts_students=accepts_students,
            accepts_new_graduates=accepts_new_graduates,
            raw_text=evidence if is_specified else None,
            confidence=_education_confidence(
                required=required,
                unspecified=unspecified,
                preferred=preferred,
                fields=unique_fields,
            ),
            is_specified=is_specified,
        )


# --------------------------------------------------------- module helpers
def experience_requirement(blocks: Sequence[Block]) -> ExperienceRequirement:
    """Years-of-experience demand, read from the job-describing blocks."""
    text = "\n".join(block.content for block in blocks if block.is_body)
    source, folded = aligned_fold(text)
    candidates: list[_YearsCandidate] = []
    for pattern, confidence in _EXPERIENCE_PATTERNS:
        for match in pattern.finditer(folded):
            candidate = _years_candidate(source, match, confidence)
            if candidate is not None:
                candidates.append(candidate)
    if not candidates:
        return ExperienceRequirement()

    best = min(candidates, key=lambda item: (-item.confidence, item.offset))
    return ExperienceRequirement(
        min_years=best.min_years,
        max_years=best.max_years,
        raw_text=best.raw_text,
        confidence=best.confidence,
        is_specified=True,
    )


def _years_candidate(
    source: str, match: re.Match[str], confidence: float
) -> _YearsCandidate | None:
    """Turn one regex hit into a comparable years-of-experience reading."""
    minimum = _years_value(match, "min")
    if minimum is None:
        return None
    maximum = _years_value(match, "max")
    if maximum is not None and maximum < minimum:
        return None
    return _YearsCandidate(
        min_years=minimum,
        max_years=maximum,
        raw_text=source[match.start() : match.end()].strip(),
        confidence=confidence,
        offset=match.start(),
    )


def _years_value(match: re.Match[str], group: str) -> float | None:
    """Read a numeric group, rejecting values no posting could mean."""
    raw = match.groupdict().get(group)
    if raw is None:
        return None
    value = float(raw)
    return value if 0.0 <= value <= MAX_REQUIRED_YEARS else None


def _level_rank(level: EducationLevel) -> int:
    return level.rank


def _education_confidence(
    *,
    required: Sequence[EducationLevel],
    unspecified: Sequence[EducationLevel],
    preferred: Sequence[EducationLevel],
    fields: Sequence[str],
) -> float:
    """How firmly the posting stated its education expectation."""
    if required:
        return EDUCATION_REQUIRED_CONFIDENCE
    if unspecified:
        return EDUCATION_UNSPECIFIED_CONFIDENCE
    if preferred:
        return EDUCATION_PREFERRED_ONLY_CONFIDENCE
    return EDUCATION_FIELD_ONLY_CONFIDENCE if fields else 0.0


def _fields_of_study(source: str, folded: str) -> list[str]:
    """Programme names one item mentions, in the order they appear."""
    found: list[tuple[int, str]] = []
    for match in FIELD_VOCABULARY_RE.finditer(folded):
        found.append((match.start(), _FIELD_LOOKUP[match.group(0)]))
    for match in TR_ENGINEERING_FIELD_RE.finditer(folded):
        found.append((match.start(), source[match.start() : match.end()]))
    for pattern in (TR_DEPARTMENT_FIELD_RE, EN_FIELD_RE):
        for match in pattern.finditer(folded):
            start, end = match.span("field")
            found.append((start, source[start:end]))
    if RELATED_FIELD_RE.search(folded) is not None:
        found.append((len(source), RELATED_FIELD_LABEL))

    found.sort(key=lambda item: item[0])
    fields: list[str] = []
    for _, raw in found:
        value = _trim_field(raw)
        if value is not None:
            fields.append(value)
    return fields


def _trim_field(value: str) -> str | None:
    """Cut a captured field at the first coordination and validate it."""
    candidate = value
    for stop in _FIELD_STOP_SEQUENCES:
        index = fold(candidate).find(stop)
        if index > 0:
            candidate = candidate[:index]
    candidate = clean_segment(_FIELD_ARTICLE_RE.sub("", clean_segment(candidate)))
    if not candidate or len(candidate) > MAX_FIELD_CHARS:
        return None
    if not any(char.isalpha() for char in candidate):
        return None
    return None if fold(candidate) in _FIELD_NOISE else candidate
