"""Assembly of a ParsedCV: sections, extractors, warnings and privacy."""

from __future__ import annotations

import re
from datetime import date

import pytest

from app.core.exceptions import EmptyCvError
from app.domain.enums import CVSectionType, Language, LanguagePreference
from app.parsers.cv_parser import (
    NO_EDUCATION_WARNING,
    NO_EXPERIENCE_SECTION_WARNING,
    NO_PROJECTS_WARNING,
    NO_SECTION_WARNING,
    NO_SKILLS_WARNING,
    PLACEHOLDER_TOKENS,
    SHORT_CV_WARNING,
    UNDETERMINED_EXPERIENCE_WARNING,
    CVParser,
)
from app.parsers.text_extractor import ExtractedText
from app.schemas.cv import ParsedCV

TODAY = date(2025, 6, 15)
#: Any surviving e-mail address is a privacy failure, whatever its spelling.
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

FULL_CV = """Aday A
E-posta: aday.a@example.com | Telefon: +90 555 123 45 67

Hakkımda
Beş yıllık deneyime sahip bir backend geliştiricisiyim. Ölçeklenebilir servisler
tasarlamaktan ve ekip içinde bilgi paylaşmaktan keyif alıyorum.

Yetkinlikler
Python, Django, FastAPI, PostgreSQL, Redis, Docker, Kubernetes, Git, REST API

İş Deneyimi
Kıdemli Backend Geliştirici | ABC Teknoloji | Ocak 2021 - Halen
- Mikroservis mimarisine geçişi yönettim ve gecikmeyi azalttım.
- FastAPI ile on iki servis geliştirdim.

Yazılım Geliştirici | XYZ Yazılım | Haziran 2019 - Aralık 2020
- Django tabanlı e-ticaret platformunu geliştirdim.

Staj
Stajyer Yazılım Geliştirici | DEF Bilişim | Haziran 2018 - Ağustos 2018
- Python ile veri toplama araçları yazdım.

Eğitim
Hacettepe Üniversitesi, Bilgisayar Mühendisliği, Lisans
2014 - 2018
Genel Not Ortalaması: 3.42/4.00

Projeler
Log Analiz Aracı — Python ile günde 2 milyon kayıt işleyen bir araç geliştirdim.

Rapor Üretici — FastAPI tabanlı bir raporlama servisi geliştirdim ve yayına aldım.

Sertifikalar
AWS Certified Developer, 2022

Diller
Türkçe (Ana dil), İngilizce (C1), Python
"""

HEADINGLESS_CV = (
    "Beş yıllık deneyime sahip bir yazılım geliştiriciyim ve Python ile çalışıyorum. "
    "Django ve FastAPI kullanarak servisler geliştirdim, PostgreSQL veritabanı tasarladım. "
    "Docker ve Kubernetes ile dağıtım süreçlerini otomatikleştirdim, Git ile sürüm "
    "kontrolü yaptım. Ekip içinde kod incelemesi yaparak kaliteyi artırmaya çalıştım."
)


@pytest.fixture
def cv_parser() -> CVParser:
    return CVParser()


def extracted(
    text: str, *, page_count: int | None = 1, warnings: tuple[str, ...] = ()
) -> ExtractedText:
    return ExtractedText(
        text=text,
        page_count=page_count,
        character_count=len(text),
        extractor="plain-text",
        is_probably_scanned=False,
        warnings=warnings,
    )


def parse(
    cv_parser: CVParser,
    text: str,
    preference: LanguagePreference = LanguagePreference.AUTO,
) -> ParsedCV:
    return cv_parser.parse(text, extracted=extracted(text), preference=preference, today=TODAY)


# --------------------------------------------------------------- empty input
def test_a_document_below_the_minimum_length_is_rejected(cv_parser: CVParser) -> None:
    with pytest.raises(EmptyCvError) as error:
        parse(cv_parser, "Çok kısa bir CV metni.")
    assert error.value.code == "EMPTY_CV"
    assert error.value.status_code == 400


