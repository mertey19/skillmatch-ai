"""Education section parsing.

The extractor records what a CV states about a degree — institution, level,
field, GPA, whether it is still running — and nothing else. Institution names
are stored verbatim and are **never** scored, ranked or compared against a
prestige list; the matching layer only ever sees the degree level and the
field of study.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import date

from app.core.logging import get_logger
from app.domain.enums import CVSectionType, EducationLevel
from app.nlp.experience_extractor import (
    DateRangeParser,
    ParsedPeriod,
    aligned_fold,
    best_marker,
    clean_segment,
    compile_markers,
    split_entry_blocks,
    utc_today,
)
from app.nlp.section_detector import get_heading_vocabulary
from app.nlp.text_preprocessor import fold
from app.schemas.cv import CVSection, DateRange, EducationEntry

_LOGGER = get_logger(__name__)

#: Words that identify the *institution* part of a line. Written out with
#: their Turkish inflections instead of a blanket suffix wildcard so that
#: ``lisans`` is never mistaken for ``lise``.
INSTITUTION_RE = re.compile(
    r"(?<!\w)(?:"
    r"universite(?:si|sinde|sinin|ler|leri)?|university|universities"
    r"|institute|enstitu(?:su|sunde|leri)?"
    r"|college|kolej(?:i)?"
    r"|high school|lise(?:si|sinde|leri)?"
    r"|school|okul(?:u|unda|lari)?"
    r"|academy|akademi(?:si)?"
    r"|yuksekokul(?:u)?|polytechnic"
    r"|faculty|fakulte(?:si)?"
    r")(?!\w)"
)

#: ``B.Sc. in Computer Science``, ``Department of Physics`` and friends.
FIELD_PREPOSITION_RE = re.compile(
    r"(?<!\w)(?:department of|dept\.? of|school of"
    r"|b\.?\s?sc?\.?\s+in|m\.?\s?sc?\.?\s+in|ph\.?d\.?\s+in"
    r"|bachelor(?:'s)?(?:\s+degree)?\s+in|master(?:'s)?(?:\s+degree)?\s+in"
    r"|doctorate\s+in|degree\s+in|major(?:ing|ed)?\s+in)\s+"
    r"(?P<field>[^,;|]+)"
)
#: ``… Mühendisliği`` — the field keeps the word, unlike ``… Bölümü``.
FIELD_ENGINEERING_RE = re.compile(r"(?<!\w)muhendisligi(?!\w)")
#: A trailing department/programme noun is dropped from the field name.
FIELD_DEPARTMENT_RE = re.compile(r"(?<!\w)(?:bolumu|programi|anabilim dali)(?!\w)")
#: Degree wording that may precede a field name and is stripped from it.
DEGREE_PREFIX_RE = re.compile(
    r"^(?:yuksek lisans|on lisans|lisans|doktora|bachelor(?:'s)?|master(?:'s)?|phd|ph\.d"
    r"|b\.?sc\.?|m\.?sc\.?|mba|associate(?:'s)?)(?!\w)[\s,:.\u2013\u2014-]*"
)

#: ``GPA: 3.42/4.00``, the Turkish grade-average labels, ``AGNO 85/100``.
GPA_RE = re.compile(
    r"(?<!\w)(?:genel not ortalamasi|mezuniyet ortalamasi|not ortalamasi"
    r"|grade point average|cgpa|gpa|agno|gano)\s*[:=]?\s*"
    r"(?P<value>\d{1,3}(?:[.,]\d{1,2})?)"
    r"(?:\s*/\s*(?P<scale>\d{1,3}(?:[.,]\d{1,2})?))?"
)
#: A comma separated coursework sub-line, Turkish or English.
COURSES_RE = re.compile(
    r"(?<!\w)(?:relevant coursework|relevant courses|selected courses|coursework|courses"
    r"|ilgili dersler|alinan dersler|onemli dersler|secmeli dersler|dersler)"
    r"\s*[:\-\u2013\u2014]\s*(?P<items>.+)"
)
COURSE_SPLIT_RE = re.compile(r"[,;•|]")

#: The GPA scale a 0..4 value is reported on.
GPA_TARGET_SCALE = 4.0
#: Below this many characters a course name is punctuation, not a course.
MIN_COURSE_CHARS = 3
MAX_COURSE_CHARS = 80
#: Guard against a runaway comma separated line being read as 200 courses.
MAX_COURSES = 20
#: A field of study longer than this is a sentence, not a programme name.
MAX_FIELD_CHARS = 70
#: Ongoing markers shorter than this are too generic to be trusted; the bare
#: word "date" would otherwise make every "graduation date" line look ongoing.
MIN_ONGOING_MARKER_CHARS = 5

SEGMENT_SPLIT_RE = re.compile(r"\s*\|\s*|\s+[\u2013\u2014]\s+|\s+-\s+|\s*,\s*|\s*;\s*|\s*/\s*")

#: Confidence budget, spent on the facts that could actually be read.
BASE_ENTRY_CONFIDENCE = 0.35
INSTITUTION_CONFIDENCE_BONUS = 0.2
DEGREE_CONFIDENCE_BONUS = 0.2
FIELD_CONFIDENCE_BONUS = 0.15
PERIOD_CONFIDENCE_BONUS = 0.1


def _ongoing_regex(markers: Iterable[str]) -> re.Pattern[str] | None:
    """Compile the trustworthy ongoing markers into one whole-word pattern."""
    usable = {
        folded
        for folded in (fold(marker).strip() for marker in markers)
        if len(folded) >= MIN_ONGOING_MARKER_CHARS or " " in folded
    }
    if not usable:
        return None
    ordered = sorted(usable, key=lambda item: (-len(item), item))
    alternation = "|".join(re.escape(item) for item in ordered)
    return re.compile(rf"(?<!\w)(?:{alternation})(?!\w)")


class EducationExtractor:
    """Reads degree entries out of the EDUCATION sections of a CV."""

    def __init__(self) -> None:
        vocabulary = get_heading_vocabulary()
        self._parser = DateRangeParser()
        self._degree_markers = compile_markers(vocabulary.education_markers)
        self._ongoing_re = _ongoing_regex(vocabulary.ongoing_markers)

    def extract(
        self, sections: list[CVSection], *, today: date | None = None
    ) -> list[EducationEntry]:
        """Build one entry per education block that names a school or degree."""
        reference = today or utc_today()
        entries: list[EducationEntry] = []
        for section in sections:
            if section.section_type is not CVSectionType.EDUCATION:
                continue
            for block in split_entry_blocks(section.content):
                entry = self._build_entry(block, reference)
                if entry is not None:
                    entries.append(entry)
        _LOGGER.debug(
            "education blocks parsed",
            extra={"entry_count": len(entries), "section_count": len(sections)},
        )
        return entries

    # ------------------------------------------------------------- internals
    def _build_entry(self, lines: list[str], reference: date) -> EducationEntry | None:
        block_source, block_folded = aligned_fold("\n".join(lines))

        institution, field_of_study = self._read_institution_and_field(lines)
        degree_level, degree_text = self._read_degree(
            block_source, block_folded, institution, field_of_study
        )
        if institution is None and degree_level is EducationLevel.UNKNOWN:
            return None

        period = self._best_period(lines, reference)
        gpa = self._read_gpa(block_folded)
        courses = self._read_courses(lines)
        is_ongoing = self._is_ongoing(block_folded, period, reference)

        confidence = BASE_ENTRY_CONFIDENCE
        if institution:
            confidence += INSTITUTION_CONFIDENCE_BONUS
        if degree_level is not EducationLevel.UNKNOWN:
            confidence += DEGREE_CONFIDENCE_BONUS
        if field_of_study:
            confidence += FIELD_CONFIDENCE_BONUS
        if period is not None:
            confidence += PERIOD_CONFIDENCE_BONUS

        return EducationEntry(
            institution=institution,
            field_of_study=field_of_study,
            degree_level=degree_level,
            degree_text=degree_text,
            period=_to_date_range(period),
            is_ongoing=is_ongoing,
            gpa=gpa,
            relevant_courses=courses,
            confidence=round(min(1.0, confidence), 4),
        )

    def _read_institution_and_field(self, lines: Sequence[str]) -> tuple[str | None, str | None]:
        """Find the school name and the programme name across a block."""
        institution: str | None = None
        field_of_study: str | None = None
        fallbacks: list[str] = []

        for line in lines:
            source, folded = aligned_fold(self._without_dates(line))
            for start, end in _segment_spans(source):
                segment_source = source[start:end]
                segment_folded = folded[start:end]
                institution_match = INSTITUTION_RE.search(segment_folded)
                offset = 0
                if institution_match is not None:
                    offset = institution_match.end()
                    if institution is None:
                        institution = clean_segment(segment_source[:offset])
                if field_of_study is None:
                    field_of_study = self._read_field(
                        segment_source[offset:], segment_folded[offset:]
                    )
                if institution_match is None and not self._is_degree_only(segment_folded):
                    fallbacks.append(clean_segment(segment_source))

        if field_of_study is None:
            field_of_study = next(
                (
                    candidate
                    for candidate in (self._clean_field(item) for item in fallbacks)
                    if candidate is not None
                ),
                None,
            )
        return institution or None, field_of_study

    def _read_field(self, segment_source: str, segment_folded: str) -> str | None:
        """Pull a programme name out of one header segment."""
        preposition = FIELD_PREPOSITION_RE.search(segment_folded)
        if preposition is not None:
            return self._clean_field(segment_source[preposition.start("field") :])

        engineering = FIELD_ENGINEERING_RE.search(segment_folded)
        if engineering is not None:
            return self._clean_field(segment_source[: engineering.end()])

        department = FIELD_DEPARTMENT_RE.search(segment_folded)
        if department is not None:
            return self._clean_field(segment_source[: department.start()])
        return None

    @staticmethod
    def _clean_field(value: str) -> str | None:
        """Drop degree wording and reject anything sentence shaped."""
        candidate = clean_segment(value)
        if not candidate:
            return None
        _, folded = aligned_fold(candidate)
        prefix = DEGREE_PREFIX_RE.match(folded)
        if prefix is not None:
            candidate = clean_segment(candidate[prefix.end() :])
        if not candidate or len(candidate) > MAX_FIELD_CHARS:
            return None
        if not any(char.isalpha() for char in candidate):
            return None
        return candidate

    def _is_degree_only(self, segment_folded: str) -> bool:
        """True when a segment carries a degree word and nothing else."""
        found = best_marker(self._degree_markers, segment_folded)
        if found is None:
            return False
        remainder = segment_folded[: found[1].start()] + segment_folded[found[1].end() :]
        return len(remainder.strip(" .,:;-")) <= 2

    def _read_degree(
        self,
        block_source: str,
        block_folded: str,
        institution: str | None,
        field_of_study: str | None,
    ) -> tuple[EducationLevel, str | None]:
        """Determine the degree level and the wording that announced it.

        The level is read from the longest marker that is the block's *own*
        degree wording, so ``yüksek lisans`` is never read as ``lisans``. A
        marker that is merely a fragment of the institution or of the field
        name is only a fallback: ``üniversite``, ``mühendisliği`` and
        ``fakültesi`` are all bachelor markers, and letting them win on string
        length alone would report ``"Sabancı Üniversitesi, Doktora"`` as a
        bachelor's degree. The same distinction drives ``degree_text``:
        ``"Hacettepe Üniversitesi, Bilgisayar Mühendisliği, Lisans"`` reports
        ``"Lisans"``, and a block that names no degree of its own reports
        ``None`` rather than echoing the school name.
        """
        context = f"{fold(institution or '')} {fold(field_of_study or '')}"
        own = self._own_degree_marker(block_folded, context)
        if own is not None:
            level, match = own
            return level, clean_segment(block_source[match.start() : match.end()]) or None
        found = best_marker(self._degree_markers, block_folded)
        if found is None:
            return EducationLevel.UNKNOWN, None
        return found[0], None

    def _own_degree_marker(
        self, block_folded: str, context: str
    ) -> tuple[EducationLevel, re.Match[str]] | None:
        """Longest degree marker that is not part of the school or field name."""
        for marker in self._degree_markers:
            for match in marker.pattern.finditer(block_folded):
                if match.group(0) not in context:
                    return marker.key, match
        return None

    def _best_period(self, lines: Sequence[str], reference: date) -> ParsedPeriod | None:
        best: ParsedPeriod | None = None
        for line in lines:
            found = self._parser.parse(line, today=reference)
            if found is not None and (best is None or found.confidence > best.confidence):
                best = found
        return best

    def _without_dates(self, line: str) -> str:
        """Remove date expressions so they cannot pose as a field of study."""
        cleaned = line
        for period in self._parser.find_all(line):
            if period.raw_text:
                cleaned = cleaned.replace(period.raw_text, " ", 1)
        return cleaned

    @staticmethod
    def _read_gpa(block_folded: str) -> float | None:
        """Read a grade average, normalised onto the 0..4 scale."""
        match = GPA_RE.search(block_folded)
        if match is None:
            return None
        value = float(match["value"].replace(",", "."))
        scale_text = match["scale"]
        if scale_text is not None:
            scale = float(scale_text.replace(",", "."))
            if scale <= 0:
                return None
            return round(min(value / scale, 1.0) * GPA_TARGET_SCALE, 2)
        if 0.0 <= value <= GPA_TARGET_SCALE:
            return round(value, 2)
        # An unscaled value outside 0..4 cannot be interpreted without guessing.
        return None

    @staticmethod
    def _read_courses(lines: Sequence[str]) -> list[str]:
        courses: list[str] = []
        seen: set[str] = set()
        for line in lines:
            source, folded = aligned_fold(line)
            match = COURSES_RE.search(folded)
            if match is None:
                continue
            for raw_item in COURSE_SPLIT_RE.split(source[match.start("items") :]):
                item = clean_segment(raw_item)
                key = fold(item)
                if not (MIN_COURSE_CHARS <= len(item) <= MAX_COURSE_CHARS) or key in seen:
                    continue
                seen.add(key)
                courses.append(item)
                if len(courses) >= MAX_COURSES:
                    return courses
        return courses

    def _is_ongoing(self, block_folded: str, period: ParsedPeriod | None, reference: date) -> bool:
        if period is not None and period.is_current:
            return True
        if period is not None and period.end is not None and period.end > reference:
            return True
        return self._ongoing_re is not None and self._ongoing_re.search(block_folded) is not None


def _segment_spans(line: str) -> list[tuple[int, int]]:
    """Character spans of a line's comma/pipe/dash separated segments."""
    spans: list[tuple[int, int]] = []
    cursor = 0
    for separator in SEGMENT_SPLIT_RE.finditer(line):
        if separator.start() > cursor:
            spans.append((cursor, separator.start()))
        cursor = separator.end()
    if cursor < len(line):
        spans.append((cursor, len(line)))
    return spans


def _to_date_range(period: ParsedPeriod | None) -> DateRange | None:
    if period is None:
        return None
    return DateRange(
        start=period.start,
        end=period.end,
        is_current=period.is_current,
        raw_text=period.raw_text,
        confidence=period.confidence,
    )
