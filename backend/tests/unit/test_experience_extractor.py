"""Date-range parsing and work-experience aggregation."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain.enums import CVSectionType, EmploymentType
from app.nlp.experience_extractor import (
    CURRENT_RANGE_CONFIDENCE,
    INVERTED_RANGE_CONFIDENCE,
    SINGLE_DATE_CONFIDENCE,
    DateRangeParser,
    ExperienceExtractor,
    merge_intervals,
    merged_months,
    split_entry_blocks,
    split_header_segments,
    whole_months,
)
from app.schemas.cv import CVSection, DateRange, ExperienceEntry

TODAY = date(2025, 6, 15)


@pytest.fixture
def parser() -> DateRangeParser:
    return DateRangeParser()


@pytest.fixture
def extractor() -> ExperienceExtractor:
    return ExperienceExtractor()


def section(
    content: str,
    section_type: CVSectionType = CVSectionType.EXPERIENCE,
    heading: str = "İş Deneyimi",
) -> CVSection:
    return CVSection(
        section_type=section_type,
        heading=heading,
        content=content,
        start_line=0,
        end_line=content.count("\n"),
        confidence=0.9,
    )


# ------------------------------------------------------------- date formats
@pytest.mark.parametrize(
    ("text", "start", "end", "confidence"),
    [
        ("Ocak 2023 – Haziran 2024", date(2023, 1, 1), date(2024, 6, 30), 0.95),
        ("Oca 2023 - Haz 2024", date(2023, 1, 1), date(2024, 6, 30), 0.95),
        ("Jan 2023 – Jun 2024", date(2023, 1, 1), date(2024, 6, 30), 0.95),
        ("January 2023 to June 2024", date(2023, 1, 1), date(2024, 6, 30), 0.95),
        ("Mart 2022 ile Nisan 2023", date(2022, 3, 1), date(2023, 4, 30), 0.95),
        ("Eylül 2019 — Aralık 2021", date(2019, 9, 1), date(2021, 12, 31), 0.95),
        ("06/2023 – 08/2024", date(2023, 6, 1), date(2024, 8, 31), 0.95),
        ("2023/06 – 2024/08", date(2023, 6, 1), date(2024, 8, 31), 0.95),
        ("06.2023 - 08.2024", date(2023, 6, 1), date(2024, 8, 31), 0.95),
        ("01.06.2023 – 31.08.2024", date(2023, 6, 1), date(2024, 8, 31), 0.95),
        ("2023 – 2024", date(2023, 1, 1), date(2024, 12, 31), 0.70),
        ("Summer 2024", date(2024, 6, 1), date(2024, 8, 31), 0.50),
        ("2024 Yaz", date(2024, 6, 1), date(2024, 8, 31), 0.50),
    ],
)
def test_supported_date_ranges(
    parser: DateRangeParser, text: str, start: date, end: date, confidence: float
) -> None:
    period = parser.parse(text, today=TODAY)
    assert period is not None
    assert (period.start, period.end) == (start, end)
    assert period.confidence == pytest.approx(confidence)
    assert period.is_current is False
    assert period.raw_text == text


@pytest.mark.parametrize(
    "marker",
    ["Present", "present", "Günümüz", "Halen", "Devam ediyor", "Şu an", "Ongoing", "Currently"],
)
def test_open_ended_ranges_end_at_the_reference_date(parser: DateRangeParser, marker: str) -> None:
    period = parser.parse(f"Mart 2022 - {marker}", today=TODAY)
    assert period is not None
    assert period.start == date(2022, 3, 1)
    assert period.end == TODAY
    assert period.is_current is True
    assert period.confidence == pytest.approx(CURRENT_RANGE_CONFIDENCE)


def test_a_bare_current_marker_is_not_a_period(parser: DateRangeParser) -> None:
    assert parser.parse("Halen çalışmaktayım.", today=TODAY) is None


def test_a_lone_date_is_weaker_than_a_range(parser: DateRangeParser) -> None:
    single = parser.parse("Ocak 2023", today=TODAY)
    assert single is not None
    assert single.confidence == pytest.approx(SINGLE_DATE_CONFIDENCE)
    assert (single.start, single.end) == (date(2023, 1, 1), date(2023, 1, 31))


def test_a_range_beats_a_stray_year_that_comes_first(parser: DateRangeParser) -> None:
    period = parser.parse("ABC 2019 Teknoloji | Ocak 2023 - Haziran 2024", today=TODAY)
    assert period is not None
    assert period.raw_text == "Ocak 2023 - Haziran 2024"
    assert (period.start, period.end) == (date(2023, 1, 1), date(2024, 6, 30))


def test_an_inverted_range_drops_its_end_instead_of_guessing(parser: DateRangeParser) -> None:
    period = parser.parse("2024 - 2023", today=TODAY)
    assert period is not None
    assert period.start == date(2024, 1, 1)
    assert period.end is None
    assert period.confidence == pytest.approx(INVERTED_RANGE_CONFIDENCE)


def test_an_impossible_day_degrades_to_month_precision(parser: DateRangeParser) -> None:
    period = parser.parse("31.02.2023", today=TODAY)
    assert period is not None
    assert (period.start, period.end) == (date(2023, 2, 1), date(2023, 2, 28))


def test_a_leap_day_is_accepted(parser: DateRangeParser) -> None:
    period = parser.parse("29.02.2024 - 01.03.2024", today=TODAY)
    assert period is not None
    assert (period.start, period.end) == (date(2024, 2, 29), date(2024, 3, 1))


def test_find_all_returns_every_period_in_document_order(parser: DateRangeParser) -> None:
    periods = parser.find_all("Ocak 2020 - Mart 2021 ve Nisan 2022 - Mayıs 2023", today=TODAY)
    assert [period.raw_text for period in periods] == [
        "Ocak 2020 - Mart 2021",
        "Nisan 2022 - Mayıs 2023",
    ]
    assert [period.start for period in periods] == [date(2020, 1, 1), date(2022, 4, 1)]


@pytest.mark.parametrize("text", ["", "   ", "hiçbir tarih yok"])
def test_text_without_a_date_yields_nothing(parser: DateRangeParser, text: str) -> None:
    assert parser.parse(text, today=TODAY) is None
    assert parser.find_all(text, today=TODAY) == []


# ------------------------------------------------------------ interval maths
def test_whole_months_matches_the_date_range_convention() -> None:
    assert whole_months(date(2020, 1, 1), date(2020, 12, 31)) == 11
    assert whole_months(date(2020, 1, 1), date(2021, 1, 1)) == 12
    assert whole_months(date(2021, 1, 1), date(2020, 1, 1)) == 0


def test_merge_intervals_fuses_overlapping_and_touching_periods() -> None:
    merged = merge_intervals(
        [
            (date(2020, 6, 1), date(2022, 1, 1)),
            (date(2020, 1, 1), date(2021, 1, 1)),
            (date(2023, 1, 1), date(2023, 6, 1)),
        ]
    )
    assert merged == [
        (date(2020, 1, 1), date(2022, 1, 1)),
        (date(2023, 1, 1), date(2023, 6, 1)),
    ]
    assert merge_intervals([]) == []
    assert merged_months([]) == 0


# ------------------------------------------------------------------- entries
def test_header_is_split_into_title_organization_and_location(
    extractor: ExperienceExtractor,
) -> None:
    entries = extractor.extract(
        [
            section(
                "Backend Geliştirici | ABC Teknoloji | İstanbul | Ocak 2020 - Ocak 2022\n"
                "- Ödeme servislerini geliştirdim."
            )
        ],
        today=TODAY,
    )
    assert len(entries) == 1
    entry = entries[0]
    assert entry.title == "Backend Geliştirici"
    assert entry.organization == "ABC Teknoloji"
    assert entry.location == "İstanbul"
    assert entry.description == "Ödeme servislerini geliştirdim."
    assert entry.period is not None
    assert entry.period.months == 24


def test_an_english_header_uses_the_at_separator(extractor: ExperienceExtractor) -> None:
    entries = extractor.extract(
        [
            section(
                "Backend Developer at ABC Technology, Istanbul\n"
                "January 2020 - January 2022\n"
                "- Built payment services.",
                heading="Experience",
            )
        ],
        today=TODAY,
    )
    assert entries[0].title == "Backend Developer"
    assert entries[0].organization == "ABC Technology"
    assert entries[0].location == "Istanbul"


def test_split_entry_blocks_starts_a_new_block_on_a_second_dated_line() -> None:
    blocks = split_entry_blocks(
        "Yazılım Geliştirici | ABC | Ocak 2020 - Ocak 2021\n"
        "- Bir şey yaptım.\n"
        "Kıdemli Geliştirici | XYZ | Şubat 2021 - Mart 2023\n"
        "- Başka bir şey yaptım.\n"
    )
    assert len(blocks) == 2
    assert blocks[0][0].startswith("Yazılım Geliştirici")
    assert blocks[1][0].startswith("Kıdemli Geliştirici")


def test_split_header_segments_drops_empty_and_punctuation_parts() -> None:
    assert split_header_segments("Backend Geliştirici | ABC Teknoloji | İstanbul") == [
        "Backend Geliştirici",
        "ABC Teknoloji",
        "İstanbul",
    ]
    assert split_header_segments("  |  ,  | - ") == []


@pytest.mark.parametrize(
    ("header", "employment_type"),
    [
        ("Yazılım Geliştirici | ABC | Tam Zamanlı | Ocak 2020 - Ocak 2021", "full_time"),
        ("Yazılım Geliştirici | ABC | Yarı Zamanlı | Ocak 2020 - Ocak 2021", "part_time"),
        ("Freelance Geliştirici | ABC | Ocak 2020 - Ocak 2021", "freelance"),
        ("Yazılım Geliştirici | ABC | Sözleşmeli | Ocak 2020 - Ocak 2021", "contract"),
        ("Yazılım Geliştirici | ABC | Ocak 2020 - Ocak 2021", "unknown"),
    ],
)
def test_employment_type_is_read_from_the_header(
    extractor: ExperienceExtractor, header: str, employment_type: str
) -> None:
    entries = extractor.extract([section(f"{header}\n- Servisleri geliştirdim.")], today=TODAY)
    assert entries[0].employment_type is EmploymentType(employment_type)
    assert entries[0].organization == "ABC"
    assert entries[0].location is None


def test_a_bullet_mentioning_interns_does_not_make_the_job_an_internship(
    extractor: ExperienceExtractor,
) -> None:
    entries = extractor.extract(
        [
            section(
                "Yazılım Geliştirici | ABC | Ocak 2020 - Ocak 2022\n- Stajyerlere mentorluk yaptım."
            )
        ],
        today=TODAY,
    )
    assert entries[0].employment_type is EmploymentType.UNKNOWN
    assert entries[0].is_internship is False


def test_an_internship_section_always_produces_internship_entries(
    extractor: ExperienceExtractor,
) -> None:
    entries = extractor.extract(
        [
            section(
                "Yazılım Geliştirici | DEF Bilişim | Haziran 2021 - Ağustos 2021\n"
                "- Veri toplama aracı yazdım.",
                section_type=CVSectionType.INTERNSHIP,
                heading="Staj",
            )
        ],
        today=TODAY,
    )
    assert entries[0].employment_type is EmploymentType.INTERNSHIP
    assert entries[0].is_internship is True


def test_only_experience_sections_are_read(extractor: ExperienceExtractor) -> None:
    ignored = section(
        "Python 2020 - 2021", section_type=CVSectionType.SKILLS, heading="Yetkinlikler"
    )
    assert extractor.extract([ignored], today=TODAY) == []


def test_entry_confidence_grows_with_what_could_be_read(
    extractor: ExperienceExtractor,
) -> None:
    complete = extractor.extract(
        [section("Yazılım Geliştirici | ABC | Ocak 2020 - Ocak 2021\n- Bir şey yaptım.")],
        today=TODAY,
    )[0]
    without_dates = extractor.extract(
        [section("Yazılım Geliştirici | ABC\n- Bir şey yaptım.")], today=TODAY
    )[0]
    assert complete.confidence == pytest.approx(1.0)
    assert without_dates.confidence == pytest.approx(0.75)
    assert without_dates.period is None


# --------------------------------------------------------------- aggregation
def test_overlapping_experience_ranges_are_counted_once(
    extractor: ExperienceExtractor,
) -> None:
    """Two jobs held at the same time must not double count their shared months."""
    entries = extractor.extract(
        [
            section(
                "Kıdemli Yazılım Geliştirici | ABC Teknoloji | Ocak 2020 - Aralık 2022\n"
                "- Backend servisleri geliştirdim.\n"
                "\n"
                "Yazılım Geliştirici | XYZ Yazılım | Ocak 2022 - Aralık 2023\n"
                "- Mikroservis mimarisi tasarladım.\n"
            )
        ],
        today=TODAY,
    )
    assert len(entries) == 2
    first, second = entries
    assert first.period is not None
    assert second.period is not None
    # Jan 2020..Dec 2022 and Jan 2022..Dec 2023 share the whole of 2022.
    assert first.period.months == 35
    assert second.period.months == 23
    naive_sum = first.period.months + second.period.months
    assert naive_sum == 58

    summary = extractor.summarize(entries)
    # Merged span is Jan 2020..Dec 2023 = 47 whole months.
    assert summary.total_months == 47
    assert summary.professional_months == 47
    assert summary.internship_months == 0
    assert summary.total_months < naive_sum
    assert summary.is_determinable is True
    assert summary.entries_with_dates == 2
    assert summary.total_years == pytest.approx(3.92)


def test_a_period_fully_contained_in_another_adds_nothing(
    extractor: ExperienceExtractor,
) -> None:
    entries = [
        _entry(date(2020, 1, 1), date(2023, 12, 31)),
        _entry(date(2021, 1, 1), date(2021, 12, 31)),
    ]
    summary = extractor.summarize(entries)
    assert summary.total_months == 47
    assert summary.professional_months == 47


def test_internship_months_are_reported_apart_from_professional_ones(
    extractor: ExperienceExtractor,
) -> None:
    entries = extractor.extract(
        [
            section("Yazılım Geliştirici | ABC | Ocak 2022 - Aralık 2023\n- Backend geliştirdim."),
            section(
                "Stajyer | DEF | Haziran 2021 - Ağustos 2021\n- Yaz stajı.",
                section_type=CVSectionType.INTERNSHIP,
                heading="Staj",
            ),
        ],
        today=TODAY,
    )
    summary = extractor.summarize(entries)
    assert summary.professional_months == 23
    assert summary.internship_months == 2
    assert summary.total_months == 25
    assert summary.total_months == summary.professional_months + summary.internship_months


def test_an_internship_overlapping_a_job_is_merged_into_the_total(
    extractor: ExperienceExtractor,
) -> None:
    entries = [
        _entry(date(2021, 1, 1), date(2021, 12, 31)),
        _entry(date(2021, 6, 1), date(2021, 8, 31), internship=True),
    ]
    summary = extractor.summarize(entries)
    assert summary.professional_months == 11
    assert summary.internship_months == 2
    assert summary.total_months == 11


def test_experience_is_undeterminable_without_a_single_parsable_date(
    extractor: ExperienceExtractor,
) -> None:
    entries = extractor.extract(
        [
            section(
                "Yazılım Geliştirici | ABC Teknoloji\n"
                "- Backend servisleri geliştirdim.\n"
                "\n"
                "Stajyer | XYZ\n"
                "- Test yazdım.\n"
            )
        ],
        today=TODAY,
    )
    assert len(entries) == 2
    assert all(entry.period is None for entry in entries)

    summary = extractor.summarize(entries)
    assert summary.is_determinable is False
    assert summary.total_months is None
    assert summary.professional_months is None
    assert summary.internship_months is None
    assert summary.total_years is None
    assert summary.entries_with_dates == 0
    assert summary.entries_without_dates == 2
    assert summary.confidence == pytest.approx(0.0)


def test_confidence_is_scaled_by_the_share_of_dated_entries(
    extractor: ExperienceExtractor,
) -> None:
    entries = [
        _entry(date(2020, 1, 1), date(2021, 1, 1)),
        ExperienceEntry(title="Danışman", organization="XYZ", confidence=0.6),
    ]
    summary = extractor.summarize(entries)
    assert summary.entries_with_dates == 1
    assert summary.entries_without_dates == 1
    assert summary.confidence == pytest.approx(0.95 * 0.5)
    assert summary.total_months == 12


def test_summarizing_nothing_is_undeterminable(extractor: ExperienceExtractor) -> None:
    summary = extractor.summarize([])
    assert summary.is_determinable is False
    assert summary.total_months is None
    assert summary.entries_with_dates == 0
    assert summary.entries_without_dates == 0


def test_an_open_period_never_contributes_months(extractor: ExperienceExtractor) -> None:
    entries = [_entry(date(2020, 1, 1), None), _entry(date(2021, 1, 1), date(2021, 7, 1))]
    summary = extractor.summarize(entries)
    assert summary.entries_with_dates == 1
    assert summary.total_months == 6


def _entry(
    start: date, end: date | None, *, internship: bool = False, confidence: float = 0.95
) -> ExperienceEntry:
    """Build an entry directly so aggregation can be tested in isolation."""
    return ExperienceEntry(
        title="Geliştirici",
        organization="ABC",
        employment_type=EmploymentType.INTERNSHIP if internship else EmploymentType.FULL_TIME,
        period=DateRange(
            start=start,
            end=end,
            is_current=False,
            raw_text="test",
            confidence=confidence,
        ),
        confidence=0.9,
    )
