"""Cross-cutting enumerations shared by every layer of the domain."""

from __future__ import annotations

from enum import StrEnum


class Language(StrEnum):
    """Detected natural language of a document."""

    TR = "tr"
    EN = "en"
    UNKNOWN = "unknown"


class LanguagePreference(StrEnum):
    """User supplied hint about which language the pipeline should assume."""

    AUTO = "auto"
    TR = "tr"
    EN = "en"


class DocumentFormat(StrEnum):
    """Supported upload container formats."""

    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"


class ConfidenceLevel(StrEnum):
    """Coarse confidence bucket exposed to the UI."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @classmethod
    def from_score(cls, value: float) -> ConfidenceLevel:
        """Map a 0..1 confidence value onto a bucket."""
        if value >= 0.75:
            return cls.HIGH
        if value >= 0.5:
            return cls.MEDIUM
        return cls.LOW


class EmbeddingBackendKind(StrEnum):
    """Which embedding implementation produced a similarity value."""

    SENTENCE_TRANSFORMERS = "sentence_transformers"
    TRANSFORMERS_MEAN_POOLING = "transformers_mean_pooling"
    LEXICAL_TFIDF = "lexical_tfidf"