def test_a_document_that_is_only_personal_data_is_rejected(cv_parser: CVParser) -> None:
    """Everything survives redaction as a placeholder, so nothing is analysable."""
    contact_only = (
        "aday.a@example.com aday.b@example.com aday.c@example.com aday.d@example.com "
        "+90 555 123 45 67 +90 555 123 45 68 +90 555 123 45 69 +90 555 123 45 70 "
        "https://example.com/a https://example.com/b https://example.com/c"
    )
    assert len(contact_only) > 120
    with pytest.raises(EmptyCvError):
        parse(cv_parser, contact_only)


# ----------------------------------------------------------------- full parse
def test_a_structured_cv_is_split_into_its_sections(cv_parser: CVParser) -> None:
    parsed = parse(cv_parser, FULL_CV)
    detected = {section.section_type for section in parsed.sections}
    assert {
        CVSectionType.CONTACT,
        CVSectionType.SUMMARY,
        CVSectionType.SKILLS,
        CVSectionType.EXPERIENCE,
        CVSectionType.INTERNSHIP,
        CVSectionType.EDUCATION,
        CVSectionType.PROJECTS,
        CVSectionType.CERTIFICATIONS,
        CVSectionType.LANGUAGES,
    } <= detected
    assert parsed.language is Language.TR
    assert parsed.language_confidence > 0.5


def test_skills_carry_the_section_they_were_found_in(cv_parser: CVParser) -> None:
    parsed = parse(cv_parser, FULL_CV)
    by_name = {skill.canonical_name: skill for skill in parsed.skills}
    assert {"Python", "Django", "FastAPI", "PostgreSQL", "Docker", "Kubernetes", "Git"} <= set(
        by_name
    )
    assert by_name["Python"].confidence >= 0.95
    assert parsed.skill_count == len(parsed.skills)


def test_experience_entries_are_enriched_with_their_technologies(
    cv_parser: CVParser,
) -> None:
    parsed = parse(cv_parser, FULL_CV)
    titles = [entry.title for entry in parsed.experiences]
    assert titles == [
        "Kıdemli Backend Geliştirici",
        "Yazılım Geliştirici",
        "Stajyer Yazılım Geliştirici",
    ]
    assert "FastAPI" in parsed.experiences[0].technologies
    assert "Django" in parsed.experiences[1].technologies
    assert parsed.experiences[2].is_internship is True


def test_the_experience_summary_separates_internship_months(cv_parser: CVParser) -> None:
    parsed = parse(cv_parser, FULL_CV)
    summary = parsed.experience_summary
    assert summary.is_determinable is True
    assert summary.internship_months == 2
    assert summary.professional_months == 71
    assert summary.total_months == 73
    assert summary.entries_with_dates == 3


def test_education_projects_and_certifications_are_read(cv_parser: CVParser) -> None:
    parsed = parse(cv_parser, FULL_CV)
    assert [entry.institution for entry in parsed.education] == ["Hacettepe Üniversitesi"]
    assert parsed.education[0].gpa == pytest.approx(3.42)

    projects = {project.name: project for project in parsed.projects}
    assert set(projects) == {"Log Analiz Aracı", "Rapor Üretici"}
    assert "Python" in projects["Log Analiz Aracı"].technologies
    assert projects["Log Analiz Aracı"].has_quantified_outcome is True
    assert projects["Rapor Üretici"].has_quantified_outcome is False

    assert [(item.name, item.year) for item in parsed.certifications] == [
        ("AWS Certified Developer", 2022)
    ]


def test_programming_languages_are_not_reported_as_spoken_languages(
    cv_parser: CVParser,
) -> None:
    parsed = parse(cv_parser, FULL_CV)
    assert parsed.spoken_languages == ["Türkçe (Ana dil)", "İngilizce (C1)"]
    assert "Python" not in parsed.spoken_languages


def test_page_count_and_word_count_are_reported(cv_parser: CVParser) -> None:
    parsed = cv_parser.parse(FULL_CV, extracted=extracted(FULL_CV, page_count=3), today=TODAY)
    assert parsed.page_count == 3
    assert parsed.word_count > 100


def test_the_language_preference_overrides_detection(cv_parser: CVParser) -> None:
    parsed = parse(cv_parser, FULL_CV, preference=LanguagePreference.EN)
    assert parsed.language is Language.EN


