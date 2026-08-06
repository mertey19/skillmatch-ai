"""Keyword extraction: ranking, filtering and phrase handling."""

from __future__ import annotations

import re

import pytest

from app.domain.enums import Language
from app.nlp.keyword_extractor import (
    MIN_TERM_CHARS,
    KeywordCandidate,
    KeywordExtractor,
)
from app.nlp.taxonomy import SkillTaxonomy

#: Five short sentences: enough for the TF-IDF path, small enough to reason about.
DATA_SCIENCE_DOC = """Veri bilimi ekibinde çalıştım.
Veri bilimi projelerinde model kurdum.
Veri temizliği yaptım.
Veri görselleştirme raporları hazırladım.
Model doğrulama süreçlerini yürüttüm."""

BACKEND_DOC = """Python ve Django ile REST API geliştirdim.
PostgreSQL veritabanı tasarımı yaptım.
Docker kullanarak dağıtım süreçlerini otomatikleştirdim."""


@pytest.fixture
def keywords(taxonomy: SkillTaxonomy) -> KeywordExtractor:
    return KeywordExtractor(taxonomy)


def _is_subphrase(candidate: str, container: str) -> bool:
    small = candidate.split(" ")
    big = container.split(" ")
    if len(small) >= len(big):
        return False
    return any(big[index : index + len(small)] == small for index in range(len(big)))


# ------------------------------------------------------------------- ranking
def test_extraction_is_deterministic(keywords: KeywordExtractor) -> None:
    first = keywords.extract(BACKEND_DOC, Language.TR, limit=12)
    second = keywords.extract(BACKEND_DOC, Language.TR, limit=12)
    assert first == second
    assert len(first) == 12


def test_scores_are_normalised_and_monotonically_decreasing(
    keywords: KeywordExtractor,
) -> None:
    candidates = keywords.extract_candidates(DATA_SCIENCE_DOC, Language.TR, limit=15)
    scores = [candidate.score for candidate in candidates]
    assert scores == sorted(scores, reverse=True)
    assert max(scores) == pytest.approx(1.0)
    assert all(0.0 < score <= 1.0 for score in scores)


def test_extract_returns_the_terms_of_extract_candidates(keywords: KeywordExtractor) -> None:
    candidates = keywords.extract_candidates(BACKEND_DOC, Language.TR, limit=8)
    assert keywords.extract(BACKEND_DOC, Language.TR, limit=8) == [
        candidate.term for candidate in candidates
    ]
    assert all(isinstance(candidate, KeywordCandidate) for candidate in candidates)


def test_limit_is_respected(keywords: KeywordExtractor) -> None:
    assert len(keywords.extract(DATA_SCIENCE_DOC, Language.TR, limit=3)) == 3
    assert keywords.extract(DATA_SCIENCE_DOC, Language.TR, limit=0) == []
    assert keywords.extract_candidates(DATA_SCIENCE_DOC, Language.TR, limit=-5) == []


@pytest.mark.parametrize("text", ["", "   ", "\n\n"])
def test_blank_documents_yield_nothing(keywords: KeywordExtractor, text: str) -> None:
    assert keywords.extract(text, Language.TR) == []
    assert keywords.extract_candidates(text, Language.EN) == []


def test_a_single_sentence_falls_back_to_frequency_ranking(
    keywords: KeywordExtractor,
) -> None:
    """With one sentence there is no corpus, so repetition decides the order."""
    candidates = keywords.extract_candidates(
        "kubernetes kubernetes kubernetes terraform ansible", Language.EN, limit=3
    )
    assert candidates[0].term == "kubernetes"
    assert candidates[0].score == pytest.approx(1.0)
    assert candidates[1].score < candidates[0].score


def test_a_digits_only_document_yields_nothing(keywords: KeywordExtractor) -> None:
    assert keywords.extract_candidates("2023 2024 2025", Language.EN) == []


# ----------------------------------------------------------------- filtering
def test_turkish_and_recruiting_stop_words_are_dropped(keywords: KeywordExtractor) -> None:
    terms = keywords.extract(
        "Aranan nitelikler için deneyim ve bilgi gereklidir.\n"
        "Adaylar Kubernetes ve Terraform bilgisi ile başvurmalıdır.\n"
        "Ekip içinde yetkinlik ve beceri beklenmektedir.",
        Language.TR,
        limit=25,
    )
    forbidden = {
        "ve",
        "için",
        "icin",
        "aday",
        "adaylar",
        "nitelikler",
        "deneyim",
        "bilgi",
        "bilgisi",
        "yetkinlik",
        "beceri",
        "ekip",
    }
    assert forbidden.isdisjoint(terms)
    assert "kubernetes" in terms
    assert "terraform" in terms


