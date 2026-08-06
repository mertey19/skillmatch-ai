"""Cosine-similarity helpers on top of the active embedding backend.

The service owns a small, analysis-scoped cache: the same sentence often gets
compared against several targets, and re-encoding it is pure waste. The cache
is deliberately *not* global — it holds document-derived text, so it must die
with the analysis.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.core.config import get_settings
from app.nlp.model_manager import EmbeddingBackend, FloatArray, get_model_manager
from app.nlp.text_preprocessor import truncate_for_embedding

MAX_CACHE_ENTRIES = 512


@dataclass(frozen=True, slots=True)
class BestMatch:
    """The strongest candidate for a query plus its score."""

    index: int
    score: float
    text: str


class EmbeddingService:
    """Encodes text and answers similarity questions.

    Instantiate one per analysis:

        service = EmbeddingService()
        score = service.similarity(cv_summary, job_description)
    """

    def __init__(self, backend: EmbeddingBackend | None = None) -> None:
        self._backend = backend or get_model_manager().get_backend()
        self._settings = get_settings()
        self._cache: dict[str, FloatArray] = {}

    # ------------------------------------------------------------ metadata
    @property
    def backend(self) -> EmbeddingBackend:
        return self._backend

    @property
    def calibration_floor(self) -> float:
        return self._backend.calibration_floor

    @property
    def calibration_ceiling(self) -> float:
        return self._backend.calibration_ceiling

    # -------------------------------------------------------------- encode
    def _prepare(self, text: str) -> str:
        return truncate_for_embedding(text.strip(), self._settings.max_embedding_chars)

    def encode(self, texts: list[str]) -> FloatArray:
        """Encode ``texts`` (cache-aware) into unit-length row vectors."""
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)

        prepared = [self._prepare(text) for text in texts]
        missing = [text for text in dict.fromkeys(prepared) if text not in self._cache]
        if missing:
            vectors = self._backend.encode(missing)
            for text, vector in zip(missing, vectors, strict=True):
                if len(self._cache) < MAX_CACHE_ENTRIES:
                    self._cache[text] = vector
                else:  # cache full: still return the value, just do not store it
                    self._cache.setdefault(text, vector)
        return np.vstack([self._cache[text] for text in prepared]).astype(np.float32)

    def clear_cache(self) -> None:
        """Drop every cached vector. Called when an analysis finishes."""
        self._cache.clear()

    # ---------------------------------------------------------- similarity
    def similarity(self, left: str, right: str) -> float:
        """Cosine similarity between two texts; ``0.0`` if either is empty."""
        if not left.strip() or not right.strip():
            return 0.0
        vectors = self.encode([left, right])
        return float(np.dot(vectors[0], vectors[1]))

    def similarity_matrix(self, left: list[str], right: list[str]) -> NDArray[np.float32]:
        """``(len(left), len(right))`` matrix of pairwise cosine similarities."""
        left_texts = [text for text in left if text.strip()]
        right_texts = [text for text in right if text.strip()]
        if not left_texts or not right_texts:
            return np.zeros((len(left_texts), len(right_texts)), dtype=np.float32)
        left_vectors = self.encode(left_texts)
        right_vectors = self.encode(right_texts)
        return np.asarray(left_vectors @ right_vectors.T, dtype=np.float32)

    def best_match(self, query: str, candidates: list[str]) -> BestMatch | None:
        """Return the highest-scoring candidate for ``query``."""
        usable = [text for text in candidates if text.strip()]
        if not query.strip() or not usable:
            return None
        matrix = self.similarity_matrix([query], usable)
        if matrix.size == 0:
            return None
        index = int(np.argmax(matrix[0]))
        return BestMatch(index=index, score=float(matrix[0][index]), text=usable[index])

    def mean_best_similarity(self, queries: list[str], candidates: list[str]) -> float | None:
        """Average of each query's best candidate score.

        This is the aggregation used for "experience bullets vs job
        responsibilities": every bullet is judged against its closest
        responsibility, then averaged, so one very long block cannot dominate.
        """
        matrix = self.similarity_matrix(queries, candidates)
        if matrix.size == 0:
            return None
        return float(np.mean(np.max(matrix, axis=1)))

    # --------------------------------------------------------- calibration
    def calibrate(self, raw_similarity: float) -> float:
        """Map a raw cosine value onto a 0..1 calibrated score.

        See ``docs/scoring.md`` §2.3 — raw cosine is never used directly
        because even unrelated technical texts share a substantial baseline.
        """
        floor = self.calibration_floor
        ceiling = self.calibration_ceiling
        if ceiling <= floor:
            return 0.0
        scaled = (raw_similarity - floor) / (ceiling - floor)
        return float(min(1.0, max(0.0, scaled)))

    def calibrated_score(self, raw_similarity: float) -> float:
        """Calibrated similarity expressed on the 0..100 scale."""
        return round(self.calibrate(raw_similarity) * 100.0, 2)
