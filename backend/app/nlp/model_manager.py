"""Embedding backends and the process-wide model manager.

Three interchangeable backends sit behind one protocol. The manager picks the
best available one **once per process** and records why, so the API can tell
the user honestly whether they are getting transformer-quality semantics or
the deterministic lexical fallback.
"""

from __future__ import annotations

import threading
import time
from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import EmbeddingBackendKind

logger = get_logger(__name__)

FloatArray = NDArray[np.float32]


@runtime_checkable
class EmbeddingBackend(Protocol):
    """Anything that can turn texts into L2-normalised vectors."""

    kind: EmbeddingBackendKind
    model_name: str
    dimension: int | None
    #: Cosine values below/above these anchors are treated as "no signal" /
    #: "as similar as it realistically gets" when calibrating a 0..100 score.
    calibration_floor: float
    calibration_ceiling: float

    def encode(self, texts: list[str]) -> FloatArray:
        """Return an ``(n, d)`` array of unit-length row vectors."""
        ...


def _l2_normalize(matrix: FloatArray) -> FloatArray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0.0] = 1.0
    normalized: FloatArray = (matrix / norms).astype(np.float32)
    return normalized


class LexicalEmbeddingBackend:
    """Deterministic, offline, corpus-independent lexical embeddings.

    Uses hashed character n-grams (robust to Turkish morphology and typos)
    concatenated with hashed word unigrams/bigrams. Because hashing is
    stateless, vectors produced in different calls live in the same space and
    can be cached and compared safely — unlike a fitted TF-IDF vectoriser.
    """

    kind = EmbeddingBackendKind.LEXICAL_TFIDF
    model_name = "hashing-char3-5+word1-2"
    #: Character n-gram cosine has a much higher baseline than a transformer,
    #: so it needs its own calibration anchors.
    calibration_floor = 0.30
    calibration_ceiling = 0.82

    # Kept modest on purpose: these vectors are densified for cosine maths,
    # so the dimension directly drives memory use per analysis.
    _CHAR_FEATURES = 2**14
    _WORD_FEATURES = 2**13

    #: Character n-grams carry most of the signal for Turkish morphology; word
    #: n-grams keep multi-word technology names distinguishable.
    CHAR_WEIGHT = 0.65
    WORD_WEIGHT = 0.35

    def __init__(self) -> None:
        from sklearn.feature_extraction.text import HashingVectorizer

        self._char = HashingVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            n_features=self._CHAR_FEATURES,
            norm="l2",
            alternate_sign=False,
            lowercase=True,
        )
        self._word = HashingVectorizer(
            analyzer="word",
            ngram_range=(1, 2),
            n_features=self._WORD_FEATURES,
            norm="l2",
            alternate_sign=False,
            lowercase=True,
        )
        self.dimension: int | None = self._CHAR_FEATURES + self._WORD_FEATURES

    def encode(self, texts: list[str]) -> FloatArray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        safe = [text if text.strip() else " " for text in texts]
        char_part = np.asarray(self._char.transform(safe).todense(), dtype=np.float32)
        word_part = np.asarray(self._word.transform(safe).todense(), dtype=np.float32)
        # The explicit cast is not cosmetic: numpy's stubs widen
        # `float32_array * python_float` to float64, and the vectors must stay
        # float32 to satisfy the backend contract and keep memory predictable.
        dense: FloatArray = np.hstack(
            [char_part * self.CHAR_WEIGHT, word_part * self.WORD_WEIGHT]
        ).astype(np.float32)
        return _l2_normalize(dense)


