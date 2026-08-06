"""The role name of a posting, its seniority and its language expectations."""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.domain.enums import SeniorityLevel
from app.nlp.experience_extractor import aligned_fold, best_marker, clean_segment, compile_markers
from app.nlp.section_detector import HeadingVocabulary
from app.nlp.text_preprocessor import fold, split_lines
from app.parsers.job.blocks import Item
from app.parsers.job.text import alternation_pattern, lookup, unique_folded

# ------------------------------------------------------------------- tuning
#: Seniority markers trusted inside the title only: with suffix tolerance
#: "mimar"/"architect" also match "mimari"/"architecture" and "uzman" matches
#: "uzmanlık", words every technical posting body contains.
TITLE_ONLY_SENIORITY_MARKERS: frozenset[str] = frozenset({"mimar", "architect", "uzman"})

#: How far into the posting a seniority word still describes the role.
SENIORITY_SEARCH_CHARS = 400
#: Only the opening lines may hold the title.
MAX_TITLE_SCAN_LINES = 5
MIN_TITLE_CHARS = 3
MAX_TITLE_CHARS = 100
MAX_TITLE_WORDS = 12
#: Repeated stripping handles "... (m/f/d) - Remote - Full-time".
MAX_TITLE_TAG_STRIPS = 3

MAX_LANGUAGE_REQUIREMENTS = 6
MAX_LANGUAGE_LEVELS = 3

# ------------------------------------------------------------------ regexes
_WHITESPACE_RE = re.compile(r"\s+")
#: "(m/f/d)", "(m/w/d)", "(k/e)" — a gender notation, never part of the role.
GENDER_NOTATION_RE = re.compile(r"\s*\((?:[mfdwkehxgn](?:\s*/\s*[mfdwkehxgn]){1,3})\)")
#: A trailing work-mode or employment tag. Seniority words are not listed here
#: on purpose: "Intern"/"Stajyer" belong to the role and must survive.
TITLE_TAG_RE = re.compile(
    r"\s*(?:[-–—|/]|\()\s*"
    r"(?:remote|hybrid|on[\s-]?site|onsite|uzaktan|hibrit|ofisten"
    r"|full[\s-]?time|part[\s-]?time|tam zamanli|yari zamanli)"
    r"\s*\)?\s*$"
)

LANGUAGE_NAMES: tuple[str, ...] = (
    "İngilizce",
    "English",
    "Almanca",
    "German",
    "Fransızca",
    "French",
    "İspanyolca",
    "Spanish",
    "İtalyanca",
    "Italian",
    "Arapça",
    "Arabic",
    "Rusça",
    "Russian",
    "Çince",
    "Chinese",
    "Japonca",
    "Japanese",
    "Türkçe",
    "Turkish",
)
PROFICIENCY_TERMS: tuple[str, ...] = (
    "Akıcı",
    "İleri seviye",
    "İleri düzey",
    "Çok iyi derecede",
    "İyi derecede",
    "Orta seviye",
    "Ana dil",
    "Advanced",
    "Fluent",
    "Native",
    "Upper intermediate",
    "Intermediate",
    "Business level",
    "Professional working proficiency",
)
CEFR_RE = re.compile(r"(?<!\w)([abc][12])(?!\w)")
CEFR_CODES: frozenset[str] = frozenset({"A1", "A2", "B1", "B2", "C1", "C2"})

_LANGUAGE_LOOKUP = lookup(LANGUAGE_NAMES)
LANGUAGE_NAME_RE = alternation_pattern(_LANGUAGE_LOOKUP)
_PROFICIENCY_LOOKUP = lookup(PROFICIENCY_TERMS)
PROFICIENCY_RE = alternation_pattern(_PROFICIENCY_LOOKUP)


