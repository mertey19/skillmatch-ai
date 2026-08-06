"""Unit tests for :mod:`app.privacy.pii_filter`.

Two failure modes matter and they pull in opposite directions. Leaving personal
data in is a privacy breach; masking a technology name is a scoring bug that
silently costs the candidate points. Both directions are asserted here, and the
false-positive half is the larger one on purpose.
"""

from __future__ import annotations

import pytest

from app.privacy.pii_filter import (
    ADDRESS_PLACEHOLDER,
    BIRTH_DATE_PLACEHOLDER,
    DEMOGRAPHIC_PLACEHOLDER,
    EMAIL_PLACEHOLDER,
    IDENTITY_PLACEHOLDER,
    PHONE_PLACEHOLDER,
    URL_PLACEHOLDER,
    PiiFilter,
)

_PLACEHOLDERS = (
    EMAIL_PLACEHOLDER,
    PHONE_PLACEHOLDER,
    URL_PLACEHOLDER,
    ADDRESS_PLACEHOLDER,
    IDENTITY_PLACEHOLDER,
    BIRTH_DATE_PLACEHOLDER,
    DEMOGRAPHIC_PLACEHOLDER,
)


@pytest.fixture
def pii() -> PiiFilter:
    return PiiFilter()


class TestEmails:
    @pytest.mark.parametrize(
        "text",
        [
            "E-posta: aday.a@ornek-mail.com",
            "İletişim aday+cv@ornek-mail.com.tr üzerinden",
            "ADAY.A@ORNEK-MAIL.COM",
        ],
    )
    def test_an_address_is_masked_and_counted(self, pii: PiiFilter, text: str) -> None:
        result = pii.redact(text)
        assert "@" not in result.text
        assert EMAIL_PLACEHOLDER in result.text
        assert result.summary.emails == 1

    def test_two_addresses_are_counted_twice(self, pii: PiiFilter) -> None:
        result = pii.redact("bir@ornek-mail.com ve iki@ornek-mail.com")
        assert result.summary.emails == 2
        assert result.text.count(EMAIL_PLACEHOLDER) == 2

    def test_the_label_before_the_address_is_kept(self, pii: PiiFilter) -> None:
        assert pii.redact("E-posta: a@b.com").text == f"E-posta: {EMAIL_PLACEHOLDER}"


class TestPhones:
    @pytest.mark.parametrize(
        "text",
        [
            "Telefon: 0532 111 22 33",
            "Tel: +90 532 111 22 33",
            "GSM: 05321234567",
            "0212-000-00-00",
            "(212) 000 00 00",
            "+1 (555) 123-4567",
            "5321234567",
        ],
    )
    def test_turkish_and_international_numbers_are_masked(self, pii: PiiFilter, text: str) -> None:
        result = pii.redact(text)
        assert PHONE_PLACEHOLDER in result.text
        assert result.summary.phones == 1

    def test_the_masked_text_keeps_no_digit_run_from_the_number(self, pii: PiiFilter) -> None:
        assert "532" not in pii.redact("Telefon: 0532 111 22 33").text

    @pytest.mark.parametrize(
        "text",
        [
            "2021 - 2023 arasında çalıştım",
            "Sunucu 8000 satır işledi",
            "Python 3.11 ve Java 17 kullandım",
            "Versiyon 1.2.3.4 yayınlandı",
            "%62 oranında azalttım",
        ],
    )
    def test_a_number_that_is_not_phone_shaped_is_left_alone(
        self, pii: PiiFilter, text: str
    ) -> None:
        result = pii.redact(text)
        assert result.text == text
        assert result.summary.phones == 0


class TestUrls:
    @pytest.mark.parametrize(
        "text",
        [
            "LinkedIn: linkedin.com/in/aday-a-ornek",
            "https://github.com/aday",
            "www.ornek-portfoy.com/projeler",
            "github.com",
            "http://ornek-portfoy.com.tr/cv",
        ],
    )
    def test_profile_and_personal_urls_are_masked(self, pii: PiiFilter, text: str) -> None:
        result = pii.redact(text)
        assert URL_PLACEHOLDER in result.text
        assert result.summary.urls == 1

    def test_trailing_sentence_punctuation_stays_outside_the_mask(self, pii: PiiFilter) -> None:
        assert pii.redact("Profil: github.com/aday.").text.endswith(f"{URL_PLACEHOLDER}.")