class SentenceTransformerBackend:
    """Primary backend: ``sentence-transformers`` multilingual MiniLM."""

    kind = EmbeddingBackendKind.SENTENCE_TRANSFORMERS

    def __init__(self, model_name: str, cache_dir: str | None, batch_size: int) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._batch_size = batch_size
        self._model = SentenceTransformer(model_name, cache_folder=cache_dir, device="cpu")
        # sentence-transformers 5.x renamed the accessor; support both.
        getter = getattr(self._model, "get_embedding_dimension", None) or (
            self._model.get_sentence_embedding_dimension
        )
        self.dimension: int | None = int(getter() or 0)
        self.calibration_floor = get_settings().semantic_floor
        self.calibration_ceiling = get_settings().semantic_ceiling

    def encode(self, texts: list[str]) -> FloatArray:
        if not texts:
            return np.zeros((0, self.dimension or 1), dtype=np.float32)
        vectors = self._model.encode(
            texts,
            batch_size=self._batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


class TransformersMeanPoolingBackend:
    """Fallback backend using ``transformers`` directly.

    Mean pooling over the last hidden state with the attention mask, then L2
    normalisation — mathematically the same operation ``sentence-transformers``
    performs for MiniLM-style models, without the extra dependency.
    """

    kind = EmbeddingBackendKind.TRANSFORMERS_MEAN_POOLING

    def __init__(self, model_name: str, cache_dir: str | None, batch_size: int) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._torch = torch
        self.model_name = model_name
        self._batch_size = batch_size
        self._tokenizer = AutoTokenizer.from_pretrained(model_name, cache_dir=cache_dir)
        self._model = AutoModel.from_pretrained(model_name, cache_dir=cache_dir)
        self._model.eval()
        self.dimension: int | None = int(self._model.config.hidden_size)
        self.calibration_floor = get_settings().semantic_floor
        self.calibration_ceiling = get_settings().semantic_ceiling

    def encode(self, texts: list[str]) -> FloatArray:
        if not texts:
            return np.zeros((0, self.dimension or 1), dtype=np.float32)
        torch = self._torch
        outputs: list[FloatArray] = []
        with torch.no_grad():
            for start in range(0, len(texts), self._batch_size):
                batch = texts[start : start + self._batch_size]
                encoded = self._tokenizer(
                    batch,
                    padding=True,
                    truncation=True,
                    max_length=256,
                    return_tensors="pt",
                )
                hidden = self._model(**encoded).last_hidden_state
                mask = encoded["attention_mask"].unsqueeze(-1).to(hidden.dtype)
                summed = (hidden * mask).sum(dim=1)
                counts = mask.sum(dim=1).clamp(min=1e-9)
                outputs.append((summed / counts).cpu().numpy().astype(np.float32))
        return _l2_normalize(np.vstack(outputs))


class ModelManager:
    """Loads exactly one embedding backend per process, lazily and safely."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._lock = threading.Lock()
        self._backend: EmbeddingBackend | None = None
        self._degradation_reason: str | None = None
        self._load_seconds: float | None = None
        self._attempted = False

    # ------------------------------------------------------------- loading
    def get_backend(self) -> EmbeddingBackend:
        """Return the active backend, loading it on first use."""
        backend = self._backend
        if backend is not None:
            return backend
        with self._lock:
            if self._backend is None:
                self._backend = self._load()
            return self._backend

    def _load(self) -> EmbeddingBackend:
        self._attempted = True
        started = time.perf_counter()

        if not self._settings.enable_transformer_embeddings:
            self._degradation_reason = (
                "ENABLE_TRANSFORMER_EMBEDDINGS=false — sözlüksel yedek kullanılıyor."
            )
            logger.info(
                "embedding_backend_selected", extra={"backend": "lexical", "reason": "disabled"}
            )
            backend: EmbeddingBackend = LexicalEmbeddingBackend()
            self._load_seconds = time.perf_counter() - started
            return backend

        for loader, label in (
            (self._load_sentence_transformers, "sentence_transformers"),
            (self._load_transformers, "transformers_mean_pooling"),
        ):
            try:
                backend = loader()
            except Exception as error:  # noqa: BLE001 - fallback is the whole point
                logger.warning(
                    "embedding_backend_unavailable",
                    extra={"backend": label, "error_type": type(error).__name__},
                )
                self._degradation_reason = (
                    f"{label} yüklenemedi ({type(error).__name__}); yedek backend kullanıldı."
                )
                continue
            self._degradation_reason = None
            self._load_seconds = time.perf_counter() - started
            logger.info(
                "embedding_backend_selected",
                extra={"backend": label, "load_seconds": round(self._load_seconds, 2)},
            )
            return backend

        logger.warning("embedding_backend_fallback_lexical")
        fallback = LexicalEmbeddingBackend()
        self._load_seconds = time.perf_counter() - started
        return fallback

    def _load_sentence_transformers(self) -> EmbeddingBackend:
        return SentenceTransformerBackend(
            self._settings.model_name,
            self._settings.model_cache_dir,
            self._settings.embedding_batch_size,
        )

    def _load_transformers(self) -> EmbeddingBackend:
        return TransformersMeanPoolingBackend(
            self._settings.model_name,
            self._settings.model_cache_dir,
            self._settings.embedding_batch_size,
        )

    # -------------------------------------------------------------- status
    @property
    def is_loaded(self) -> bool:
        return self._backend is not None

    @property
    def is_degraded(self) -> bool:
        backend = self._backend
        if backend is None:
            return not self._settings.enable_transformer_embeddings
        return backend.kind is EmbeddingBackendKind.LEXICAL_TFIDF

    @property
    def degradation_reason(self) -> str | None:
        return self._degradation_reason

    @property
    def load_seconds(self) -> float | None:
        return self._load_seconds

    def warmup(self) -> None:
        """Load the backend and run one tiny encode so the first real request is fast."""
        backend = self.get_backend()
        backend.encode(["warmup"])

    def status(self) -> dict[str, object]:
        backend = self._backend
        return {
            "loaded": backend is not None,
            "attempted": self._attempted,
            "backend": (backend.kind.value if backend else "not_loaded"),
            "model_name": (backend.model_name if backend else self._settings.model_name),
            "dimension": (backend.dimension if backend else None),
            "degraded": self.is_degraded,
            "degradation_reason": self._degradation_reason,
            "load_seconds": self._load_seconds,
        }


_manager: ModelManager | None = None
_manager_lock = threading.Lock()


def get_model_manager() -> ModelManager:
    """Return the process-wide :class:`ModelManager`."""
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = ModelManager()
    return _manager


def reset_model_manager() -> None:
    """Drop the singleton. Only used by tests."""
    global _manager
    with _manager_lock:
        _manager = None
