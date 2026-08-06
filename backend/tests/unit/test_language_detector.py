"""Unit tests for :mod:`app.nlp.language_detector`.

The detector decides which vocabulary every downstream extractor uses, so the
two things that must hold are: a realistic document is classified correctly with
a confidence that reflects the margin, and a document that carries no evidence
says ``UNKNOWN`` instead of guessing.
"""

from __future__ import annotations

import pytest

from app.domain.enums import Language, LanguagePreference
from app.nlp.language_detector import (
    LanguageDetection,
    LanguageDetector,
    default_language_detector,
)


@pytest.fixture
def detector() -> LanguageDetector:
    return LanguageDetector()


class TestRealisticDocuments:
    def test_turkish_cv_is_detected_as_turkish(
        self, detector: LanguageDetector, turkish_cv_text: str
    ) -> None:
        result = detector.detect(turkish_cv_text)
        assert result.language is Language.TR
        assert result.turkish_score > result.english_score
        assert result.confidence >= 0.8

    def test_english_cv_is_detected_as_english(
        self, detector: LanguageDetector, english_cv_text: str
    ) -> None:
        result = detector.detect(english_cv_text)
        assert result.language is Language.EN
        assert result.english_score > result.turkish_score
        assert result.confidence >= 0.5

    def test_turkish_job_posting_is_detected_as_turkish(
        self, detector: LanguageDetector, turkish_job_text: str
    ) -> None:
        assert detector.detect(turkish_job_text).language is Language.TR

    def test_english_job_posting_is_detected_as_english(
        self, detector: LanguageDetector, english_job_text: str
    ) -> None:
        assert detector.detect(english_job_text).language is Language.EN

    def test_token_count_reports_the_real_document_size(
        self, detector: LanguageDetector, english_job_text: str
    ) -> None:
        result = detector.detect(english_job_text)
        assert result.token_count > LanguageDetector.MIN_TOKENS


class TestEvidence:
    def test_turkish_orthography_alone_decides_a_diacritic_heavy_text(
        self, detector: LanguageDetector
    ) -> None:
        text = "Öğrenci işleri müdürlüğünde çalıştım; şirket içi eğitimler düzenledim."
        result = detector.detect(text)
        assert result.language is Language.TR
        assert result.turkish_score > 0.0

    def test_english_stop_words_drive_an_ascii_only_text(self, detector: LanguageDetector) -> None:
        text = (
            "The team that owns this service has been using the same pipeline for years "
            "and they would rather improve it than replace it with something new."
        )
        result = detector.detect(text)
        assert result.language is Language.EN
        assert result.english_score > result.turkish_score

    def test_confidence_grows_with_the_margin(self, detector: LanguageDetector) -> None:
        pure_turkish = (
            "Bu proje için hazırlanan tüm raporlar ekip tarafından tek tek incelendi ve "
            "her bir madde ayrı ayrı değerlendirildi, sonra kapatıldı. Süreç boyunca "
            "yapılan çalışmalar haftalık olarak paylaşıldı ve alınan kararlar kayıt "
            "altına alındı, böylece bütün ekip aynı bilgiye sahip oldu."
        )
        mixed = pure_turkish + (
            " The team that owns this service would rather improve it than replace "
            "it, and they have been using the same tools for years, which is why "
            "they are so comfortable with the way that these things work."
        )
        # Both samples clear MIN_TOKENS, so the margin — not the length cut-off —
        # is what separates the two confidences.
        assert detector.detect(pure_turkish).token_count > LanguageDetector.MIN_TOKENS
        assert detector.detect(mixed).token_count > LanguageDetector.MIN_TOKENS
        assert detector.detect(pure_turkish).confidence > detector.detect(mixed).confidence


class TestNoEvidence:
    def test_empty_text_is_unknown_with_zero_confidence(self, detector: LanguageDetector) -> None:
        result = detector.detect("")
        assert result == LanguageDetection(Language.UNKNOWN, 0.0, 0.0, 0.0, 0)

    def test_a_bare_skill_list_carries_no_language_signal(self, detector: LanguageDetector) -> None:
        result = detector.detect("Python Java SQL Docker Kubernetes")
        assert result.language is Language.UNKNOWN
        assert result.confidence == 0.0

    def test_digits_only_is_unknown(self, detector: LanguageDetector) -> None:
        assert detector.detect("2019 2020 2021 4096").language is Language.UNKNOWN

    def test_short_text_with_some_signal_is_reported_as_low_confidence(
        self, detector: LanguageDetector
    ) -> None:
        result = detector.detect("kısa bir cümle ile")
        assert result.language is Language.TR
        assert result.confidence == 0.4
        assert result.token_count < LanguageDetector.MIN_TOKENS


class TestExplicitPreference:
    def test_tr_preference_overrides_an_english_document(
        self, detector: LanguageDetector, english_cv_text: str
    ) -> None:
        result = detector.detect(english_cv_text, LanguagePreference.TR)
        assert result.language is Language.TR
        assert result.confidence == 1.0

    def test_en_preference_overrides_a_turkish_document(
        self, detector: LanguageDetector, turkish_cv_text: str
    ) -> None:
        result = detector.detect(turkish_cv_text, LanguagePreference.EN)
        assert result.language is Language.EN
        assert result.confidence == 1.0

    def test_the_measured_scores_still_expose_the_mismatch(
        self, detector: LanguageDetector, turkish_cv_text: str
    ) -> None:
        forced = detector.detect(turkish_cv_text, LanguagePreference.EN)
        # The caller can see that the evidence contradicts the forced choice.
        assert forced.turkish_score > forced.english_score

    def test_auto_preference_is_the_measured_result(
        self, detector: LanguageDetector, turkish_cv_text: str
    ) -> None:
        assert detector.detect(turkish_cv_text, LanguagePreference.AUTO) == detector.detect(
            turkish_cv_text
        )


class TestDeterminism:
    def test_repeated_detection_returns_an_identical_dataclass(
        self, detector: LanguageDetector, turkish_cv_text: str
    ) -> None:
        assert detector.detect(turkish_cv_text) == detector.detect(turkish_cv_text)

    def test_the_module_singleton_agrees_with_a_fresh_instance(
        self, detector: LanguageDetector, english_cv_text: str
    ) -> None:
        assert default_language_detector.detect(english_cv_text) == detector.detect(english_cv_text)