def test_english_stop_words_are_dropped(keywords: KeywordExtractor) -> None:
    terms = keywords.extract(
        "The team will build and maintain data pipelines with Python.\n"
        "You should have strong experience with distributed systems.\n"
        "We are looking for a candidate who can join quickly.",
        Language.EN,
        limit=25,
    )
    forbidden = {"the", "and", "with", "for", "experience", "candidate", "skills"}
    assert forbidden.isdisjoint(terms)
    assert "data pipelines" in terms


def test_unknown_language_drops_both_vocabularies(keywords: KeywordExtractor) -> None:
    terms = keywords.extract(
        "Python and Django ile REST API geliştirdim.\n"
        "The PostgreSQL veritabanı tasarımı ve bakımı yapıldı.\n"
        "Docker with Kubernetes kullanıldı.",
        Language.UNKNOWN,
        limit=25,
    )
    assert {"the", "and", "with", "ve", "ile"}.isdisjoint(terms)


def test_no_term_is_shorter_than_the_minimum(keywords: KeywordExtractor) -> None:
    terms = keywords.extract(DATA_SCIENCE_DOC, Language.TR, limit=25)
    assert terms
    assert all(len(term) >= MIN_TERM_CHARS for term in terms)


def test_quantities_never_become_keywords(keywords: KeywordExtractor) -> None:
    terms = keywords.extract(
        "En az 3 yıl Python deneyimi aranmaktadır.\n"
        "5+ yıl mikroservis tecrübesi beklenmektedir.\n"
        "2023 yılından beri Docker kullanılmaktadır.",
        Language.TR,
        limit=25,
    )
    numeric = re.compile(r"[0-9][0-9.,:/+%-]*\Z")
    assert all(numeric.match(word) is None for term in terms for word in term.split(" "))
    assert {"3", "5", "2023", "3 yil", "5+ yil"}.isdisjoint(terms)
    assert "mikroservis" in terms


def test_a_phrase_never_spans_a_coordinating_word(keywords: KeywordExtractor) -> None:
    terms = keywords.extract(
        "PostgreSQL ve Redis kullandım.\nPostgreSQL ve Redis ile önbellek kurdum.",
        Language.TR,
        limit=20,
    )
    assert "postgresql" in terms
    assert "redis" in terms
    assert all(" ve " not in f" {term} " for term in terms)


def test_a_phrase_never_starts_or_ends_on_a_stop_word(keywords: KeywordExtractor) -> None:
    terms = keywords.extract(BACKEND_DOC, Language.TR, limit=25)
    stop_words = {"ve", "ile", "icin", "bir"}
    for term in terms:
        words = term.split(" ")
        assert words[0] not in stop_words
        assert words[-1] not in stop_words


# --------------------------------------------------------- phrase suppression
def test_no_selected_term_is_a_subphrase_of_a_stronger_one(
    keywords: KeywordExtractor,
) -> None:
    terms = keywords.extract(DATA_SCIENCE_DOC, Language.TR, limit=25)
    for index, term in enumerate(terms):
        assert not any(_is_subphrase(term, stronger) for stronger in terms[:index])


def test_a_fragment_of_an_accepted_phrase_is_dropped(keywords: KeywordExtractor) -> None:
    """``bilimi ekibinde çalıştım`` outranks ``ekibinde``, which is then redundant."""
    terms = keywords.extract(DATA_SCIENCE_DOC, Language.TR, limit=25)
    assert "bilimi ekibinde calistim" in terms
    assert "ekibinde" not in terms
    assert "calistim" not in terms


# ------------------------------------------------------------- skill tagging
def test_taxonomy_skills_are_flagged_but_still_returned(keywords: KeywordExtractor) -> None:
    candidates = keywords.extract_candidates(BACKEND_DOC, Language.TR, limit=25)
    by_term = {candidate.term: candidate for candidate in candidates}
    assert by_term["python"].is_skill is True
    assert by_term["docker"].is_skill is True
    assert by_term["postgresql veritabani tasarimi"].is_skill is False
