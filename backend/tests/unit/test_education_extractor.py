"""Education parsing: degree level, field of study, GPA and ongoing detection."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain.enums import CVSectionType, EducationLevel
from app.nlp.education_extractor import EducationExtractor
from app.schemas.cv import CVSection, EducationEntry

TODAY = date(2025, 6, 15)


@pytest.fixture
def extractor() -> EducationExtractor:
    return EducationExtractor()


def section(
    content: str,
    section_type: CVSectionType = CVSectionType.EDUCATION,
    heading: str = "Eğitim",
) -> CVSection:
    return CVSection(
        section_type=section_type,
        heading=heading,
        content=content,
        start_line=0,
        end_line=content.count("\n"),
        confidence=0.9,
    )


def one(extractor: EducationExtractor, content: str) -> EducationEntry:
    entries = extractor.extract([section(content)], today=TODAY)
    assert len(entries) == 1, f"expected exactly one entry, got {len(entries)}"
    return entries[0]


# ------------------------------------------------------------- full entries
def test_a_turkish_degree_block_is_read_completely(extractor: EducationExtractor) -> None:
    entry = one(
        extractor,
        "Hacettepe Üniversitesi, Bilgisayar Mühendisliği, Lisans\n"
        "2018 - 2022\n"
        "Genel Not Ortalaması: 3.42/4.00\n"
        "Dersler: Veri Yapıları, Algoritmalar, İşletim Sistemleri",
    )
    assert entry.institution == "Hacettepe Üniversitesi"
    assert entry.field_of_study == "Bilgisayar Mühendisliği"
    assert entry.degree_level is EducationLevel.BACHELOR
    assert entry.degree_text == "Lisans"
    assert entry.gpa == pytest.approx(3.42)
    assert entry.relevant_courses == ["Veri Yapıları", "Algoritmalar", "İşletim Sistemleri"]
    assert entry.is_ongoing is False
    assert entry.period is not None
    assert (entry.period.start, entry.period.end) == (date(2018, 1, 1), date(2022, 12, 31))
    assert entry.confidence == pytest.approx(1.0)


def test_an_english_degree_block_is_read_completely(extractor: EducationExtractor) -> None:
    entry = one(
        extractor,
        "Bogazici University - B.Sc. in Computer Science\n"
        "September 2017 - June 2021\n"
        "GPA: 3.68/4.00\n"
        "Relevant Coursework: Data Structures, Operating Systems, Databases",
    )
    assert entry.institution == "Bogazici University"
    assert entry.field_of_study == "Computer Science"
    assert entry.degree_level is EducationLevel.BACHELOR
    assert entry.gpa == pytest.approx(3.68)
    assert entry.relevant_courses == ["Data Structures", "Operating Systems", "Databases"]
    assert entry.period is not None
    assert entry.period.start == date(2017, 9, 1)


# ------------------------------------------------------------- degree level
@pytest.mark.parametrize(
    ("content", "level", "degree_text"),
    [
        ("Ankara Fen Lisesi\n2010 - 2014", EducationLevel.HIGH_SCHOOL, None),
        (
            "Kocaeli Meslek Yüksekokulu, Ön Lisans, Bilgisayar Programcılığı\n2016 - 2018",
            EducationLevel.ASSOCIATE,
            "Ön Lisans",
        ),
        (
            "Hacettepe Üniversitesi, Bilgisayar Mühendisliği, Lisans\n2018 - 2022",
            EducationLevel.BACHELOR,
            "Lisans",
        ),
        (
            "Boğaziçi Üniversitesi, Yüksek Lisans, Veri Bilimi\n2022 - 2024",
            EducationLevel.MASTER,
            "Yüksek Lisans",
        ),
        (
            "Sabancı Üniversitesi, Doktora, Bilgisayar Bilimleri\n2019 - 2024",
            EducationLevel.PHD,
            "Doktora",
        ),
        (
            "Middle East Technical University\nPhD in Computer Science, 2019 - 2024",
            EducationLevel.PHD,
            "PhD",
        ),
        (
            "Bogazici University\nM.Sc. in Data Science, 2020 - 2022",
            EducationLevel.MASTER,
            "M.Sc",
        ),
    ],
)
def test_degree_levels_across_both_languages(
    extractor: EducationExtractor,
    content: str,
    level: EducationLevel,
    degree_text: str | None,
) -> None:
    entry = one(extractor, content)
    assert entry.degree_level is level
    assert entry.degree_text == degree_text


def test_a_doctorate_at_a_university_is_not_downgraded_to_a_bachelor(
    extractor: EducationExtractor,
) -> None:
    """``Üniversite`` is itself a bachelor marker; the block's own degree wins."""
    entry = one(extractor, "İstanbul Teknik Üniversitesi, Doktora\n2019 - 2024")
    assert entry.degree_level is EducationLevel.PHD
    assert entry.degree_text == "Doktora"


def test_yuksek_lisans_is_never_read_as_lisans(extractor: EducationExtractor) -> None:
    entry = one(extractor, "Orta Doğu Teknik Üniversitesi, Yüksek Lisans\n2022 - 2024")
    assert entry.degree_level is EducationLevel.MASTER


def test_a_university_without_a_stated_degree_falls_back_to_bachelor(
    extractor: EducationExtractor,
) -> None:
    entry = one(extractor, "Hacettepe Üniversitesi, Bilgisayar Mühendisliği\n2018 - 2022")
    assert entry.degree_level is EducationLevel.BACHELOR
    assert entry.degree_text is None