class MetadataReader:
    """Reads the role name of a posting and the seniority it implies."""

    def __init__(self, vocabulary: HeadingVocabulary) -> None:
        self._vocabulary = vocabulary
        self._title_seniority_markers = compile_markers(vocabulary.seniority_markers)
        self._body_seniority_markers = compile_markers(
            {
                level: tuple(value for value in values if value not in TITLE_ONLY_SENIORITY_MARKERS)
                for level, values in vocabulary.seniority_markers.items()
            }
        )

    def title(self, text: str) -> str | None:
        """The role name, taken from the first line that reads like one."""
        for line in split_lines(text)[:MAX_TITLE_SCAN_LINES]:
            if self._vocabulary.match_job_heading_line(line) is not None:
                continue
            candidate = _clean_title(line)
            if candidate is not None:
                return candidate
        return None

    def seniority(self, title: str | None, text: str) -> SeniorityLevel:
        """Seniority from the title, falling back to the opening paragraphs."""
        if title:
            found = best_marker(self._title_seniority_markers, fold(title))
            if found is not None:
                return found[0]
        head = fold(text[:SENIORITY_SEARCH_CHARS])
        found = best_marker(self._body_seniority_markers, head)
        return found[0] if found is not None else SeniorityLevel.UNKNOWN


# --------------------------------------------------------- module helpers
def language_requirements(items: Sequence[Item]) -> list[str]:
    """Spoken-language expectations, each with the level stated beside it."""
    entries: list[str] = []
    for item in items:
        if not item.is_body:
            continue
        folded = fold(item.text)
        levels = _language_levels(folded)
        names = unique_folded(
            _LANGUAGE_LOOKUP[match.group(0)] for match in LANGUAGE_NAME_RE.finditer(folded)
        )
        if names:
            entries.extend(_format_language(name, levels) for name in names)
        else:
            # A CEFR code stands on its own; "ileri düzey" does not — in
            # "ileri düzey Python bilgisi" it qualifies a technology.
            entries.extend(level for level in levels if level in CEFR_CODES)
    return unique_folded(entries)[:MAX_LANGUAGE_REQUIREMENTS]


def _clean_title(line: str) -> str | None:
    """Strip the decoration a posting hangs off its role name."""
    if not line.strip():
        return None
    text = _remove_matches(line, GENDER_NOTATION_RE)
    for _ in range(MAX_TITLE_TAG_STRIPS):
        stripped = _remove_matches(text, TITLE_TAG_RE)
        if stripped == text:
            break
        text = stripped
    candidate = clean_segment(_WHITESPACE_RE.sub(" ", text))
    if not MIN_TITLE_CHARS <= len(candidate) <= MAX_TITLE_CHARS:
        return None
    if len(candidate.split()) > MAX_TITLE_WORDS:
        return None
    return candidate if any(char.isalpha() for char in candidate) else None


def _remove_matches(text: str, pattern: re.Pattern[str]) -> str:
    """Delete every occurrence of a folded-ASCII ``pattern`` from ``text``."""
    source, folded = aligned_fold(text)
    spans = [match.span() for match in pattern.finditer(folded)]
    if not spans:
        return source
    parts: list[str] = []
    cursor = 0
    for start, end in spans:
        parts.append(source[cursor:start])
        cursor = end
    parts.append(source[cursor:])
    return "".join(parts)


def _language_levels(folded: str) -> list[str]:
    """CEFR codes and proficiency wording found in one item, in order."""
    found: list[tuple[int, str]] = [
        (match.start(), match.group(1).upper()) for match in CEFR_RE.finditer(folded)
    ]
    found.extend(
        (match.start(), _PROFICIENCY_LOOKUP[match.group(0)])
        for match in PROFICIENCY_RE.finditer(folded)
    )
    found.sort(key=lambda item: item[0])
    return unique_folded(value for _, value in found)[:MAX_LANGUAGE_LEVELS]


def _format_language(name: str, levels: Sequence[str]) -> str:
    return f"{name} ({', '.join(levels)})" if levels else name
