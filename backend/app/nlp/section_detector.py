"""Heading vocabulary and CV section segmentation.

This module owns the single loader for ``app/data/section_headings.json``.
Keeping the vocabulary in one cached place means the parsers, the extractors
and the job-posting reader all agree on what counts as a heading, and the data
file can be extended without touching Python.

Real CVs are hostile to naive segmentation: headings arrive ALL-CAPS, decorated
with dashes, suffixed with a colon, or glued to their first content line
(``"EĞİTİM: Hacettepe Üniversitesi"``). Some CVs have no headings at all. Every
one of those shapes is handled here so that downstream code can assume it always
receives at least one usable section.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import TypeVar

from rapidfuzz import fuzz, process

from app.core.config import DATA_DIR
from app.core.logging import get_logger
from app.domain.enums import (
    CVSectionType,
    EducationLevel,
    EmploymentType,
    RequirementLevel,
    SeniorityLevel,
)
from app.nlp.text_preprocessor import fold, is_bullet_line
from app.schemas.cv import CVSection

__all__ = [
    "ALL_CAPS_HEADING_CONFIDENCE",
    "EXACT_HEADING_CONFIDENCE",
    "FUZZY_HEADING_CONFIDENCE",
    "JOB_SECTION_KEYS",
    "NO_HEADING_CONFIDENCE",
    "SECTION_HEADINGS_FILE",
    "CvHeadingMatch",
    "HeadingVocabulary",
    "JobHeadingMatch",
    "SectionDetector",
    "get_heading_vocabulary",
    "load_heading_vocabulary",
]

_logger = get_logger(__name__)

SECTION_HEADINGS_FILE = DATA_DIR / "section_headings.json"

#: The only block kinds a job posting is split into. Mirrors the data file.
JOB_SECTION_KEYS: tuple[str, ...] = (
    "responsibilities",
    "required",
    "preferred",
    "benefits",
    "company",
)

# ------------------------------------------------------------------ tuning
#: A heading is a short label, not a sentence.
MAX_HEADING_CHARS = 60
MAX_HEADING_WORDS = 6
#: Shorter fragments fuzz into anything, so they must match exactly.
MIN_FUZZY_HEADING_CHARS = 4
#: RapidFuzz ``token_set_ratio`` threshold for an approximate heading hit.
FUZZY_HEADING_CUTOFF = 90.0
#: Minimum length of an ALL-CAPS line before it may act as a heading.
MIN_ALL_CAPS_CHARS = 3
#: When more than this share of the document is ALL-CAPS the casing carries no
#: information (some CVs are typeset entirely in capitals) and the heuristic is
#: switched off instead of shredding the document into fake sections.
MAX_ALL_CAPS_RATIO = 0.5

#: Confidence of a heading that equals a vocabulary entry after normalisation.
EXACT_HEADING_CONFIDENCE = 0.95
#: Confidence of a RapidFuzz heading hit.
FUZZY_HEADING_CONFIDENCE = 0.8
#: Confidence of an ALL-CAPS line that matches no known heading.
ALL_CAPS_HEADING_CONFIDENCE = 0.5
#: Confidence of the inferred block that precedes the first heading.
PREAMBLE_CONFIDENCE = 0.5
#: Confidence of the single fallback section used for heading-less documents.
NO_HEADING_CONFIDENCE = 0.25

#: The pre-heading block is treated as a written summary only when it reads
#: like prose rather than like a contact card.
PROSE_MIN_WORDS = 14
PROSE_MIN_WORDS_PER_LINE = 7.0

#: Leading/trailing decoration that carries no meaning on a heading line.
#: The en dash and em dash below are intentional, hence the rule suppression.
_DECORATION_CHARS = " \t:;.,·|=~_*—–-•▪◦‣∙#>»«<()[]"

_WHITESPACE_RE = re.compile(r"\s+")
#: Characters that mark a line as an enumeration of values rather than a label.
_LIST_PUNCTUATION = (",", ";", "•", "|", "/")
#: A line closing on one of these is a sentence, so it may not be fuzzy-matched.
_SENTENCE_END_CHARS = (".", "!", "?", "…")
#: Contact-card signals, written in :func:`fold`-ed form because they are
#: matched against folded text. The bracketed entries are the placeholders the
#: PII filter leaves behind, so a redacted contact block is still recognised.
_CONTACT_MARKER_RE = re.compile(
    r"@"
    r"|\+90"
    r"|\d{7,}"
    r"|\b(?:tel|gsm|telefon|phone|mobile|e-?posta|e-?mail|adres|address|linkedin|github)\b"
    r"|\[(?:e-posta|telefon|baglanti|adres|kimlik-no|dogum-tarihi|kisisel-bilgi)\]"
)

_KeyT = TypeVar("_KeyT")
_EnumT = TypeVar("_EnumT", bound=StrEnum)


# --------------------------------------------------------------- normalising
def normalize_heading(value: str) -> str:
    """Return the comparison key of a heading candidate.

    Folds case and accents, drops surrounding decoration (``"— EĞİTİM :"``) and
    collapses inner whitespace, so that every spelling of one heading lands on
    the same key.
    """
    cleaned = fold(value).strip().strip(_DECORATION_CHARS).strip()
    return _WHITESPACE_RE.sub(" ", cleaned)


def _is_heading_shaped(normalized: str) -> bool:
    """True when a normalised line is short enough to be a section label."""
    if not normalized or len(normalized) > MAX_HEADING_CHARS:
        return False
    return 0 < len(normalized.split()) <= MAX_HEADING_WORDS


def _is_all_caps_heading(line: str) -> bool:
    """True when a line is a capitalised label with no vocabulary match.

    Enumerations (``"PYTHON, JAVA, SQL"``) are excluded: commas and pipes mean
    the line is content that merely happens to be shouted.
    """
    core = line.strip().strip(_DECORATION_CHARS).strip()
    if len(core) < MIN_ALL_CAPS_CHARS or any(mark in core for mark in _LIST_PUNCTUATION):
        return False
    letters = [char for char in core if char.isalpha()]
    if len(letters) < MIN_ALL_CAPS_CHARS or any(char.islower() for char in letters):
        return False
    return _is_heading_shaped(normalize_heading(core))


# ------------------------------------------------------------------ matching
@dataclass(frozen=True, slots=True)
class CvHeadingMatch:
    """A CV heading recognised on one physical line."""

    section_type: CVSectionType
    #: Heading text exactly as it appears in the document.
    heading: str
    confidence: float
    #: Content that shared the heading's line (after ``"EĞİTİM:"``), else ``""``.
    inline_content: str


@dataclass(frozen=True, slots=True)
class JobHeadingMatch:
    """A job-posting block heading recognised on one physical line."""

    section_key: str
    heading: str
    confidence: float
    inline_content: str


def _lookup_heading(
    text: str,
    lookup: Mapping[str, _KeyT],
    choices: Sequence[str],
    *,
    allow_fuzzy: bool = True,
) -> tuple[_KeyT, float] | None:
    """Resolve one heading candidate exactly, then approximately."""
    key = normalize_heading(text)
    if not key:
        return None
    exact = lookup.get(key)
    if exact is not None:
        return exact, EXACT_HEADING_CONFIDENCE
    if not allow_fuzzy or len(key) < MIN_FUZZY_HEADING_CHARS or not _is_heading_shaped(key):
        return None
    best = process.extractOne(
        key,
        choices,
        scorer=fuzz.token_set_ratio,
        score_cutoff=FUZZY_HEADING_CUTOFF,
    )
    if best is None:
        return None
    matched: str = best[0]
    return lookup[matched], FUZZY_HEADING_CONFIDENCE


def _match_line(
    line: str,
    lookup: Mapping[str, _KeyT],
    choices: Sequence[str],
) -> tuple[_KeyT, str, float, str] | None:
    """Match a whole line, falling back to the part before a colon.

    Returns ``(key, heading_text, confidence, inline_content)``.

    ``token_set_ratio`` scores a heading that is a subset of the line at 100, so
    ``"projeler"`` would happily swallow the sentence ``"Yeni projeler geliştirdim."``.
    Bullet items and lines that close like a sentence are therefore barred from
    the fuzzy tier; an exact vocabulary hit is still honoured, which keeps
    decorated headings such as ``"— EĞİTİM —"`` working.
    """
    stripped = line.strip()
    if not stripped:
        return None
    allow_fuzzy = not is_bullet_line(stripped) and not stripped.endswith(_SENTENCE_END_CHARS)

    whole = _lookup_heading(stripped, lookup, choices, allow_fuzzy=allow_fuzzy)
    if whole is not None:
        return whole[0], stripped, whole[1], ""

    prefix, separator, remainder = stripped.partition(":")
    if not separator:
        return None
    prefix = prefix.strip()
    if not _is_heading_shaped(normalize_heading(prefix)):
        return None
    inline = _lookup_heading(prefix, lookup, choices, allow_fuzzy=allow_fuzzy)
    if inline is None:
        return None
    return inline[0], prefix, inline[1], remainder.strip()


# ---------------------------------------------------------------- vocabulary
@dataclass(frozen=True, slots=True)
class HeadingVocabulary:
    """Read-only view over ``section_headings.json``.

    Section heading lists are stored normalised (folded, decoration-stripped);
    marker lists are only :func:`fold`-ed, because a marker's trailing
    separator can be significant (``"jr "`` must not collapse into ``"jr"``).
    Both forms are therefore ready to be compared against folded document text
    without any further processing by the caller.
    """

    cv_sections: Mapping[CVSectionType, tuple[str, ...]]
    job_sections: Mapping[str, tuple[str, ...]]
    requirement_markers: Mapping[RequirementLevel, tuple[str, ...]]
    seniority_markers: Mapping[SeniorityLevel, tuple[str, ...]]
    education_markers: Mapping[EducationLevel, tuple[str, ...]]
    employment_markers: Mapping[EmploymentType, tuple[str, ...]]
    ongoing_markers: tuple[str, ...]

    # Reverse indexes, derived from the mappings above.
    _cv_lookup: Mapping[str, CVSectionType] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )
    _cv_choices: tuple[str, ...] = field(init=False, repr=False, compare=False, default=())
    _job_lookup: Mapping[str, str] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )
    _job_choices: tuple[str, ...] = field(init=False, repr=False, compare=False, default=())

    def __post_init__(self) -> None:
        cv_lookup = _build_lookup(self.cv_sections, "cv_sections")
        job_lookup = _build_lookup(self.job_sections, "job_sections")
        object.__setattr__(self, "_cv_lookup", MappingProxyType(cv_lookup))
        object.__setattr__(self, "_cv_choices", tuple(cv_lookup))
        object.__setattr__(self, "_job_lookup", MappingProxyType(job_lookup))
        object.__setattr__(self, "_job_choices", tuple(job_lookup))

    # ------------------------------------------------------------ CV headings
    def match_cv_heading(self, line: str) -> tuple[CVSectionType, float] | None:
        """Return the CV section a line announces, with its confidence."""
        found = self.match_cv_heading_line(line)
        if found is None:
            return None
        return found.section_type, found.confidence

    def match_cv_heading_line(self, line: str) -> CvHeadingMatch | None:
        """Like :meth:`match_cv_heading` but also reports inline content."""
        result = _match_line(line, self._cv_lookup, self._cv_choices)
        if result is None:
            return None
        section_type, heading, confidence, inline = result
        return CvHeadingMatch(
            section_type=section_type,
            heading=heading,
            confidence=confidence,
            inline_content=inline,
        )

    # ----------------------------------------------------------- job headings
    def match_job_heading(self, line: str) -> tuple[str, float] | None:
        """Return the job-posting block key a line announces."""
        found = self.match_job_heading_line(line)
        if found is None:
            return None
        return found.section_key, found.confidence

    def match_job_heading_line(self, line: str) -> JobHeadingMatch | None:
        """Like :meth:`match_job_heading` but also reports inline content."""
        result = _match_line(line, self._job_lookup, self._job_choices)
        if result is None:
            return None
        section_key, heading, confidence, inline = result
        return JobHeadingMatch(
            section_key=section_key,
            heading=heading,
            confidence=confidence,
            inline_content=inline,
        )


def _build_lookup(
    mapping: Mapping[_KeyT, tuple[str, ...]],
    context: str,
) -> dict[str, _KeyT]:
    """Invert a ``{key: headings}`` mapping into ``{normalised heading: key}``.

    A heading claimed by two different keys is a data bug that would make
    detection order-dependent, so it fails loudly at load time.
    """
    lookup: dict[str, _KeyT] = {}
    for key, headings in mapping.items():
        for heading in headings:
            normalized = normalize_heading(heading)
            if not normalized:
                continue
            existing = lookup.get(normalized)
            if existing is not None and existing != key:
                raise ValueError(
                    f"section_headings.json: {context} heading {normalized!r} is claimed by "
                    f"both {existing!r} and {key!r}"
                )
            lookup[normalized] = key
    return lookup


# -------------------------------------------------------------------- loading
def _string_tuple(raw: object, context: str, normalizer: Callable[[str], str]) -> tuple[str, ...]:
    """Normalise a JSON string list, dropping blanks and duplicates in order."""
    if not isinstance(raw, list):
        raise ValueError(f"section_headings.json: '{context}' must be a list of strings")
    ordered: dict[str, None] = {}
    for item in raw:
        if not isinstance(item, str):
            raise ValueError(f"section_headings.json: '{context}' must contain only strings")
        value = normalizer(item)
        if value:
            ordered[value] = None
    return tuple(ordered)


def _object_section(payload: Mapping[str, object], key: str) -> Mapping[str, object]:
    raw = payload.get(key)
    if not isinstance(raw, dict):
        raise ValueError(f"section_headings.json: '{key}' must be an object")
    return {str(name): value for name, value in raw.items()}


def _enum_map(
    payload: Mapping[str, object],
    key: str,
    enum_cls: type[_EnumT],
    normalizer: Callable[[str], str],
) -> dict[_EnumT, tuple[str, ...]]:
    """Read a ``{enum value: [strings]}`` block, rejecting unknown members."""
    result: dict[_EnumT, tuple[str, ...]] = {}
    for name, values in _object_section(payload, key).items():
        try:
            member = enum_cls(name)
        except ValueError as error:
            raise ValueError(
                f"section_headings.json: unknown {key} key {name!r} for {enum_cls.__name__}"
            ) from error
        entries = _string_tuple(values, f"{key}.{name}", normalizer)
        if entries:
            result[member] = entries
    return result


def _marker_fold(value: str) -> str:
    """Fold a marker without touching its separators."""
    return fold(value)


def load_heading_vocabulary(path: Path = SECTION_HEADINGS_FILE) -> HeadingVocabulary:
    """Read and index the heading data file.

    Raises ``ValueError`` on a malformed or inconsistent file so that a broken
    deployment fails at startup instead of silently detecting no sections.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("section_headings.json: top level value must be an object")
    document: Mapping[str, object] = {str(name): value for name, value in payload.items()}

    job_sections: dict[str, tuple[str, ...]] = {}
    for name, values in _object_section(document, "job_sections").items():
        if name not in JOB_SECTION_KEYS:
            raise ValueError(f"section_headings.json: unknown job_sections key {name!r}")
        entries = _string_tuple(values, f"job_sections.{name}", normalize_heading)
        if entries:
            job_sections[name] = entries

    vocabulary = HeadingVocabulary(
        cv_sections=MappingProxyType(
            _enum_map(document, "cv_sections", CVSectionType, normalize_heading)
        ),
        job_sections=MappingProxyType(job_sections),
        requirement_markers=MappingProxyType(
            _enum_map(document, "requirement_markers", RequirementLevel, _marker_fold)
        ),
        seniority_markers=MappingProxyType(
            _enum_map(document, "seniority_markers", SeniorityLevel, _marker_fold)
        ),
        education_markers=MappingProxyType(
            _enum_map(document, "education_markers", EducationLevel, _marker_fold)
        ),
        employment_markers=MappingProxyType(
            _enum_map(document, "employment_markers", EmploymentType, _marker_fold)
        ),
        ongoing_markers=_string_tuple(
            document.get("ongoing_markers"), "ongoing_markers", _marker_fold
        ),
    )
    _logger.debug(
        "heading vocabulary loaded",
        extra={
            "cv_section_types": len(vocabulary.cv_sections),
            "job_section_keys": len(vocabulary.job_sections),
            "ongoing_markers": len(vocabulary.ongoing_markers),
        },
    )
    return vocabulary


