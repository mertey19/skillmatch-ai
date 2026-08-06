"""Folded-text helpers shared by the job posting modules."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import TypeVar

from app.nlp.experience_extractor import CompiledMarker
from app.nlp.text_preprocessor import fold

_MarkerKeyT = TypeVar("_MarkerKeyT")


def lookup(values: Sequence[str]) -> dict[str, str]:
    """Index display terms by their folded form."""
    return {fold(value): value for value in values}


def alternation_pattern(keys: Iterable[str]) -> re.Pattern[str]:
    """One whole-word alternation over folded keys, longest match first."""
    ordered = sorted({key for key in keys if key}, key=lambda item: (-len(item), item))
    return re.compile(rf"(?<!\w)(?:{'|'.join(re.escape(key) for key in ordered)})(?!\w)")


def marker_words(markers: Iterable[str]) -> frozenset[str]:
    """The individual folded words of the markers that announce structure.

    A candidate keyword built solely out of these ("tercih sebebi",
    "bachelor") describes how the posting is organised, not what the role is
    about, so it is not published as domain vocabulary.
    """
    return frozenset(word for marker in markers for word in fold(marker).split() if word)


def matched_keys(markers: Sequence[CompiledMarker[_MarkerKeyT]], folded: str) -> list[_MarkerKeyT]:
    """Every marker key present in ``folded``, longest form winning an overlap.

    Claiming spans is what keeps "yüksek lisans" from also counting as
    "lisans", and "lisans" from also counting as "lise".
    """
    claimed: list[tuple[int, int]] = []
    keys: list[_MarkerKeyT] = []
    for marker in markers:
        for match in marker.pattern.finditer(folded):
            start, end = match.span()
            if any(start < other_end and other_start < end for other_start, other_end in claimed):
                continue
            claimed.append((start, end))
            keys.append(marker.key)
    return keys


def unique_folded(values: Iterable[str]) -> list[str]:
    """Deduplicate on the folded form, keeping the first spelling seen."""
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = value.strip()
        key = fold(text)
        if not text or key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result