class TestIdentityNumbers:
    def test_a_labelled_identity_number_is_masked_and_the_label_kept(self, pii: PiiFilter) -> None:
        result = pii.redact("TC Kimlik No: 12345678901")
        assert result.text == f"TC Kimlik No: {IDENTITY_PLACEHOLDER}"
        assert result.summary.identity_numbers == 1

    def test_a_bare_eleven_digit_run_is_masked(self, pii: PiiFilter) -> None:
        result = pii.redact("Başvuru sahibi 12345678901 numaralı kişidir")
        assert IDENTITY_PLACEHOLDER in result.text
        assert result.summary.identity_numbers == 1

    @pytest.mark.parametrize("text", ["1234567890", "123456789012", "01234567890"])
    def test_a_digit_run_of_the_wrong_shape_is_not_an_identity_number(
        self, pii: PiiFilter, text: str
    ) -> None:
        assert pii.redact(text).summary.identity_numbers == 0


class TestBirthDateAndDemographics:
    @pytest.mark.parametrize(
        "text",
        [
            "Doğum Tarihi: 12.04.1993",
            "Date of Birth: 1994-08-21",
            "Birth date: 21 August 1994",
        ],
    )
    def test_a_birth_date_line_is_removed(self, pii: PiiFilter, text: str) -> None:
        result = pii.redact(text)
        assert result.text == BIRTH_DATE_PLACEHOLDER
        assert result.summary.dates_of_birth == 1

    @pytest.mark.parametrize(
        "text",
        [
            "Cinsiyet: Kadın",
            "Gender: Male",
            "Medeni Durum: Bekar",
            "Marital status: Single",
            "Uyruk: T.C.",
            "Nationality: Dutch",
            "Askerlik Durumu: Tamamlandı",
            "Military service: Completed",
            "Engel Durumu: Yok",
            "Kan Grubu: A Rh+",
        ],
    )
    def test_a_protected_attribute_is_removed_together_with_its_label(
        self, pii: PiiFilter, text: str
    ) -> None:
        result = pii.redact(text)
        assert result.text == DEMOGRAPHIC_PLACEHOLDER
        assert result.summary.demographic_mentions == 1

    def test_the_removed_value_never_survives_anywhere_in_the_text(self, pii: PiiFilter) -> None:
        assert "Kadın" not in pii.redact("Cinsiyet: Kadın").text


class TestAddresses:
    def test_a_labelled_address_keeps_the_label_and_loses_the_value(self, pii: PiiFilter) -> None:
        result = pii.redact("Adres: Yıldız Mah. Çınar Sok. No: 12 Daire: 4, 34381 İstanbul")
        assert result.text == f"Adres: {ADDRESS_PLACEHOLDER}"
        assert result.summary.addresses == 1

    def test_an_unlabelled_street_line_is_masked_whole(self, pii: PiiFilter) -> None:
        result = pii.redact("Yıldız Mah. Çınar Sok. No: 12")
        assert result.text == ADDRESS_PLACEHOLDER

    def test_a_postal_code_next_to_a_province_is_an_address(self, pii: PiiFilter) -> None:
        assert pii.redact("34381 İstanbul, Türkiye").summary.addresses == 1

    @pytest.mark.parametrize(
        "line",
        [
            "Sokak hayvanları için gönüllü çalıştım",
            "Kurumsal web sitesi yenileme projesi",
            "Bilgi İşlem Daire Başkanlığı bünyesinde çalıştım",
            "İstanbul'da bir fintek şirketinde çalışıyorum",
        ],
    )
    def test_ordinary_cv_wording_is_not_mistaken_for_an_address(
        self, pii: PiiFilter, line: str
    ) -> None:
        result = pii.redact(line)
        assert result.text == line
        assert result.summary.addresses == 0


class TestTechnologyNamesSurvive:
    """A masked technology name costs the candidate points, so this is a bug class."""

    @pytest.mark.parametrize(
        "text",
        [
            "C++",
            "Node.js",
            ".NET",
            "REST API",
            "3.42/4.00",
            "ASP.NET Core ve Next.js",
            "socket.io ile gerçek zamanlı mesajlaşma",
            "Vue.js, React.js ve Express.js",
            "C++, Node.js, .NET, REST API ve 3.42/4.00",
            "Not Ortalaması: 3.42/4.00",
            "vb.net ve ado.net ile eski sistemi taşıdım",
        ],
    )
    def test_the_text_comes_back_byte_identical(self, pii: PiiFilter, text: str) -> None:
        result = pii.redact(text)
        assert result.text == text
        assert result.summary.total == 0

    def test_no_placeholder_ever_appears_in_a_pure_skill_list(self, pii: PiiFilter) -> None:
        skills = "Python, FastAPI, Django, PostgreSQL, Redis, Docker, Kubernetes, Git, "
        skills += "REST API, RabbitMQ, Elasticsearch, pytest, Linux, CI/CD, C++, Node.js, .NET"
        redacted = pii.redact(skills).text
        for placeholder in _PLACEHOLDERS:
            assert placeholder not in redacted

    def test_a_dotted_tech_name_with_a_path_is_still_protected(self, pii: PiiFilter) -> None:
        assert pii.redact("node.js/express").summary.urls == 0