# --------------------------------------------------------------------- GPA
@pytest.mark.parametrize(
    ("line", "gpa"),
    [
        ("Genel Not Ortalaması: 3.42/4.00", 3.42),
        ("Not Ortalaması: 3,42", 3.42),
        ("GPA: 3.10/4.00", 3.10),
        ("CGPA 3.9", 3.9),
        ("AGNO: 85/100", 3.4),
        ("Mezuniyet Ortalaması: 2,75", 2.75),
        ("GPA: 4.9", None),
        ("Bölüm birincisi olarak mezun oldum", None),
    ],
)
def test_gpa_is_normalised_onto_the_four_point_scale(
    extractor: EducationExtractor, line: str, gpa: float | None
) -> None:
    entry = one(extractor, f"Ankara Üniversitesi, Lisans\n2018 - 2022\n{line}")
    if gpa is None:
        assert entry.gpa is None
    else:
        assert entry.gpa == pytest.approx(gpa)


# ----------------------------------------------------------------- ongoing
@pytest.mark.parametrize("marker", ["Devam ediyor", "Halen", "Günümüz", "Present"])
def test_ongoing_is_detected_from_the_period(extractor: EducationExtractor, marker: str) -> None:
    entry = one(extractor, f"İstanbul Üniversitesi, Yüksek Lisans, 2023 - {marker}")
    assert entry.is_ongoing is True
    assert entry.period is not None
    assert entry.period.is_current is True
    assert entry.period.end == TODAY


def test_a_future_graduation_date_counts_as_ongoing(extractor: EducationExtractor) -> None:
    entry = one(extractor, "İstanbul Üniversitesi, Lisans\n2022 - 2027")
    assert entry.is_ongoing is True


def test_a_finished_degree_is_not_ongoing(extractor: EducationExtractor) -> None:
    entry = one(extractor, "İstanbul Üniversitesi, Lisans\n2018 - 2022")
    assert entry.is_ongoing is False


# ------------------------------------------------------------ field of study
@pytest.mark.parametrize(
    ("content", "field_of_study"),
    [
        ("Ege Üniversitesi, Bilgisayar Mühendisliği, Lisans", "Bilgisayar Mühendisliği"),
        ("Ege Üniversitesi, İstatistik Bölümü, Lisans", "İstatistik"),
        ("Some University, Department of Physics", "Physics"),
        ("Some University, B.Sc. in Electrical Engineering", "Electrical Engineering"),
    ],
)
def test_field_of_study_is_read_from_both_wordings(
    extractor: EducationExtractor, content: str, field_of_study: str
) -> None:
    assert one(extractor, content).field_of_study == field_of_study


# ------------------------------------------------------------ institutions
def test_the_institution_never_influences_the_result(extractor: EducationExtractor) -> None:
    """Institution names are recorded, never ranked — see docs/privacy.md."""
    template = "{name}, Bilgisayar Mühendisliği, Lisans\n2018 - 2022\nGPA: 3.20/4.00"
    prestigious = one(extractor, template.format(name="Boğaziçi Üniversitesi"))
    obscure = one(extractor, template.format(name="Falanca Filanca Üniversitesi"))

    assert prestigious.institution == "Boğaziçi Üniversitesi"
    assert obscure.institution == "Falanca Filanca Üniversitesi"
    assert prestigious.institution != obscure.institution
    assert prestigious.model_dump(exclude={"institution"}) == obscure.model_dump(
        exclude={"institution"}
    )


# ------------------------------------------------------------------- misc
def test_only_education_sections_are_read(extractor: EducationExtractor) -> None:
    ignored = section(
        "Hacettepe Üniversitesi, Lisans, 2018 - 2022",
        section_type=CVSectionType.EXPERIENCE,
        heading="Deneyim",
    )
    assert extractor.extract([ignored], today=TODAY) == []
    assert extractor.extract([], today=TODAY) == []


def test_a_block_with_neither_school_nor_degree_is_skipped(
    extractor: EducationExtractor,
) -> None:
    assert extractor.extract([section("Bir şeyler yaptım, 2019")], today=TODAY) == []


def test_two_blocks_produce_two_entries(extractor: EducationExtractor) -> None:
    entries = extractor.extract(
        [
            section(
                "Hacettepe Üniversitesi, Bilgisayar Mühendisliği, Lisans\n"
                "2014 - 2018\n"
                "\n"
                "Orta Doğu Teknik Üniversitesi, Yüksek Lisans\n"
                "2018 - 2020\n"
            )
        ],
        today=TODAY,
    )
    assert [entry.degree_level for entry in entries] == [
        EducationLevel.BACHELOR,
        EducationLevel.MASTER,
    ]


def test_courses_are_deduplicated_and_bounded(extractor: EducationExtractor) -> None:
    entry = one(
        extractor,
        "Ege Üniversitesi, Bilgisayar Mühendisliği, Lisans\n"
        "2018 - 2022\n"
        "Dersler: Algoritmalar, algoritmalar, AI, Veri Yapıları",
    )
    # "AI" is shorter than the minimum course length and the repeat folds away.
    assert entry.relevant_courses == ["Algoritmalar", "Veri Yapıları"]


def test_confidence_reflects_how_much_could_be_read(extractor: EducationExtractor) -> None:
    rich = one(
        extractor,
        "Ege Üniversitesi, Bilgisayar Mühendisliği, Lisans\n2018 - 2022",
    )
    sparse = one(extractor, "Ege Üniversitesi")
    assert rich.confidence == pytest.approx(1.0)
    assert sparse.confidence == pytest.approx(0.75)
    assert sparse.field_of_study is None
    assert sparse.degree_level is EducationLevel.BACHELOR
    assert sparse.period is None
