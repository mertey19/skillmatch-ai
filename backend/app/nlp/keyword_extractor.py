"""Unsupervised keyword extraction for a single CV or job posting.

There is no background corpus to compute a real IDF against, so the document's
own sentences are used as the corpus: a term that appears in a handful of
sentences is distinctive for this document, while one that appears in nearly
all of them is boilerplate. That trick collapses when the document has fewer
than two sentences, in which case the extractor falls back to plain frequency
ranking instead of pretending to have a corpus.

Every vocabulary constant below is written in *folded* form (lowercase, accent
free) because every comparison in this module happens on ``fold()``-ed text.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from app.core.logging import get_logger
from app.domain.enums import Language
from app.nlp.taxonomy import SkillTaxonomy, get_taxonomy
from app.nlp.text_preprocessor import STOP_TOKENS, fold, split_sentences

logger = get_logger(__name__)

#: Shortest keyword accepted; below this a term carries no matching signal.
MIN_TERM_CHARS = 3
#: TF-IDF needs at least this many documents (sentences) to produce an IDF.
MIN_SENTENCES_FOR_TFIDF = 2
#: Longest phrase considered, in tokens.
MAX_NGRAM = 3

#: Technical words must survive tokenisation intact: ``ci/cd``, ``node.js``,
#: ``c++`` and ``asp.net`` are single keywords, not punctuation soup. The
#: pattern runs over already folded (lowercase, accent free) text.
WORD_PATTERN = r"[a-z0-9][a-z0-9+#._/-]*[a-z0-9+#]|[a-z0-9]"
_WORD_RE = re.compile(WORD_PATTERN)
#: A word made only of digits and numeric punctuation ("2023", "3+", "10,5").
_NUMERIC_RE = re.compile(r"[0-9][0-9.,:/+%-]*\Z")

_TURKISH_STOP_SOURCE = (
    "ve veya ile icin gibi olan olarak olup olmak bir bu su o da de ki mi mu "
    "ama fakat ancak cok daha en her hem ise kadar sonra once uzere gore "
    "ayrica yani tum butun bazi kendi var yok degil uzerinde arasinda icinde "
    "birlikte sahip ya ne nasil hangi boylece eger veyahut vb vs gerek arti "
    "eksi adet uzeri alti yeni iyi az fazla yil yila yillik ay aylik"
)
_ENGLISH_STOP_SOURCE = (
    "the and or with for of to in on at as by an a is are be been being will "
    "would shall should can could may might must do does did have has had you "
    "your we our us they their them it its this that these those from not but "
    "if then than so such which who whom what when where why how all any each "
    "more most other some only own same very also into about after before "
    "between during over under again both few no nor too per via etc plus up out"
)
#: Recruiting boilerplate carries no domain signal in either language. Turkish
#: is agglutinative and this module does not lemmatise, so the inflected forms
#: that actually occur in postings are listed explicitly.
_RECRUITING_STOP_SOURCE = (
    "aday adaylar adaylarin araniyor aranan basvuru pozisyon ilan sirket firma "
    "gorev gorevler gorevi nitelikler beklentiler sorumluluklar sorumluluk "
    "avantajlar yan haklar calisan calisanlar ekip ekibi "
    "bilgi bilgisi bilgisine deneyim deneyimi deneyime tecrube tecrubesi "
    "hakimiyet hakim seviye seviyede seviyesinde derece derecede dereceli "
    "konu konusu konusunda konularinda alan alani alaninda yetkinlik "
    "yetkinlikler beceri becerileri surec sureci surecleri sureclerine "
    "asgari azami tercihen zorunlu gereklilik "
    "candidate candidates applicant applicants job role jobs roles "
    "position company responsibilities requirements requirement qualifications "
    "benefits apply hiring offer looking join please "
    "experience experiences knowledge skill skills strong good excellent "
    "ability understanding familiarity proficiency proficient hands "
    "year years minimum least preferred nice ideally"
)
#: Coordinating words mark a phrase boundary: an n-gram that spans one
#: ("postgresql ve redis") is two keywords glued together, not one phrase.
_PHRASE_BREAK_SOURCE = "ve veya ile ya ama fakat ancak and or with plus"


def _folded_set(source: str) -> frozenset[str]:
    """Fold a whitespace-separated vocabulary into a comparison-ready set."""
    return frozenset(fold(word) for word in source.split() if word)


#: ``STOP_TOKENS`` is declared in display form; comparisons happen on folded text.
BASE_STOP_WORDS: frozenset[str] = frozenset(fold(token) for token in STOP_TOKENS)
TURKISH_STOP_WORDS: frozenset[str] = _folded_set(_TURKISH_STOP_SOURCE)
ENGLISH_STOP_WORDS: frozenset[str] = _folded_set(_ENGLISH_STOP_SOURCE)
RECRUITING_STOP_WORDS: frozenset[str] = _folded_set(_RECRUITING_STOP_SOURCE)
PHRASE_BREAK_WORDS: frozenset[str] = _folded_set(_PHRASE_BREAK_SOURCE)

_STOP_WORDS_BY_LANGUAGE: dict[Language, frozenset[str]] = {
    Language.TR: BASE_STOP_WORDS | TURKISH_STOP_WORDS | RECRUITING_STOP_WORDS,
    Language.EN: BASE_STOP_WORDS | ENGLISH_STOP_WORDS | RECRUITING_STOP_WORDS,
    Language.UNKNOWN: (
        BASE_STOP_WORDS | TURKISH_STOP_WORDS | ENGLISH_STOP_WORDS | RECRUITING_STOP_WORDS
    ),
}


@dataclass(frozen=True, slots=True)
class KeywordCandidate:
    """A ranked term with its normalised score and taxonomy status."""

    term: str
    score: float
    is_skill: bool


class KeywordExtractor:
    """Ranks the domain vocabulary of one document.

    Skills are *not* filtered out: the caller (keyword coverage matching)
    decides whether a term that is also a taxonomy skill should be counted
    twice, so such terms are returned with ``is_skill=True`` instead of dropped.
    """

    def __init__(self, taxonomy: SkillTaxonomy | None = None) -> None:
        self._taxonomy = taxonomy or get_taxonomy()

    # ----------------------------------------------------------- public API
    def extract(self, text: str, language: Language, *, limit: int = 25) -> list[str]:
        """Return the top ``limit`` keyword strings, strongest first."""
        candidates = self.extract_candidates(text, language, limit=limit)
        return [candidate.term for candidate in candidates]

    def extract_candidates(
        self, text: str, language: Language, *, limit: int = 25
    ) -> list[KeywordCandidate]:
        """Return the top ``limit`` keywords together with their scores."""
        if limit <= 0:
            return []
        sentences = [folded for folded in (fold(part) for part in split_sentences(text)) if folded]
        if not sentences:
            return []

        if len(sentences) < MIN_SENTENCES_FOR_TFIDF:
            scores = self._frequency_scores(sentences)
        else:
            scores = self._tfidf_scores(sentences)
        return self._select(scores, self._stop_words(language), limit)

    # -------------------------------------------------------------- ranking
    def _tfidf_scores(self, sentences: list[str]) -> dict[str, float]:
        """Rank n-grams by their summed TF-IDF mass over the document's sentences."""
        from sklearn.feature_extraction.text import TfidfVectorizer

        vectorizer = TfidfVectorizer(
            lowercase=False,
            token_pattern=WORD_PATTERN,
            ngram_range=(1, MAX_NGRAM),
            sublinear_tf=True,
            min_df=1,
        )
        try:
            matrix = vectorizer.fit_transform(sentences)
        except ValueError as error:
            # Raised when the vocabulary comes out empty (digits-only input).
            logger.debug(
                "tfidf_vocabulary_empty",
                extra={"error_type": type(error).__name__, "sentence_count": len(sentences)},
            )
            return self._frequency_scores(sentences)

        totals = np.asarray(matrix.sum(axis=0)).ravel()
        names = [str(name) for name in vectorizer.get_feature_names_out()]
        return {name: float(value) for name, value in zip(names, totals, strict=True)}

    def _frequency_scores(self, sentences: list[str]) -> dict[str, float]:
        """Plain n-gram frequency, used when there is no corpus to weigh against."""
        counter: Counter[str] = Counter()
        for sentence in sentences:
            words = _WORD_RE.findall(sentence)
            for size in range(1, MAX_NGRAM + 1):
                for index in range(len(words) - size + 1):
                    counter[" ".join(words[index : index + size])] += 1
        return {term: float(count) for term, count in counter.items()}

    # ------------------------------------------------------------ selection
    def _select(
        self,
        scores: Mapping[str, float],
        stop_words: frozenset[str],
        limit: int,
    ) -> list[KeywordCandidate]:
        """Filter, normalise and rank the raw scores deterministically."""
        highest = max(scores.values(), default=0.0)
        if highest <= 0.0:
            return []

        acceptable = (
            (term, raw) for term, raw in scores.items() if self._is_acceptable(term, stop_words)
        )
        ranked = sorted(acceptable, key=lambda item: (-item[1], item[0]))

        selected: list[KeywordCandidate] = []
        accepted_words: list[tuple[str, ...]] = []
        for term, raw in ranked:
            words = tuple(term.split(" "))
            # A phrase already covered by a stronger, longer phrase adds nothing.
            if any(_is_subphrase(words, other) for other in accepted_words):
                continue
            accepted_words.append(words)
            selected.append(
                KeywordCandidate(
                    term=term,
                    score=round(raw / highest, 4),
                    is_skill=self._taxonomy.resolve(term) is not None,
                )
            )
            if len(selected) >= limit:
                break
        return selected

    def _is_acceptable(self, term: str, stop_words: frozenset[str]) -> bool:
        """Keep only noun-ish, non-numeric phrases that can carry domain meaning."""
        if len(term) < MIN_TERM_CHARS:
            return False
        words = term.split(" ")
        # A phrase must not open or close on a function word, and one made
        # entirely of them is boilerplate whatever its score says.
        if words[0] in stop_words or words[-1] in stop_words:
            return False
        if all(word in stop_words for word in words):
            return False
        if any(word in PHRASE_BREAK_WORDS for word in words):
            return False
        # A bare figure is never a keyword, and a phrase built around one
        # ("en az 3 yil") describes a quantity rather than a domain.
        if any(_NUMERIC_RE.match(word) for word in words):
            return False
        return not all(len(word) < 2 for word in words)

    def _stop_words(self, language: Language) -> frozenset[str]:
        return _STOP_WORDS_BY_LANGUAGE.get(language, _STOP_WORDS_BY_LANGUAGE[Language.UNKNOWN])


def _is_subphrase(candidate: tuple[str, ...], container: tuple[str, ...]) -> bool:
    """True when ``candidate`` is a contiguous, strictly shorter slice of ``container``."""
    span = len(candidate)
    if span >= len(container):
        return False
    return any(
        container[index : index + span] == candidate for index in range(len(container) - span + 1)
    )