class TestWholeDocuments:
    def test_every_contact_field_of_the_turkish_cv_is_masked_once(
        self, pii: PiiFilter, turkish_cv_text: str
    ) -> None:
        result = pii.redact(turkish_cv_text)
        summary = result.summary
        assert (summary.emails, summary.phones, summary.urls) == (1, 1, 1)
        assert (summary.addresses, summary.identity_numbers) == (1, 1)
        assert (summary.dates_of_birth, summary.demographic_mentions) == (1, 1)
        assert summary.total == 7

    def test_the_turkish_cv_keeps_its_technical_substance(
        self, pii: PiiFilter, turkish_cv_text: str
    ) -> None:
        redacted = pii.redact(turkish_cv_text).text
        for token in ("Python", "FastAPI", "PostgreSQL", "Kubernetes", "3.42/4.00", "REST API"):
            assert token in redacted

    def test_no_contact_value_of_the_turkish_cv_survives(
        self, pii: PiiFilter, turkish_cv_text: str
    ) -> None:
        redacted = pii.redact(turkish_cv_text).text
        for secret in (
            "aday.a@ornek-mail.com",
            "0532 111 22 33",
            "linkedin.com/in/aday-a-ornek",
            "12345678901",
            "12.04.1993",
            "Kadın",
            "Çınar Sok",
        ):
            assert secret not in redacted

    def test_the_english_cv_is_handled_by_the_same_rules(
        self, pii: PiiFilter, english_cv_text: str
    ) -> None:
        result = pii.redact(english_cv_text)
        assert result.summary.emails == 1
        assert result.summary.phones == 1
        assert result.summary.dates_of_birth == 1
        assert result.summary.demographic_mentions == 1
        assert "candidate.b@example-mail.com" not in result.text
        assert "scikit-learn" in result.text

    def test_a_job_posting_is_left_untouched(self, pii: PiiFilter, turkish_job_text: str) -> None:
        result = pii.redact(turkish_job_text)
        assert result.text == turkish_job_text
        assert result.summary.total == 0

    def test_redaction_is_deterministic(self, pii: PiiFilter, turkish_cv_text: str) -> None:
        first = pii.redact(turkish_cv_text)
        second = pii.redact(turkish_cv_text)
        assert first.text == second.text
        assert first.summary == second.summary


class TestApiSurface:
    def test_empty_input_returns_an_empty_result(self, pii: PiiFilter) -> None:
        result = pii.redact("")
        assert result.text == ""
        assert result.summary.total == 0

    def test_contains_pii_agrees_with_redact(self, pii: PiiFilter) -> None:
        assert pii.contains_pii("aday.a@ornek-mail.com") is True
        assert pii.contains_pii("Python ve C++ deneyimi") is False
        assert pii.contains_pii("") is False

    def test_an_excerpt_is_single_line_redacted_and_bounded(
        self, pii: PiiFilter, turkish_cv_text: str
    ) -> None:
        excerpt = pii.redact_excerpt(turkish_cv_text, 100)
        assert "\n" not in excerpt
        assert "aday.a@ornek-mail.com" not in excerpt
        assert len(excerpt) <= 101  # the ellipsis is appended after the cut

    def test_a_short_excerpt_is_not_truncated(self, pii: PiiFilter) -> None:
        assert pii.redact_excerpt("Python ve FastAPI", 240) == "Python ve FastAPI"

    def test_a_zero_length_excerpt_is_empty(self, pii: PiiFilter) -> None:
        assert pii.redact_excerpt("herhangi bir metin", 0) == ""

    def test_the_summary_total_is_the_sum_of_its_parts(self, pii: PiiFilter) -> None:
        summary = pii.redact("a@b.com 0532 111 22 33 Cinsiyet: Kadın").summary
        assert summary.total == (
            summary.emails
            + summary.phones
            + summary.urls
            + summary.addresses
            + summary.identity_numbers
            + summary.dates_of_birth
            + summary.demographic_mentions
        )
