"""Deterministic text normalisation shared by every NLP module.

Turkish needs special care: ``I``/``ı`` and ``İ``/``i`` do not round-trip
through :meth:`str.lower`, and accent folding must be explicit rather than a
side effect of ``unicodedata`` normalisation.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

#: Turkish-aware lowercase mapping applied before :meth:`str.lower`.
_TR_LOWER_MAP = str.maketrans({"I": "ı", "İ": "i"})
#: Accent folding used for fuzzy comparison only, never for display.
_FOLD_MAP = str.maketrans(
    {
        "ş": "s",
        "Ş": "s",
        "ı": "i",
        "İ": "i",
        "ğ": "g",
        "Ğ": "g",
        "ü": "u",
        "Ü": "u",
        "ö": "o",
        "Ö": "o",
        "ç": "c",
        "Ç": "c",
        "â": "a",
        "î": "i",
        "û": "u",
        "é": "e",
    }
)

_BULLET_CHARS = "•▪◦‣∙·–—*-‧"
_BULLET_RE = re.compile(rf"^\s*[{re.escape(_BULLET_CHARS)}]+\s*")
_WHITESPACE_RE = re.compile(r"[ \t   ]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
# A hyphen at end-of-line that splits a word across lines.
_DEHYPHENATE_RE = re.compile(r"(\w)-\n(\w)")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TOKEN_RE = re.compile(r"[a-zA-ZÀ-ɏ0-9](?:[a-zA-ZÀ-ɏ0-9+#.\-/_]*[a-zA-ZÀ-ɏ0-9+#])?")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÇĞİÖŞÜ0-9])|\n+")
# Every Turkish unit below is paired with its English equivalent on purpose: an
# English CV must earn the same "measurable outcome" credit as the Turkish one.
_QUANTIFIED_RE = re.compile(
    r"(%\s?\d+|\d+\s?%|\d[\d.,]*\s?(x|kat|adet|kullanıcı|users?|downloads?|indirme|"
    r"müşteri|customers?|kayıt|records?|satır|rows?|istek|requests?|ms|sn|saniye|dakika|"
    r"saat|gün|hafta|ay|yıl|years?|months?|weeks?|days?|hours?|minutes?|seconds?|"
    r"k\b|bin|milyon|million|req/s|rps|tps|qps|mb|gb|tb))",
    re.IGNORECASE,
)

#: Terms that survive normalisation but carry no matching signal.
STOP_TOKENS: frozenset[str] = frozenset(
    {
        "ve",
        "veya",
        "ile",
        "için",
        "gibi",
        "olan",
        "olarak",
        "bir",
        "bu",
        "da",
        "de",
        "the",
        "and",
        "or",
        "with",
        "for",
        "of",
        "to",
        "in",
        "on",
        "at",
        "as",
        "by",
        "an",
        "a",
        "is",
        "are",
        "be",
        "will",
        "you",
        "we",
        "our",
        "your",
    }
)


def clean_text(raw: str) -> str:
    """Normalise a freshly extracted document into comparable plain text.

    Applies NFKC normalisation, strips control characters, re-joins words that
    a PDF extractor split with a trailing hyphen, and collapses runaway
    whitespace while preserving paragraph structure.
    """
    if not raw:
        return ""
    text = unicodedata.normalize("NFKC", raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_RE.sub(" ", text)
    text = _DEHYPHENATE_RE.sub(r"\1\2", text)
    text = _WHITESPACE_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


def turkish_lower(value: str) -> str:
    """Lowercase ``value`` with correct Turkish dotted/dotless ``i`` handling."""
    return value.translate(_TR_LOWER_MAP).lower()


def fold(value: str) -> str:
    """Return an accent-folded, lowercase form used for fuzzy comparison."""
    return turkish_lower(value).translate(_FOLD_MAP)


def normalize_term(value: str) -> str:
    """Canonical comparison key for a skill or keyword.

    ``"Node.JS"``, ``"node js"`` and ``"NodeJS"`` all differ here on purpose —
    alias resolution, not normalisation, is responsible for uniting them. What
    this function does remove is punctuation noise and duplicate whitespace.
    """
    text = fold(value)
    text = re.sub(r"[^\w+#/.\- ]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .-")


def squash(value: str) -> str:
    """Aggressive key that drops every separator: ``node.js`` -> ``nodejs``."""
    return re.sub(r"[^a-z0-9+#]", "", fold(value))


def tokenize(value: str) -> list[str]:
    """Split text into comparison tokens, preserving ``c++`` and ``node.js``."""
    return [match.group(0) for match in _TOKEN_RE.finditer(fold(value))]


def content_tokens(value: str) -> list[str]:
    """Tokens with stop words removed."""
    return [token for token in tokenize(value) if token not in STOP_TOKENS and len(token) > 1]


def split_sentences(value: str) -> list[str]:
    """Split into sentences/lines suitable for sentence-level embedding."""
    parts = _SENTENCE_SPLIT_RE.split(value)
    return [part.strip() for part in parts if part and part.strip()]


def split_lines(value: str) -> list[str]:
    return [line.strip() for line in value.split("\n") if line.strip()]


def strip_bullet(line: str) -> str:
    """Remove a leading bullet glyph or numbering from ``line``."""
    without_glyph = _BULLET_RE.sub("", line)
    return re.sub(r"^\s*\(?\d{1,2}[.)]\s+", "", without_glyph).strip()


def is_bullet_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    return bool(_BULLET_RE.match(stripped)) or bool(re.match(r"^\(?\d{1,2}[.)]\s+", stripped))


def extract_bullets(block: str) -> list[str]:
    """Return the bullet items of a block, falling back to sentence split."""
    lines = split_lines(block)
    bullets = [strip_bullet(line) for line in lines if is_bullet_line(line)]
    if bullets:
        return [item for item in bullets if len(item) > 2]
    return [item for item in split_sentences(block) if len(item) > 12]


def has_quantified_outcome(text: str) -> bool:
    """True when the text contains a measurable figure (%, count, duration)."""
    return bool(_QUANTIFIED_RE.search(text))


def truncate_for_embedding(text: str, max_chars: int) -> str:
    """Trim ``text`` to ``max_chars`` on a word boundary."""
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    space = cut.rfind(" ")
    return cut[:space] if space > max_chars // 2 else cut


def join_non_empty(parts: Iterable[str | None], separator: str = " ") -> str:
    return separator.join(part.strip() for part in parts if part and part.strip())
