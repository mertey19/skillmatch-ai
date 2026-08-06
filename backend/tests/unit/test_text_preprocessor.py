"""Unit tests for :mod:`app.nlp.text_preprocessor`.

The whole NLP layer compares strings that went through these functions, so the
Turkish case-mapping and the token shapes they produce are load-bearing: if
``tokenize`` ever splits ``c++`` into ``c``, the skill extractor silently starts
reporting the wrong language.
"""

from __future__ import annotations

import pytest

from app.nlp.text_preprocessor import (
    STOP_TOKENS,
    clean_text,
    content_tokens,
    extract_bullets,
    fold,
    has_quantified_outcome,
    is_bullet_line,
    join_non_empty,
    normalize_term,
    split_lines,
    split_sentences,
    squash,
    strip_bullet,
    tokenize,
    truncate_for_embedding,
    turkish_lower,
)


class TestTurkishCaseMapping:
    """``I``/``ı``/``İ``/``i`` must not go through :meth:`str.lower`."""

    def test_turkish_lower_maps_dotless_and_dotted_i(self) -> None:
        assert turkish_lower("IŞIK") == "ışık"
        assert turkish_lower("İSTANBUL") == "istanbul"
        assert turkish_lower("Iıİi") == "ııii"

    def test_turkish_lower_differs_from_str_lower_on_capital_i(self) -> None:
        # ``"I".lower()`` is ASCII ``i``; Turkish requires the dotless ``ı``.
        assert "I".lower() == "i"
        assert turkish_lower("I") == "ı"

    def test_turkish_lower_is_idempotent(self) -> None:
        once = turkish_lower("IŞIK İSTANBUL")
        assert turkish_lower(once) == once

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("I", "i"),
            ("ı", "i"),
            ("İ", "i"),
            ("i", "i"),
        ],
    )
    def test_fold_collapses_the_four_i_variants_onto_one_key(
        self, source: str, expected: str
    ) -> None:
        assert fold(source) == expected

    def test_fold_round_trips_the_same_word_written_four_ways(self) -> None:
        variants = ["ISIK", "ışık", "IŞIK", "Işık"]
        assert {fold(variant) for variant in variants} == {"isik"}

    def test_fold_preserves_length_so_offsets_stay_valid(self) -> None:
        # The PII filter matches on the folded copy and slices the original.
        source = "Şu ĞÜÇÖ İzmir'de çalıştım"
        assert len(fold(source)) == len(source)

    def test_fold_removes_every_turkish_diacritic(self) -> None:
        assert fold("ŞĞÜÖÇI şğüöçı") == "sguoci sguoci"


class TestCleanText:
    def test_empty_input_returns_empty_string(self) -> None:
        assert clean_text("") == ""

    def test_windows_and_mac_newlines_are_normalised(self) -> None:
        assert clean_text("bir\r\niki\riki buçuk") == "bir\niki\niki buçuk"

    def test_end_of_line_hyphenation_is_rejoined(self) -> None:
        assert clean_text("geliş-\ntirdim") == "geliştirdim"

    def test_control_characters_become_spaces(self) -> None:
        assert clean_text("a\x00b\x07c") == "a b c"

    def test_runs_of_blank_lines_collapse_to_one_paragraph_break(self) -> None:
        assert clean_text("bir\n\n\n\n\niki") == "bir\n\niki"

    def test_horizontal_whitespace_collapses_and_lines_are_stripped(self) -> None:
        assert clean_text("  bir     iki  \n   üç ") == "bir iki\nüç"

    def test_nfkc_normalisation_expands_compatibility_forms(self) -> None:
        # U+FF30 FULLWIDTH LATIN CAPITAL LETTER P, U+FF39 ... Y.
        assert clean_text("ＰＹＴＨＯＮ") == "PYTHON"


class TestTokenize:
    def test_plus_and_dot_survive_inside_a_token(self) -> None:
        assert tokenize("C++ ve Node.js") == ["c++", "ve", "node.js"]

    def test_c_plus_plus_is_never_split_into_a_bare_c(self) -> None:
        tokens = tokenize("C++ deneyimi")
        assert "c++" in tokens
        assert "c" not in tokens

    def test_version_and_gpa_style_numbers_stay_one_token(self) -> None:
        assert "3.42/4.00" in tokenize("Not Ortalaması: 3.42/4.00")

    def test_sharp_survives_for_c_sharp(self) -> None:
        assert "c#" in tokenize("C# ile ASP.NET yazdım")

    def test_tokens_are_folded_to_the_comparison_alphabet(self) -> None:
        assert tokenize("IŞIK Şirketi") == ["isik", "sirketi"]

    def test_content_tokens_drop_stop_words_and_single_characters(self) -> None:
        tokens = content_tokens("Bu bir C++ ve Node.js projesidir")
        assert tokens == ["c++", "node.js", "projesidir"]
        assert not STOP_TOKENS.intersection(tokens)


