"""Unit tests for :mod:`app.nlp.section_detector`.

Real CVs shout their headings, decorate them with dashes, glue them to the
first content line, or omit them entirely. Each of those shapes is exercised
here, together with the promise the detector makes to the rest of the
pipeline: it always returns at least one usable section for a non-empty
document.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import pytest

from app.domain.enums import CVSectionType
from app.nlp.section_detector import (
    ALL_CAPS_HEADING_CONFIDENCE,
    EXACT_HEADING_CONFIDENCE,
    FUZZY_HEADING_CONFIDENCE,
    JOB_SECTION_KEYS,
    NO_HEADING_CONFIDENCE,
    PREAMBLE_CONFIDENCE,
    HeadingVocabulary,
    SectionDetector,
    get_heading_vocabulary,
    load_heading_vocabulary,
    normalize_heading,
)
from app.nlp.text_preprocessor import clean_text
from app.schemas.cv import CVSection
from tests.fixtures.texts import NO_HEADING_CV_TEXT


@pytest.fixture
def detector() -> SectionDetector:
    return SectionDetector()


@pytest.fixture
def vocabulary() -> HeadingVocabulary:
    return get_heading_vocabulary()


def _by_type(sections: list[CVSection], section_type: CVSectionType) -> CVSection:
    matches = [section for section in sections if section.section_type is section_type]
    assert len(matches) == 1, f"expected exactly one {section_type} section, got {len(matches)}"
    return matches[0]


def _types(sections: list[CVSection]) -> list[CVSectionType]:
    return [section.section_type for section in sections]


class TestNormalizeHeading:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("EĞİTİM", "egitim"),
            ("  — EĞİTİM :  ", "egitim"),
            ("İş   Deneyimi", "is deneyimi"),
            ("**PROJELER**", "projeler"),
            ("», Beceriler «", "beceriler"),
            ("***", ""),
            ("", ""),
        ],
    )
    def test_decoration_and_case_collapse_onto_one_key(self, raw: str, expected: str) -> None:
        assert normalize_heading(raw) == expected


class TestTurkishHeadings:
    def test_a_turkish_cv_is_split_into_its_real_sections(
        self, detector: SectionDetector, turkish_cv_text: str
    ) -> None:
        sections = detector.detect(clean_text(turkish_cv_text))
        assert _types(sections) == [
            CVSectionType.CONTACT,
            CVSectionType.SUMMARY,
            CVSectionType.EXPERIENCE,
            CVSectionType.EDUCATION,
            CVSectionType.SKILLS,
            CVSectionType.PROJECTS,
            CVSectionType.CERTIFICATIONS,
        ]

    def test_the_content_of_a_turkish_section_stops_at_the_next_heading(
        self, detector: SectionDetector, turkish_cv_text: str
    ) -> None:
        sections = detector.detect(clean_text(turkish_cv_text))
        education = _by_type(sections, CVSectionType.EDUCATION)
        assert "Hacettepe Üniversitesi" in education.content
        assert "BECERİLER" not in education.content
        assert "Python, FastAPI" not in education.content

    def test_an_exact_heading_carries_the_exact_confidence(
        self, detector: SectionDetector, turkish_cv_text: str
    ) -> None:
        skills = _by_type(detector.detect(clean_text(turkish_cv_text)), CVSectionType.SKILLS)
        assert skills.heading == "BECERİLER"
        assert skills.confidence == EXACT_HEADING_CONFIDENCE

    def test_a_decorated_heading_is_still_recognised(self, detector: SectionDetector) -> None:
        sections = detector.detect("— EĞİTİM —\nHacettepe Üniversitesi, 2013-2017")
        education = _by_type(sections, CVSectionType.EDUCATION)
        assert education.heading == "— EĞİTİM —"
        assert education.content == "Hacettepe Üniversitesi, 2013-2017"

    @pytest.mark.parametrize(
        ("heading", "expected"),
        [
            ("Teknik Beceriler ve Araçlar", CVSectionType.SKILLS),
            ("Profesyonel İş Deneyimi", CVSectionType.EXPERIENCE),
            ("Eğitim Durumu", CVSectionType.EDUCATION),
        ],
    )
    def test_a_near_miss_heading_is_matched_approximately(
        self, vocabulary: HeadingVocabulary, heading: str, expected: CVSectionType
    ) -> None:
        match = vocabulary.match_cv_heading(heading)
        assert match == (expected, FUZZY_HEADING_CONFIDENCE)


class TestEnglishHeadings:
    def test_an_english_cv_is_split_into_its_real_sections(
        self, detector: SectionDetector, english_cv_text: str
    ) -> None:
        sections = detector.detect(clean_text(english_cv_text))
        assert _types(sections) == [
            CVSectionType.CONTACT,
            CVSectionType.SUMMARY,
            CVSectionType.EXPERIENCE,
            CVSectionType.EDUCATION,
            CVSectionType.SKILLS,
            CVSectionType.PROJECTS,
            CVSectionType.CERTIFICATIONS,
        ]

    def test_english_section_content_is_addressed_correctly(
        self, detector: SectionDetector, english_cv_text: str
    ) -> None:
        sections = detector.detect(clean_text(english_cv_text))
        skills = _by_type(sections, CVSectionType.SKILLS)
        assert "scikit-learn" in skills.content
        assert "PROJECTS" not in skills.content

    @pytest.mark.parametrize(
        ("heading", "expected"),
        [
            ("Work Experience", CVSectionType.EXPERIENCE),
            ("Technical Skills", CVSectionType.SKILLS),
            ("Academic Background", CVSectionType.EDUCATION),
            ("Certifications", CVSectionType.CERTIFICATIONS),
            ("Volunteering", CVSectionType.VOLUNTEERING),
        ],
    )
    def test_the_english_vocabulary_covers_the_usual_labels(
        self, vocabulary: HeadingVocabulary, heading: str, expected: CVSectionType
    ) -> None:
        assert vocabulary.match_cv_heading(heading) == (expected, EXACT_HEADING_CONFIDENCE)


class TestInlineHeadings:
    def test_an_inline_heading_keeps_its_content_in_the_section(
        self, detector: SectionDetector
    ) -> None:
        text = "EĞİTİM: Hacettepe Üniversitesi\nBilgisayar Mühendisliği 2013-2017"
        education = _by_type(detector.detect(text), CVSectionType.EDUCATION)
        assert education.heading == "EĞİTİM"
        assert education.content.splitlines() == [
            "Hacettepe Üniversitesi",
            "Bilgisayar Mühendisliği 2013-2017",
        ]

    def test_the_inline_content_is_reported_by_the_vocabulary(
        self, vocabulary: HeadingVocabulary
    ) -> None:
        match = vocabulary.match_cv_heading_line("EĞİTİM: Hacettepe Üniversitesi")
        assert match is not None
        assert match.section_type is CVSectionType.EDUCATION
        assert match.inline_content == "Hacettepe Üniversitesi"

    def test_two_inline_headings_in_a_row_both_open_a_section(
        self, detector: SectionDetector
    ) -> None:
        text = "EĞİTİM: Hacettepe Üniversitesi\nBECERİLER: Python, SQL"
        sections = detector.detect(text)
        assert _types(sections) == [CVSectionType.EDUCATION, CVSectionType.SKILLS]
        assert _by_type(sections, CVSectionType.SKILLS).content == "Python, SQL"

    def test_a_colon_line_that_is_not_a_heading_is_ordinary_content(
        self, detector: SectionDetector
    ) -> None:
        text = "DENEYİM\nGörev: Sipariş servisini yeniden yazmak"
        experience = _by_type(detector.detect(text), CVSectionType.EXPERIENCE)
        assert "Görev: Sipariş servisini yeniden yazmak" in experience.content


class TestAllCapsHeadings:
    def test_an_unknown_all_caps_line_opens_a_low_confidence_section(
        self, detector: SectionDetector
    ) -> None:
        text = (
            "ÖZET\nKısa bir tanıtım\n\nKİŞİSEL İLGİ ALANLARI\nSatranç ve koşu\n\n"
            "DENEYİM\nÖrnek A.Ş."
        )
        sections = detector.detect(text)
        unknown = _by_type(sections, CVSectionType.UNKNOWN)
        assert unknown.heading == "KİŞİSEL İLGİ ALANLARI"
        assert unknown.confidence == ALL_CAPS_HEADING_CONFIDENCE
        assert unknown.content == "Satranç ve koşu"

    def test_an_all_caps_enumeration_is_content_not_a_heading(
        self, detector: SectionDetector
    ) -> None:
        text = "BECERİLER\nPYTHON, JAVA, SQL\nDOCKER"
        sections = detector.detect(text)
        assert _types(sections) == [CVSectionType.SKILLS, CVSectionType.UNKNOWN]
        assert "PYTHON, JAVA, SQL" in _by_type(sections, CVSectionType.SKILLS).content

    def test_a_document_typeset_entirely_in_capitals_is_not_shredded(
        self, detector: SectionDetector
    ) -> None:
        text = "ADAY A\nKIDEMLI GELISTIRICI\nORNEK A.S.\nHACETTEPE UNIVERSITESI"
        sections = detector.detect(text)
        assert _types(sections) == [CVSectionType.UNKNOWN]
        assert sections[0].confidence == NO_HEADING_CONFIDENCE

    def test_a_known_heading_still_wins_over_the_all_caps_rule(
        self, detector: SectionDetector
    ) -> None:
        sections = detector.detect("DENEYİM\nÖrnek A.Ş. 2020-2023")
        assert sections[0].section_type is CVSectionType.EXPERIENCE
        assert sections[0].confidence == EXACT_HEADING_CONFIDENCE


class TestNoHeadings:
    def test_a_heading_less_cv_becomes_one_unknown_section(self, detector: SectionDetector) -> None:
        sections = detector.detect(clean_text(NO_HEADING_CV_TEXT))
        assert len(sections) == 1
        section = sections[0]
        assert section.section_type is CVSectionType.UNKNOWN
        assert section.heading is None
        assert section.confidence == NO_HEADING_CONFIDENCE

    def test_the_single_section_still_carries_the_whole_document(
        self, detector: SectionDetector
    ) -> None:
        cleaned = clean_text(NO_HEADING_CV_TEXT)
        section = detector.detect(cleaned)[0]
        assert "Kotlin" in section.content
        assert "Boğaziçi Üniversitesi" in section.content
        assert section.start_line == 0
        assert section.end_line == len(cleaned.splitlines()) - 1

    @pytest.mark.parametrize("text", ["", "   ", "\n\n  \n"])
    def test_a_blank_document_produces_no_sections(
        self, detector: SectionDetector, text: str
    ) -> None:
        assert detector.detect(text) == []


class TestPreamble:
    def test_a_contact_block_before_the_first_heading_is_classified_as_contact(
        self, detector: SectionDetector, turkish_cv_text: str
    ) -> None:
        contact = detector.detect(clean_text(turkish_cv_text))[0]
        assert contact.section_type is CVSectionType.CONTACT
        assert contact.heading is None
        assert contact.confidence == PREAMBLE_CONFIDENCE
        assert contact.start_line == 0

    def test_a_prose_opening_is_classified_as_a_summary(self, detector: SectionDetector) -> None:
        text = (
            "Yedi yıldır ölçeklenebilir backend servisleri geliştiren bir yazılım "
            "mühendisiyim ve ekiplerde teknik liderlik yapmayı seviyorum.\n"
            "DENEYİM\nÖrnek A.Ş. 2020-2023"
        )
        sections = detector.detect(text)
        assert sections[0].section_type is CVSectionType.SUMMARY

    def test_a_redacted_contact_block_is_still_recognised_as_contact(
        self, detector: SectionDetector
    ) -> None:
        text = (
            "Aday A\nKıdemli Backend Yazılım Mühendisi\nE-posta: [e-posta]\n"
            "Telefon: [telefon]\nDENEYİM\nÖrnek A.Ş. 2020-2023"
        )
        assert detector.detect(text)[0].section_type is CVSectionType.CONTACT

    def test_a_document_starting_with_a_heading_has_no_preamble(
        self, detector: SectionDetector
    ) -> None:
        sections = detector.detect("DENEYİM\nÖrnek A.Ş. 2020-2023")
        assert len(sections) == 1
        assert sections[0].section_type is CVSectionType.EXPERIENCE


class TestLineAddressing:
    def test_sections_cover_the_document_without_overlapping(
        self, detector: SectionDetector, turkish_cv_text: str
    ) -> None:
        sections = detector.detect(clean_text(turkish_cv_text))
        for previous, current in itertools.pairwise(sections):
            assert previous.end_line < current.start_line

    def test_start_and_end_lines_address_the_real_text(
        self, detector: SectionDetector, turkish_cv_text: str
    ) -> None:
        cleaned = clean_text(turkish_cv_text)
        lines = cleaned.splitlines()
        experience = _by_type(detector.detect(cleaned), CVSectionType.EXPERIENCE)
        assert lines[experience.start_line].strip() == "DENEYİM"
        assert lines[experience.end_line].strip() != ""

    def test_the_trailing_blank_line_is_not_part_of_a_section(
        self, detector: SectionDetector
    ) -> None:
        text = "DENEYİM\nÖrnek A.Ş.\n\n\nEĞİTİM\nHacettepe"
        experience = _by_type(detector.detect(text), CVSectionType.EXPERIENCE)
        assert experience.end_line == 1
        assert experience.content == "Örnek A.Ş."


class TestBulletsAndSentences:
    def test_a_bullet_that_mentions_a_section_word_is_not_a_heading(
        self, detector: SectionDetector
    ) -> None:
        text = "DENEYİM\n- Yeni projeler geliştirdim\n- Mevcut projeler devralındı"
        sections = detector.detect(text)
        assert _types(sections) == [CVSectionType.EXPERIENCE]
        assert "Yeni projeler geliştirdim" in sections[0].content

    def test_a_sentence_ending_line_is_not_fuzzy_matched(
        self, vocabulary: HeadingVocabulary
    ) -> None:
        assert vocabulary.match_cv_heading("Yeni projeler geliştirdim.") is None

    def test_a_long_line_is_never_a_heading(self, vocabulary: HeadingVocabulary) -> None:
        long_line = "Deneyim " * 12
        assert vocabulary.match_cv_heading(long_line) is None


class TestJobHeadings:
    @pytest.mark.parametrize(
        ("heading", "expected_key"),
        [
            ("SORUMLULUKLAR", "responsibilities"),
            ("ARANAN NİTELİKLER", "required"),
            ("TERCİH SEBEBİ", "preferred"),
            ("YAN HAKLAR", "benefits"),
            ("ŞİRKET HAKKINDA", "company"),
            ("Responsibilities", "responsibilities"),
            ("Requirements", "required"),
            ("Nice to have", "preferred"),
        ],
    )
    def test_job_block_headings_resolve_to_their_key(
        self, vocabulary: HeadingVocabulary, heading: str, expected_key: str
    ) -> None:
        match = vocabulary.match_job_heading(heading)
        assert match is not None
        assert match[0] == expected_key
        assert expected_key in JOB_SECTION_KEYS

    def test_an_inline_job_heading_reports_its_content(self, vocabulary: HeadingVocabulary) -> None:
        match = vocabulary.match_job_heading_line("Aranan Nitelikler: Python, Docker")
        assert match is not None
        assert match.section_key == "required"
        assert match.inline_content == "Python, Docker"

    def test_an_unrelated_line_matches_no_job_block(self, vocabulary: HeadingVocabulary) -> None:
        assert vocabulary.match_job_heading("Bu ilan 30 gün geçerlidir") is None


class TestVocabularyLoading:
    def test_the_shipped_file_defines_every_job_block(self, vocabulary: HeadingVocabulary) -> None:
        assert set(vocabulary.job_sections) == set(JOB_SECTION_KEYS)

    def test_the_shipped_file_defines_the_main_cv_sections(
        self, vocabulary: HeadingVocabulary
    ) -> None:
        for section_type in (
            CVSectionType.SUMMARY,
            CVSectionType.SKILLS,
            CVSectionType.EXPERIENCE,
            CVSectionType.EDUCATION,
            CVSectionType.PROJECTS,
        ):
            assert vocabulary.cv_sections[section_type]

    def test_the_singleton_is_cached(self) -> None:
        assert get_heading_vocabulary() is get_heading_vocabulary()

    def test_markers_are_folded_but_keep_their_separators(
        self, vocabulary: HeadingVocabulary
    ) -> None:
        markers = vocabulary.ongoing_markers
        assert "halen" in markers
        assert all(marker == marker.lower() for marker in markers)

    def _write(self, tmp_path: Path, payload: Any) -> Path:
        path = tmp_path / "section_headings.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def _minimal(self) -> dict[str, Any]:
        return {
            "version": "test",
            "cv_sections": {"education": ["Eğitim"]},
            "job_sections": {"required": ["Aranan Nitelikler"]},
            "requirement_markers": {},
            "seniority_markers": {},
            "education_markers": {},
            "employment_markers": {},
            "ongoing_markers": ["halen"],
        }

    def test_a_minimal_valid_file_loads(self, tmp_path: Path) -> None:
        loaded = load_heading_vocabulary(self._write(tmp_path, self._minimal()))
        assert loaded.match_cv_heading("EĞİTİM") == (
            CVSectionType.EDUCATION,
            EXACT_HEADING_CONFIDENCE,
        )
        assert loaded.ongoing_markers == ("halen",)

    def test_a_heading_claimed_by_two_sections_fails_loudly(self, tmp_path: Path) -> None:
        payload = self._minimal()
        payload["cv_sections"] = {"education": ["Eğitim"], "skills": ["Eğitim"]}
        with pytest.raises(ValueError, match="claimed by"):
            load_heading_vocabulary(self._write(tmp_path, payload))

    def test_an_unknown_job_block_key_fails_loudly(self, tmp_path: Path) -> None:
        payload = self._minimal()
        payload["job_sections"] = {"salary": ["Maaş"]}
        with pytest.raises(ValueError, match="unknown job_sections key"):
            load_heading_vocabulary(self._write(tmp_path, payload))

    def test_an_unknown_cv_section_key_fails_loudly(self, tmp_path: Path) -> None:
        payload = self._minimal()
        payload["cv_sections"] = {"hobbies": ["Hobiler"]}
        with pytest.raises(ValueError, match="unknown cv_sections key"):
            load_heading_vocabulary(self._write(tmp_path, payload))

    def test_a_non_object_top_level_fails_loudly(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="top level value must be an object"):
            load_heading_vocabulary(self._write(tmp_path, ["not", "an", "object"]))

    def test_a_non_string_heading_fails_loudly(self, tmp_path: Path) -> None:
        payload = self._minimal()
        payload["cv_sections"] = {"education": ["Eğitim", 42]}
        with pytest.raises(ValueError, match="must contain only strings"):
            load_heading_vocabulary(self._write(tmp_path, payload))