# --------------------------------------------------------------------- privacy
def test_personal_data_is_counted_and_never_reaches_the_output(
    cv_parser: CVParser,
) -> None:
    parsed = parse(cv_parser, FULL_CV)
    assert parsed.pii_redactions.emails == 1
    assert parsed.pii_redactions.phones == 1
    assert parsed.pii_redactions.total == 2

    payload = parsed.model_dump_json()
    assert "aday.a@example.com" not in payload
    assert "555 123 45 67" not in payload
    assert EMAIL_RE.search(payload) is None


def test_keywords_exclude_the_contact_block_and_redaction_placeholders(
    cv_parser: CVParser,
) -> None:
    parsed = parse(cv_parser, FULL_CV)
    assert parsed.keywords
    for term in parsed.keywords:
        assert "@" not in term
        assert not any(word in PLACEHOLDER_TOKENS for word in term.split(" "))
    assert not any("aday" in term for term in parsed.keywords)


# -------------------------------------------------------------------- warnings
def test_a_layout_broken_cv_still_parses_and_explains_itself(
    cv_parser: CVParser,
) -> None:
    parsed = cv_parser.parse(
        HEADINGLESS_CV,
        extracted=extracted(HEADINGLESS_CV, warnings=("Metin katmanı zayıf.",)),
        today=TODAY,
    )
    assert len(parsed.sections) == 1
    assert parsed.sections[0].section_type is CVSectionType.UNKNOWN
    assert parsed.sections[0].heading is None
    assert parsed.sections[0].confidence == pytest.approx(0.25)
    assert parsed.skills, "a heading-less CV must still yield skills"

    warnings = parsed.parse_warnings
    assert warnings[0] == "Metin katmanı zayıf."
    assert NO_SECTION_WARNING in warnings
    assert NO_EXPERIENCE_SECTION_WARNING in warnings
    assert NO_EDUCATION_WARNING in warnings
    assert NO_PROJECTS_WARNING in warnings
    assert SHORT_CV_WARNING in warnings
    assert len(warnings) == len(set(warnings))


def test_a_complete_cv_produces_no_warnings(cv_parser: CVParser) -> None:
    assert parse(cv_parser, FULL_CV).parse_warnings == []


def test_undated_experience_is_reported_as_undeterminable(cv_parser: CVParser) -> None:
    text = (
        FULL_CV.replace("Ocak 2021 - Halen", "")
        .replace("Haziran 2019 - Aralık 2020", "")
        .replace("Haziran 2018 - Ağustos 2018", "")
    )
    parsed = parse(cv_parser, text)
    assert parsed.experiences
    assert parsed.experience_summary.is_determinable is False
    assert parsed.experience_summary.total_months is None
    assert UNDETERMINED_EXPERIENCE_WARNING in parsed.parse_warnings


def test_a_cv_without_taxonomy_skills_is_flagged(cv_parser: CVParser) -> None:
    text = (
        "Restoran Müdürü olarak kırk kişilik salon ve mutfak ekibini yönettim.\n"
        "Menü planlaması, maliyet kontrolü ve stok takibi süreçlerini yürüttüm.\n"
        "Tedarikçi sözleşmelerini müzakere ettim ve haftalık ciro raporları hazırladım.\n"
        "Müşteri memnuniyeti anketlerini değerlendirip servis akışını yeniden kurguladım."
    )
    parsed = parse(cv_parser, text)
    assert parsed.skills == []
    assert NO_SKILLS_WARNING in parsed.parse_warnings


# ------------------------------------------------------------ shared fixtures
def test_the_shared_turkish_cv_fixture_parses(cv_parser: CVParser, turkish_cv_text: str) -> None:
    parsed = cv_parser.parse(
        turkish_cv_text, extracted=extracted(turkish_cv_text, page_count=2), today=TODAY
    )
    assert parsed.language is Language.TR
    assert parsed.word_count >= 200
    assert parsed.skills
    assert parsed.pii_redactions.total >= 1
    assert EMAIL_RE.search(parsed.model_dump_json()) is None


def test_the_shared_english_cv_fixture_parses(cv_parser: CVParser, english_cv_text: str) -> None:
    parsed = cv_parser.parse(
        english_cv_text, extracted=extracted(english_cv_text, page_count=2), today=TODAY
    )
    assert parsed.language is Language.EN
    assert parsed.word_count >= 200
    assert parsed.skills
