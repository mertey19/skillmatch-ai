"""Date-range parsing and work-experience extraction.

CV periods are written a dozen different ways across Turkish and English
documents, so the parser is assembled from a handful of narrowly scoped
regexes that each recognise exactly one shape, plus a single range splitter
that joins two endpoints. Every figure the extractor reports — durations,
employment type, confidence — is derived from the text it was handed; nothing
is guessed from what an "average" CV looks like.

Duration convention: :func:`whole_months` uses the same whole-month arithmetic
as ``DateRange.months`` so that a one-entry summary reports exactly the same
number as that entry's own period.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Generic, Literal, TypeVar

from app.core.logging import get_logger
from app.domain.enums import CVSectionType, EmploymentType
from app.nlp.section_detector import get_heading_vocabulary
from app.nlp.text_preprocessor import fold, is_bullet_line, strip_bullet
from app.schemas.cv import CVSection, DateRange, ExperienceEntry, ExperienceSummary

_LOGGER = get_logger(__name__)

# --------------------------------------------------------------- month tables
# fmt: off
#: Turkish month names and their common three letter abbreviations, folded.
TURKISH_MONTHS: dict[str, int] = {
    "ocak": 1, "oca": 1,
    "subat": 2, "sub": 2,
    "mart": 3, "mar": 3,
    "nisan": 4, "nis": 4,
    "mayis": 5, "may": 5,
    "haziran": 6, "haz": 6,
    "temmuz": 7, "tem": 7,
    "agustos": 8, "agu": 8, "ago": 8,
    "eylul": 9, "eyl": 9,
    "ekim": 10, "eki": 10,
    "kasim": 11, "kas": 11,
    "aralik": 12, "ara": 12,
}

#: English month names and abbreviations, folded.
ENGLISH_MONTHS: dict[str, int] = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

#: Union of both tables; the two languages agree wherever they overlap.
MONTH_NUMBERS: dict[str, int] = {**TURKISH_MONTHS, **ENGLISH_MONTHS}

#: Season name -> (first month, last month). A last month lower than the first
#: one means the season wraps into the following year (winter: Dec..Feb).
SEASON_MONTHS: dict[str, tuple[int, int]] = {
    "yaz": (6, 8), "summer": (6, 8),
    "kis": (12, 2), "winter": (12, 2),
    "ilkbahar": (3, 5), "bahar": (3, 5), "spring": (3, 5),
    "sonbahar": (9, 11), "guz": (9, 11), "fall": (9, 11), "autumn": (9, 11),
}
# fmt: on

#: Folded wordings that mean "this period has not ended yet".
CURRENT_MARKERS: tuple[str, ...] = (
    "devam etmektedir",
    "devam etmekte",
    "devam ediyor",
    "halen devam",
    "currently",
    "gunumuz",
    "gunumuze",
    "present",
    "ongoing",
    "current",
    "till date",
    "to date",
    "su anda",
    "halen",
    "hala",
    "simdi",
    "su an",
    "devam",
    "now",
)


def _alternation(words: Sequence[str]) -> str:
    """Regex alternation over ``words``, longest first so greedy wins."""
    ordered = sorted(set(words), key=lambda word: (-len(word), word))
    return "|".join(re.escape(word) for word in ordered)


_YEAR = r"(?:19|20)\d{2}"
_MONTH_NAMES = _alternation(tuple(MONTH_NUMBERS))
_SEASON_NAMES = _alternation(tuple(SEASON_MONTHS))

#: ``01.06.2023`` / ``01/06/2023`` / ``01-06-2023``.
DOTTED_DATE_RE = re.compile(
    rf"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[./-](?P<month>0?[1-9]|1[0-2])"
    rf"[./-](?P<year>{_YEAR})(?!\d)"
)
#: ``Summer 2024`` / ``2024 Yaz``.
SEASON_RE = re.compile(
    rf"\b(?:(?P<lead_season>{_SEASON_NAMES})\s+(?P<trail_year>{_YEAR})"
    rf"|(?P<lead_year>{_YEAR})\s+(?P<trail_season>{_SEASON_NAMES}))\b"
)
#: ``Ocak 2023`` / ``Oca. 2023`` / ``January, 2023``.
MONTH_NAME_YEAR_RE = re.compile(
    rf"\b(?P<month>{_MONTH_NAMES})\b\.?\s*[,/-]?\s*(?P<year>{_YEAR})(?!\d)"
)
#: ``06/2023`` / ``06.2023`` / ``6-2023``.
NUMERIC_MONTH_YEAR_RE = re.compile(
    rf"(?<!\d)(?P<month>0[1-9]|1[0-2]|[1-9])[./-](?P<year>{_YEAR})(?!\d)"
)
#: ``2023/06`` and the ISO-ish ``2023-06-01`` superset.
YEAR_FIRST_DATE_RE = re.compile(
    rf"(?<!\d)(?P<year>{_YEAR})[./-](?P<month>0[1-9]|1[0-2]|[1-9])"
    rf"(?:[./-](?P<day>0?[1-9]|[12]\d|3[01]))?(?!\d)"
)
#: A four digit year on its own.
BARE_YEAR_RE = re.compile(rf"(?<!\d)(?P<year>{_YEAR})(?!\d)")
#: ``Present`` / ``Günümüz`` / ``Halen`` / ``Devam ediyor`` / ``Şu an``.
CURRENT_MARKER_RE = re.compile(rf"(?<!\w)(?:{_alternation(CURRENT_MARKERS)})(?!\w)")

#: The one and only range splitter: what may sit *between* two endpoints.
#: U+2013 / U+2014 are the en and em dash favoured by CV templates.
RANGE_SEPARATOR_RE = re.compile(
    r"\s*(?:[\u2013\u2014~]|-{1,2}|\bto\b|\buntil\b|\bthrough\b|\btill\b|\bile\b|\bkadar\b)\s*"
)

#: Cheap probe used to decide whether a line carries a date at all.
YEAR_PRESENT_RE = re.compile(rf"(?<!\d){_YEAR}(?!\d)")

_Precision = Literal["day", "month", "season", "year", "current"]

#: How much a period may be trusted, per the weakest of its two endpoints.
PRECISION_CONFIDENCE: dict[str, float] = {
    "day": 0.95,
    "month": 0.95,
    "season": 0.5,
    "year": 0.7,
}
#: An explicitly open ended range such as "2023 - Present".
CURRENT_RANGE_CONFIDENCE = 0.85
#: A lone date is a far weaker signal than a real range.
SINGLE_DATE_CONFIDENCE = 0.5
#: "2024 - 2023" is a typo, not a range; the end is dropped rather than guessed.
INVERTED_RANGE_CONFIDENCE = 0.3


@dataclass(frozen=True, slots=True)
class ParsedPeriod:
    """A date range recovered from free text, with its own certainty."""

    start: date | None
    end: date | None
    is_current: bool
    raw_text: str
    confidence: float


@dataclass(frozen=True, slots=True)
class _Endpoint:
    """One resolved side of a range, expanded to the span it covers."""

    precision: _Precision
    start: date | None
    end: date | None
    span: tuple[int, int]


@dataclass(frozen=True, slots=True)
class _Candidate:
    """A period plus the positional information used to rank candidates."""

    period: ParsedPeriod
    is_range: bool
    offset: int


def utc_today() -> date:
    """Today in UTC — the only clock this project acknowledges."""
    return datetime.now(UTC).date()


def aligned_fold(text: str) -> tuple[str, str]:
    """Return ``(source, folded)`` sharing one character offset space.

    Folding is length preserving for every realistic input, which lets a span
    located on the folded text be sliced out of the original (keeping its
    casing). On the rare Unicode expansion that breaks the assumption the
    folded text is used as the source too, trading casing for correctness.
    """
    folded = fold(text)
    return (text, folded) if len(folded) == len(text) else (folded, folded)


def last_day_of_month(year: int, month: int) -> date:
    """Last calendar day of ``month``, leap years included."""
    return date(year, month, calendar.monthrange(year, month)[1])


def whole_months(start: date, end: date) -> int:
    """Whole months between two dates, using ``DateRange.months`` arithmetic."""
    return max(0, (end.year - start.year) * 12 + (end.month - start.month))


def _month_endpoint(year: int, month: int, span: tuple[int, int]) -> _Endpoint:
    return _Endpoint("month", date(year, month, 1), last_day_of_month(year, month), span)


def _build_dotted(match: re.Match[str]) -> _Endpoint | None:
    year = int(match["year"])
    month = int(match["month"])
    day = int(match["day"])
    if day > calendar.monthrange(year, month)[1]:
        return None
    exact = date(year, month, day)
    return _Endpoint("day", exact, exact, match.span())


def _build_season(match: re.Match[str]) -> _Endpoint | None:
    name = match["lead_season"] or match["trail_season"]
    year_text = match["trail_year"] or match["lead_year"]
    first_month, last_month = SEASON_MONTHS[name]
    year = int(year_text)
    end_year = year if last_month >= first_month else year + 1
    return _Endpoint(
        "season", date(year, first_month, 1), last_day_of_month(end_year, last_month), match.span()
    )


def _build_month_name(match: re.Match[str]) -> _Endpoint | None:
    return _month_endpoint(int(match["year"]), MONTH_NUMBERS[match["month"]], match.span())


def _build_numeric_month(match: re.Match[str]) -> _Endpoint | None:
    return _month_endpoint(int(match["year"]), int(match["month"]), match.span())


def _build_year_first(match: re.Match[str]) -> _Endpoint | None:
    year = int(match["year"])
    month = int(match["month"])
    day_text = match["day"]
    if day_text is None:
        return _month_endpoint(year, month, match.span())
    day = int(day_text)
    if day > calendar.monthrange(year, month)[1]:
        return None
    exact = date(year, month, day)
    return _Endpoint("day", exact, exact, match.span())


def _build_bare_year(match: re.Match[str]) -> _Endpoint | None:
    year = int(match["year"])
    return _Endpoint("year", date(year, 1, 1), date(year, 12, 31), match.span())


def _build_current(match: re.Match[str]) -> _Endpoint | None:
    return _Endpoint("current", None, None, match.span())


#: Scanned in this order; an earlier, longer shape always wins the characters
#: it claims, which is what keeps ``06`` of ``01.06.2023`` from becoming a
#: month/year of its own.
_ENDPOINT_BUILDERS: tuple[tuple[re.Pattern[str], Callable[[re.Match[str]], _Endpoint | None]], ...]
_ENDPOINT_BUILDERS = (
    (DOTTED_DATE_RE, _build_dotted),
    (SEASON_RE, _build_season),
    (MONTH_NAME_YEAR_RE, _build_month_name),
    (NUMERIC_MONTH_YEAR_RE, _build_numeric_month),
    (YEAR_FIRST_DATE_RE, _build_year_first),
    (BARE_YEAR_RE, _build_bare_year),
    (CURRENT_MARKER_RE, _build_current),
)


def _scan_endpoints(folded: str) -> list[_Endpoint]:
    """Locate every non-overlapping date endpoint, in document order."""
    claimed: list[tuple[int, int]] = []
    endpoints: list[_Endpoint] = []
    for pattern, builder in _ENDPOINT_BUILDERS:
        for match in pattern.finditer(folded):
            start, end = match.span()
            if any(start < other_end and other_start < end for other_start, other_end in claimed):
                continue
            endpoint = builder(match)
            if endpoint is None:
                continue
            claimed.append((start, end))
            endpoints.append(endpoint)
    endpoints.sort(key=lambda item: item.span)
    return endpoints


class DateRangeParser:
    """Recovers start/end dates from the many shapes CVs use."""

    def parse(self, text: str, *, today: date | None = None) -> ParsedPeriod | None:
        """Return the most trustworthy period in ``text``, if any.

        A real range always beats a lone date, so a heading such as
        ``"ABC 2019 Teknoloji | Ocak 2023 - Haziran 2024"`` yields the range
        rather than the stray year that happens to come first.
        """
        candidates = self._candidates(text, today=today)
        if not candidates:
            return None
        best = max(
            candidates,
            key=lambda item: (
                item.is_range,
                item.period.confidence,
                len(item.period.raw_text),
                -item.offset,
            ),
        )
        return best.period

    def find_all(self, text: str, *, today: date | None = None) -> list[ParsedPeriod]:
        """Return every period in ``text``, in document order."""
        return [candidate.period for candidate in self._candidates(text, today=today)]

    # ------------------------------------------------------------- internals
    def _candidates(self, text: str, *, today: date | None) -> list[_Candidate]:
        if not text.strip():
            return []
        reference = today or utc_today()
        source, folded = aligned_fold(text)
        endpoints = _scan_endpoints(folded)

        candidates: list[_Candidate] = []
        index = 0
        while index < len(endpoints):
            left = endpoints[index]
            if left.precision == "current":
                # A bare "Present" is a marker, not a period.
                index += 1
                continue
            right = endpoints[index + 1] if index + 1 < len(endpoints) else None
            if right is not None and self._is_separator(folded, left, right):
                candidates.append(self._range_candidate(source, left, right, reference))
                index += 2
                continue
            candidates.append(self._single_candidate(source, left))
            index += 1
        return candidates

    @staticmethod
    def _is_separator(folded: str, left: _Endpoint, right: _Endpoint) -> bool:
        gap = folded[left.span[1] : right.span[0]]
        return RANGE_SEPARATOR_RE.fullmatch(gap) is not None

    @staticmethod
    def _range_candidate(
        source: str, left: _Endpoint, right: _Endpoint, reference: date
    ) -> _Candidate:
        raw_text = source[left.span[0] : right.span[1]].strip()
        offset = left.span[0]
        if right.precision == "current":
            return _Candidate(
                ParsedPeriod(
                    start=left.start,
                    end=reference,
                    is_current=True,
                    raw_text=raw_text,
                    confidence=CURRENT_RANGE_CONFIDENCE,
                ),
                is_range=True,
                offset=offset,
            )

        start, end = left.start, right.end
        if start is not None and end is not None and end < start:
            return _Candidate(
                ParsedPeriod(
                    start=start,
                    end=None,
                    is_current=False,
                    raw_text=raw_text,
                    confidence=INVERTED_RANGE_CONFIDENCE,
                ),
                is_range=True,
                offset=offset,
            )
        confidence = min(
            PRECISION_CONFIDENCE[left.precision], PRECISION_CONFIDENCE[right.precision]
        )
        return _Candidate(
            ParsedPeriod(
                start=start,
                end=end,
                is_current=False,
                raw_text=raw_text,
                confidence=confidence,
            ),
            is_range=True,
            offset=offset,
        )

    @staticmethod
    def _single_candidate(source: str, endpoint: _Endpoint) -> _Candidate:
        raw_text = source[endpoint.span[0] : endpoint.span[1]].strip()
        return _Candidate(
            ParsedPeriod(
                start=endpoint.start,
                end=endpoint.end,
                is_current=False,
                raw_text=raw_text,
                confidence=SINGLE_DATE_CONFIDENCE,
            ),
            is_range=False,
            offset=endpoint.span[0],
        )


# ------------------------------------------------------------ marker matching
_MarkerKeyT = TypeVar("_MarkerKeyT")

#: Markers at least this long tolerate a short inflectional suffix so that
#: ``Üniversitesi`` still matches ``üniversite`` and ``stajyeri`` matches
#: ``stajyer``.
SUFFIX_TOLERANT_MIN_LENGTH = 4
#: English markers that are prefixes of unrelated words; they must match whole.
EXACT_ONLY_MARKERS: frozenset[str] = frozenset({"intern"})


@dataclass(frozen=True, slots=True)
class CompiledMarker(Generic[_MarkerKeyT]):
    """A vocabulary marker compiled into a word-boundary aware pattern."""

    key: _MarkerKeyT
    text: str
    pattern: re.Pattern[str]


def marker_regex(folded_marker: str) -> re.Pattern[str]:
    """Compile a folded marker into a whole-word pattern."""
    tolerant = (
        len(folded_marker) >= SUFFIX_TOLERANT_MIN_LENGTH and folded_marker not in EXACT_ONLY_MARKERS
    )
    suffix = r"\w{0,3}" if tolerant else ""
    return re.compile(rf"(?<!\w){re.escape(folded_marker)}{suffix}(?!\w)")


def compile_markers(
    markers: Mapping[_MarkerKeyT, tuple[str, ...]],
) -> tuple[CompiledMarker[_MarkerKeyT], ...]:
    """Flatten a marker vocabulary into a longest-first list of patterns."""
    compiled: list[CompiledMarker[_MarkerKeyT]] = []
    for key, values in markers.items():
        for value in values:
            folded_value = fold(value).strip()
            if folded_value:
                compiled.append(CompiledMarker(key, folded_value, marker_regex(folded_value)))
    compiled.sort(key=lambda item: (-len(item.text), item.text))
    return tuple(compiled)


def best_marker(
    markers: Sequence[CompiledMarker[_MarkerKeyT]], folded_text: str
) -> tuple[_MarkerKeyT, re.Match[str]] | None:
    """Return the longest marker occurring in ``folded_text``.

    Longest-first ordering is what keeps ``yüksek lisans`` from being read as
    ``lisans`` and ``lisans`` from being read as ``lise``.
    """
    for marker in markers:
        match = marker.pattern.search(folded_text)
        if match is not None:
            return marker.key, match
    return None


# -------------------------------------------------------------- block parsing
#: Blocks shorter than this are punctuation noise, not entries.
MIN_BLOCK_CHARS = 4
#: How many leading lines of a block may act as its header.
MAX_HEADER_LINES = 2
#: A header line longer than this is prose and is treated as description.
MAX_HEADER_LINE_CHARS = 90

HEADER_SEPARATOR_RE = re.compile(r"\s*\|\s*|\s+[\u2013\u2014]\s+|\s+-\s+|\s*,\s*|\s+at\s+|\s+@\s+")

#: Confidence budget for an entry, spent on whatever could actually be read.
BASE_ENTRY_CONFIDENCE = 0.4
PERIOD_CONFIDENCE_BONUS = 0.25
TITLE_CONFIDENCE_BONUS = 0.2
ORGANIZATION_CONFIDENCE_BONUS = 0.15


def _looks_like_entry_start(line: str) -> bool:
    """True when a non-bullet line reads like the head of a new entry."""
    return len(line) <= MAX_HEADER_LINE_CHARS and (line[0].isupper() or line[0].isdigit())


def split_entry_blocks(content: str) -> list[list[str]]:
    """Split a section body into per-entry line groups.

    A blank line always ends a block. Inside a run of lines a new block starts
    when a non-bullet line carries a date and the current block already had
    one, or when a non-bullet, title-shaped line follows a bullet list.
    """
    blocks: list[list[str]] = []
    current: list[str] = []
    current_has_date = False
    previous_was_bullet = False

    for raw_line in content.split("\n"):
        line = raw_line.strip()
        if not line:
            if current:
                blocks.append(current)
            current = []
            current_has_date = False
            previous_was_bullet = False
            continue

        bullet = is_bullet_line(line)
        has_date = YEAR_PRESENT_RE.search(line) is not None
        breaks_block = (
            current
            and not bullet
            and (
                (has_date and current_has_date)
                or (previous_was_bullet and _looks_like_entry_start(line))
            )
        )
        if breaks_block:
            blocks.append(current)
            current = []
            current_has_date = False

        current.append(line)
        current_has_date = current_has_date or has_date
        previous_was_bullet = bullet

    if current:
        blocks.append(current)
    return blocks


def clean_segment(value: str) -> str:
    """Trim separator punctuation left over after splitting a header line."""
    return value.strip().strip(" \t,;:|\u2013\u2014-•").strip()


def split_header_segments(header: str) -> list[str]:
    """Split a header line into ``title | organization | location`` parts."""
    parts = [clean_segment(str(part)) for part in HEADER_SEPARATOR_RE.split(header)]
    return [part for part in parts if part and any(char.isalnum() for char in part)]


class ExperienceExtractor:
    """Turns EXPERIENCE and INTERNSHIP sections into structured entries."""

    #: Only sections that were actually classified as work history are read;
    #: guessing experience out of unlabelled text produces phantom durations.
    SECTION_TYPES: tuple[CVSectionType, ...] = (
        CVSectionType.EXPERIENCE,
        CVSectionType.INTERNSHIP,
    )

    def __init__(self) -> None:
        self._parser = DateRangeParser()
        self._employment_markers = compile_markers(get_heading_vocabulary().employment_markers)

    def extract(
        self, sections: list[CVSection], *, today: date | None = None
    ) -> list[ExperienceEntry]:
        """Read every experience block out of the classified sections."""
        reference = today or utc_today()
        entries: list[ExperienceEntry] = []
        for section in sections:
            if section.section_type not in self.SECTION_TYPES:
                continue
            for block in split_entry_blocks(section.content):
                entry = self._build_entry(block, section.section_type, reference)
                if entry is not None:
                    entries.append(entry)
        _LOGGER.debug(
            "experience blocks parsed",
            extra={"entry_count": len(entries), "section_count": len(sections)},
        )
        return entries

    def summarize(self, entries: list[ExperienceEntry]) -> ExperienceSummary:
        """Aggregate entry durations with overlapping periods counted once.

        Summing entry durations would double count the months of two jobs held
        at the same time, so professional and internship periods are merged as
        intervals first. Internship months stay out of ``professional_months``
        and are folded into ``total_months`` by merging both buckets together.
        """
        professional: list[tuple[date, date]] = []
        internships: list[tuple[date, date]] = []
        confidences: list[float] = []

        for entry in entries:
            period = entry.period
            interval = _usable_interval(period)
            if period is None or interval is None:
                continue
            confidences.append(period.confidence)
            if entry.is_internship:
                internships.append(interval)
            else:
                professional.append(interval)

        with_dates = len(confidences)
        without_dates = len(entries) - with_dates
        if with_dates == 0:
            return ExperienceSummary(
                total_months=None,
                professional_months=None,
                internship_months=None,
                entries_with_dates=0,
                entries_without_dates=without_dates,
                confidence=0.0,
                is_determinable=False,
            )

        share = with_dates / len(entries) if entries else 0.0
        confidence = round((sum(confidences) / with_dates) * share, 4)
        return ExperienceSummary(
            total_months=merged_months([*professional, *internships]),
            professional_months=merged_months(professional),
            internship_months=merged_months(internships),
            entries_with_dates=with_dates,
            entries_without_dates=without_dates,
            confidence=min(1.0, max(0.0, confidence)),
            is_determinable=True,
        )

    # ------------------------------------------------------------- internals
    def _build_entry(
        self, lines: list[str], section_type: CVSectionType, reference: date
    ) -> ExperienceEntry | None:
        if len("\n".join(lines).strip()) < MIN_BLOCK_CHARS:
            return None

        header_lines, body_lines = self._split_header(lines)
        period = self._best_period(header_lines, reference)
        header_text = " | ".join(self._strip_period(line, period) for line in header_lines)
        segments = [
            segment
            for segment in split_header_segments(header_text)
            if not self._is_employment_marker_only(segment)
        ]

        title = segments[0] if segments else None
        organization = segments[1] if len(segments) > 1 else None
        location = segments[2] if len(segments) > 2 else None
        if title is not None and len(title) > MAX_HEADER_LINE_CHARS:
            # A full sentence is a description, not a job title.
            body_lines = [title, *body_lines]
            title, organization, location = None, None, None

        description = "\n".join(strip_bullet(line) for line in body_lines).strip()
        if title is None and organization is None and not description:
            return None

        confidence = BASE_ENTRY_CONFIDENCE
        if period is not None:
            confidence += PERIOD_CONFIDENCE_BONUS
        if title:
            confidence += TITLE_CONFIDENCE_BONUS
        if organization:
            confidence += ORGANIZATION_CONFIDENCE_BONUS

        return ExperienceEntry(
            title=title,
            organization=organization,
            location=location,
            employment_type=self._employment_type(header_text, section_type),
            period=_to_date_range(period),
            description=description,
            technologies=[],
            confidence=round(min(1.0, confidence), 4),
        )

    @staticmethod
    def _split_header(lines: list[str]) -> tuple[list[str], list[str]]:
        """Leading non-bullet, title-shaped lines form the header."""
        header: list[str] = []
        for line in lines[:MAX_HEADER_LINES]:
            if is_bullet_line(line) or len(line) > MAX_HEADER_LINE_CHARS:
                break
            if header and line.endswith("."):
                break
            header.append(line)
        if not header:
            header = lines[:1]
        return header, lines[len(header) :]

    def _is_employment_marker_only(self, segment: str) -> bool:
        """True for a header segment that is just ``Tam Zamanlı`` or similar.

        Such a segment states the employment type, which is read separately;
        letting it through would make it look like a job title or a city.
        """
        folded_segment = fold(segment)
        found = best_marker(self._employment_markers, folded_segment)
        if found is None:
            return False
        match = found[1]
        remainder = folded_segment[: match.start()] + folded_segment[match.end() :]
        return len(remainder.strip(" .,:;-")) <= 2

    def _best_period(self, header_lines: Sequence[str], reference: date) -> ParsedPeriod | None:
        best: ParsedPeriod | None = None
        for line in header_lines:
            found = self._parser.parse(line, today=reference)
            if found is not None and (best is None or found.confidence > best.confidence):
                best = found
        return best

    @staticmethod
    def _strip_period(line: str, period: ParsedPeriod | None) -> str:
        if period is None or not period.raw_text:
            return line
        return line.replace(period.raw_text, " ", 1)

    def _employment_type(self, header_text: str, section_type: CVSectionType) -> EmploymentType:
        """Employment type from the header only.

        Bullets routinely mention interns or contractors the candidate worked
        *with*, so only the entry's own header may set the type.
        """
        if section_type is CVSectionType.INTERNSHIP:
            return EmploymentType.INTERNSHIP
        found = best_marker(self._employment_markers, fold(header_text))
        return found[0] if found is not None else EmploymentType.UNKNOWN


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


def _usable_interval(period: DateRange | None) -> tuple[date, date] | None:
    """A period contributes to the summary only when it is a closed interval."""
    if period is None or period.start is None or period.end is None:
        return None
    if period.end < period.start:
        return None
    return period.start, period.end


def merge_intervals(intervals: Sequence[tuple[date, date]]) -> list[tuple[date, date]]:
    """Sort by start and fuse every overlapping or touching interval."""
    if not intervals:
        return []
    merged: list[tuple[date, date]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            last_start, last_end = merged[-1]
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))
    return merged


def merged_months(intervals: Sequence[tuple[date, date]]) -> int:
    """Total whole months covered by ``intervals``, overlaps counted once."""
    return sum(whole_months(start, end) for start, end in merge_intervals(intervals))
