"""Lightweight Turkish/English language detection.

A dedicated language-id model would be overkill (and another 100 MB download)
for a binary decision between two languages whose function words barely
overlap. This detector combines stop-word frequency with Turkish-specific
orthography and returns an explicit confidence so callers can degrade
gracefully instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.enums import Language, LanguagePreference
from app.nlp.text_preprocessor import tokenize, turkish_lower

_TR_STOPWORDS: frozenset[str] = frozenset(
    {
        "ve",
        "ile",
        "için",
        "bir",
        "bu",
        "olarak",
        "olan",
        "daha",
        "gibi",
        "veya",
        "üzerinde",
        "kadar",
        "sonra",
        "önce",
        "ancak",
        "her",
        "çok",
        "en",
        "de",
        "da",
        "ise",
        "ki",
        "mi",
        "mü",
        "değil",
        "var",
        "yok",
        "tüm",
        "bütün",
        "arasında",
        "yapılan",
        "kullanılan",
        "sahip",
        "yıl",
        "ay",
        "deneyim",
        "bilgisi",
        "alanında",
        "geliştirme",
        "çalışma",
        "proje",
        "eğitim",
        "üniversitesi",
        "bölümü",
        "fakültesi",
    }
)

_EN_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "have",
        "has",
        "are",
        "was",
        "were",
        "will",
        "would",
        "should",
        "could",
        "our",
        "you",
        "your",
        "their",
        "they",
        "which",
        "while",
        "using",
        "used",
        "based",
        "such",
        "into",
        "about",
        "over",
        "than",
        "then",
        "them",
        "these",
        "those",
        "been",
        "being",
        "experience",
        "years",
        "team",
        "development",
        "skills",
        "knowledge",
        "work",
    }
)

#: Characters that only occur in Turkish text.
_TR_CHARS_RE = re.compile(r"[şğıçöüŞĞİÇÖÜ]")
#: Suffix patterns that are strong Turkish markers.
_TR_SUFFIX_RE = re.compile(
    r"\b\w+(lar|ler|ları|leri|lık|lik|luk|lük|mek|mak|dır|dir|dur|dür|yor|miş|mış)\b"
)


@dataclass(frozen=True, slots=True)
class LanguageDetection:
    """Detected language plus the evidence behind the decision."""

    language: Language
    confidence: float
    turkish_score: float
    english_score: float
    token_count: int


class LanguageDetector:
    """Detects whether a document is Turkish or English."""

    #: Below this many tokens the decision is considered unreliable.
    MIN_TOKENS = 25

    def detect(
        self,
        text: str,
        preference: LanguagePreference = LanguagePreference.AUTO,
    ) -> LanguageDetection:
        """Return the detected language.

        An explicit ``preference`` other than ``AUTO`` wins, but the measured
        scores are still reported so the caller can surface a mismatch.
        """
        tokens = tokenize(text)
        token_count = len(tokens)
        turkish_score, english_score = self._score(text, tokens)

        if preference is LanguagePreference.TR:
            return LanguageDetection(Language.TR, 1.0, turkish_score, english_score, token_count)
        if preference is LanguagePreference.EN:
            return LanguageDetection(Language.EN, 1.0, turkish_score, english_score, token_count)

        if token_count < self.MIN_TOKENS:
            leader = Language.TR if turkish_score > english_score else Language.EN
            if turkish_score == english_score == 0.0:
                return LanguageDetection(
                    Language.UNKNOWN, 0.0, turkish_score, english_score, token_count
                )
            return LanguageDetection(leader, 0.4, turkish_score, english_score, token_count)

        total = turkish_score + english_score
        if total == 0.0:
            return LanguageDetection(
                Language.UNKNOWN, 0.0, turkish_score, english_score, token_count
            )

        if turkish_score >= english_score:
            language = Language.TR
            margin = turkish_score / total
        else:
            language = Language.EN
            margin = english_score / total

        # Map a 0.5..1.0 margin onto a 0.5..1.0 confidence.
        confidence = round(min(1.0, max(0.5, margin)), 4)
        return LanguageDetection(language, confidence, turkish_score, english_score, token_count)

    def _score(self, text: str, tokens: list[str]) -> tuple[float, float]:
        if not tokens:
            return 0.0, 0.0
        lowered = turkish_lower(text)
        token_set = tokens
        turkish_hits = sum(1 for token in token_set if token in _TR_STOPWORDS)
        english_hits = sum(1 for token in token_set if token in _EN_STOPWORDS)

        per_token = 1.0 / len(token_set)
        turkish_score = turkish_hits * per_token
        english_score = english_hits * per_token

        # Orthography: Turkish-only characters are a very strong signal.
        tr_char_ratio = len(_TR_CHARS_RE.findall(lowered)) / max(len(lowered), 1)
        turkish_score += min(tr_char_ratio * 12.0, 0.45)

        suffix_hits = len(_TR_SUFFIX_RE.findall(lowered))
        turkish_score += min(suffix_hits * per_token * 0.8, 0.25)

        return round(turkish_score, 6), round(english_score, 6)


#: Module level singleton; the detector is stateless.
default_language_detector = LanguageDetector()