@functools.lru_cache(maxsize=1)
def get_heading_vocabulary() -> HeadingVocabulary:
    """Process-wide heading vocabulary singleton.

    Every module that needs heading data must go through this function; the
    JSON file is deliberately opened in exactly one place.
    """
    return load_heading_vocabulary()


# ------------------------------------------------------------------ detection
@dataclass(frozen=True, slots=True)
class _Boundary:
    """A line that starts a new section."""

    line_index: int
    section_type: CVSectionType
    heading: str
    confidence: float
    inline_content: str


def _looks_like_prose(block: str) -> bool:
    """True when a heading-less opening block reads like a written summary.

    A contact card is short, line-broken and full of contact signals; a profile
    paragraph is neither. Redaction placeholders left by the PII filter count as
    contact signals, so an anonymised header is still classified correctly.
    """
    lines = [line for line in block.split("\n") if line.strip()]
    if not lines:
        return False
    if _CONTACT_MARKER_RE.search(fold(block)):
        return False
    words = block.split()
    if len(words) < PROSE_MIN_WORDS:
        return False
    return len(words) / len(lines) >= PROSE_MIN_WORDS_PER_LINE


class SectionDetector:
    """Splits a CV into classified, line-addressed sections.

    The detector never fails: a document whose layout defeats every heuristic
    still comes back as one low-confidence ``UNKNOWN`` section covering the
    whole text, so the rest of the pipeline has something to work with.
    """

    def __init__(self, vocabulary: HeadingVocabulary | None = None) -> None:
        self._vocabulary = vocabulary if vocabulary is not None else get_heading_vocabulary()

    def detect(self, text: str) -> list[CVSection]:
        """Segment ``text`` (expected to be :func:`clean_text`-ed) into sections.

        ``start_line`` is the index of the heading line itself and ``end_line``
        the last non-empty line that belongs to the section, both zero-based
        against ``text.splitlines()``.
        """
        lines = text.splitlines()
        if not any(line.strip() for line in lines):
            return []

        boundaries = self._find_boundaries(lines)
        if not boundaries:
            return [self._whole_document_section(lines)]

        sections: list[CVSection] = []
        preamble = self._preamble_section(lines, boundaries[0].line_index)
        if preamble is not None:
            sections.append(preamble)

        for position, boundary in enumerate(boundaries):
            is_last = position + 1 == len(boundaries)
            raw_end = len(lines) - 1 if is_last else boundaries[position + 1].line_index - 1
            end_line = _last_content_line(lines, boundary.line_index, raw_end)
            body = lines[boundary.line_index + 1 : end_line + 1]
            parts = [boundary.inline_content, *body] if boundary.inline_content else body
            sections.append(
                CVSection(
                    section_type=boundary.section_type,
                    heading=boundary.heading,
                    content="\n".join(parts).strip(),
                    start_line=boundary.line_index,
                    end_line=end_line,
                    confidence=boundary.confidence,
                )
            )
        return sections

    # ---------------------------------------------------------------- helpers
    def _find_boundaries(self, lines: Sequence[str]) -> list[_Boundary]:
        """Collect every line that opens a section, in document order."""
        known: list[_Boundary] = []
        shouted: list[_Boundary] = []
        non_empty = 0

        for index, line in enumerate(lines):
            if not line.strip():
                continue
            non_empty += 1
            match = self._vocabulary.match_cv_heading_line(line)
            if match is not None:
                known.append(
                    _Boundary(
                        line_index=index,
                        section_type=match.section_type,
                        heading=match.heading,
                        confidence=match.confidence,
                        inline_content=match.inline_content,
                    )
                )
                continue
            if _is_all_caps_heading(line):
                shouted.append(
                    _Boundary(
                        line_index=index,
                        section_type=CVSectionType.UNKNOWN,
                        heading=line.strip().strip(_DECORATION_CHARS).strip(),
                        confidence=ALL_CAPS_HEADING_CONFIDENCE,
                        inline_content="",
                    )
                )

        if shouted and len(shouted) <= MAX_ALL_CAPS_RATIO * non_empty:
            return sorted([*known, *shouted], key=lambda item: item.line_index)
        return known

    def _preamble_section(self, lines: Sequence[str], first_heading: int) -> CVSection | None:
        """Classify everything above the first heading as summary or contact."""
        indices = [index for index in range(first_heading) if lines[index].strip()]
        if not indices:
            return None
        start, end = indices[0], indices[-1]
        content = "\n".join(lines[start : end + 1]).strip()
        if not content:
            return None
        section_type = (
            CVSectionType.SUMMARY if _looks_like_prose(content) else CVSectionType.CONTACT
        )
        return CVSection(
            section_type=section_type,
            heading=None,
            content=content,
            start_line=start,
            end_line=end,
            confidence=PREAMBLE_CONFIDENCE,
        )

    def _whole_document_section(self, lines: Sequence[str]) -> CVSection:
        """Fallback for CVs whose layout exposes no heading at all."""
        indices = [index for index, line in enumerate(lines) if line.strip()]
        start, end = indices[0], indices[-1]
        return CVSection(
            section_type=CVSectionType.UNKNOWN,
            heading=None,
            content="\n".join(lines[start : end + 1]).strip(),
            start_line=start,
            end_line=end,
            confidence=NO_HEADING_CONFIDENCE,
        )


def _last_content_line(lines: Sequence[str], start: int, end: int) -> int:
    """Walk ``end`` back over the blank lines that separate two sections."""
    index = end
    while index > start and not lines[index].strip():
        index -= 1
    return index