class TestNormalisationKeys:
    def test_normalize_term_strips_punctuation_noise_but_keeps_the_name(self) -> None:
        assert normalize_term("  — Node.JS —  ") == "node.js"
        assert normalize_term("C++,") == "c++"

    def test_normalize_term_does_not_unify_spelling_variants(self) -> None:
        # Uniting these is alias resolution's job, deliberately not this one's.
        assert normalize_term("Node.js") != normalize_term("NodeJS")

    def test_squash_drops_every_separator(self) -> None:
        assert squash("Node.js") == "nodejs"
        assert squash("node js") == "nodejs"
        assert squash("NodeJS") == "nodejs"

    def test_squash_keeps_the_characters_that_name_a_language(self) -> None:
        assert squash("C++") == "c++"
        assert squash("C#") == "c#"


class TestSplitting:
    def test_sentences_split_on_terminators_and_newlines(self) -> None:
        text = "Bir cümle. İkinci cümle!\nÜçüncü satır"
        assert split_sentences(text) == ["Bir cümle.", "İkinci cümle!", "Üçüncü satır"]

    def test_a_decimal_number_does_not_end_a_sentence(self) -> None:
        assert split_sentences("Ortalama 3.42 oldu") == ["Ortalama 3.42 oldu"]

    def test_split_lines_drops_blank_lines_and_strips(self) -> None:
        assert split_lines("  bir  \n\n   iki\n \n") == ["bir", "iki"]


class TestBullets:
    @pytest.mark.parametrize("line", ["• Madde", "- Madde", "▪ Madde", "1) Madde", "2. Madde"])
    def test_bullet_lines_are_recognised(self, line: str) -> None:
        assert is_bullet_line(line) is True

    @pytest.mark.parametrize("line", ["Madde", "", "   ", "2021 - 2023 Örnek A.Ş."])
    def test_non_bullet_lines_are_rejected(self, line: str) -> None:
        assert is_bullet_line(line) is False

    def test_strip_bullet_removes_glyphs_and_numbering(self) -> None:
        assert strip_bullet("  •  Madde bir") == "Madde bir"
        assert strip_bullet("1) Madde iki") == "Madde iki"
        assert strip_bullet("Madde üç") == "Madde üç"

    def test_extract_bullets_prefers_real_bullets(self) -> None:
        block = "- Birinci madde\n- İkinci madde\nBu bir açıklama cümlesidir."
        assert extract_bullets(block) == ["Birinci madde", "İkinci madde"]

    def test_extract_bullets_falls_back_to_sentences_when_there_are_none(self) -> None:
        block = "Birinci uzun cümle burada. İkinci uzun cümle de burada."
        assert extract_bullets(block) == [
            "Birinci uzun cümle burada.",
            "İkinci uzun cümle de burada.",
        ]


class TestQuantifiedOutcome:
    @pytest.mark.parametrize(
        "text",
        [
            "Gecikmeyi %62 azalttım",
            "Reduced error rate by 40%",
            "1200 indirme aldı",
            "Saniyede 8000 istek işledi",
            "Cut the cycle from three days to 4 hours",
            "Serves 15000 requests per day",
            "Ekibi 3 kat büyüttüm",
            "Kurulum süresini 120 dakika kısalttım",
        ],
    )
    def test_measurable_outcomes_are_detected(self, text: str) -> None:
        assert has_quantified_outcome(text) is True

    @pytest.mark.parametrize(
        "text",
        [
            "Takım çalışmasına yatkınım",
            "Kod incelemesi süreçlerini yönettim",
            "Responsible for the payment service",
            "",
        ],
    )
    def test_prose_without_a_figure_is_not_quantified(self, text: str) -> None:
        assert has_quantified_outcome(text) is False


class TestTruncateForEmbedding:
    def test_short_text_is_returned_unchanged(self) -> None:
        assert truncate_for_embedding("kısa metin", 100) == "kısa metin"

    def test_long_text_is_cut_on_a_word_boundary(self) -> None:
        result = truncate_for_embedding("abcdef ghijkl mnopqr", 10)
        assert result == "abcdef"

    def test_a_single_long_word_is_cut_hard_rather_than_emptied(self) -> None:
        result = truncate_for_embedding("abcdefghijklmnop qr", 10)
        assert result == "abcdefghij"

    def test_the_result_never_exceeds_the_limit(self) -> None:
        assert len(truncate_for_embedding("a" * 500, 64)) == 64


class TestJoinNonEmpty:
    def test_blank_and_none_parts_are_dropped(self) -> None:
        assert join_non_empty(["Python", None, "   ", "FastAPI"]) == "Python FastAPI"

    def test_separator_is_honoured(self) -> None:
        assert join_non_empty(["a", "b"], separator=", ") == "a, b"
