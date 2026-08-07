"""Application configuration loaded from the environment.

Every tunable knob of the matching engine lives here so that scoring weights
and thresholds are never scattered across the codebase. The weights are
validated at import time: an application whose weights do not sum to 1.0 will
refuse to start instead of silently producing skewed scores.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field, field_validator, model_validator
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict
from pydantic_settings.sources import DotEnvSettingsSource, EnvSettingsSource

from app.domain.enums import ScoreComponent

BACKEND_ROOT = Path(__file__).resolve().parents[2]
APP_ROOT = BACKEND_ROOT / "app"
DATA_DIR = APP_ROOT / "data"

#: Default weights of the seven sub-scores. Documented in docs/scoring.md.
DEFAULT_MATCHING_WEIGHTS: dict[str, float] = {
    ScoreComponent.SEMANTIC_SIMILARITY: 0.25,
    ScoreComponent.REQUIRED_SKILLS: 0.25,
    ScoreComponent.PREFERRED_SKILLS: 0.10,
    ScoreComponent.EXPERIENCE: 0.15,
    ScoreComponent.EDUCATION: 0.08,
    ScoreComponent.KEYWORD_COVERAGE: 0.07,
    ScoreComponent.PROJECT_RELEVANCE: 0.10,
}


def _split_csv(value: object) -> object:
    """Accept either ``A,B`` or a JSON array for list-valued settings.

    Both forms have to work: docker-compose and shell exports naturally produce
    the comma form, while existing deployments and pydantic's own documentation
    use the JSON form.
    """
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        return []
    if stripped.startswith("["):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError as error:
            raise ValueError(f"Value looks like a JSON array but is invalid: {error}") from error
    return [item.strip() for item in stripped.split(",") if item.strip()]


CsvList = Annotated[list[str], BeforeValidator(_split_csv)]

#: Fields that accept a plain comma-separated environment value.
CSV_FIELDS = frozenset({"cors_origins", "trusted_hosts"})


class CsvAwareEnvSource(EnvSettingsSource):
    """Env source that hands CSV fields to the validator as a raw string.

    pydantic-settings JSON-decodes any "complex" field (here ``list[str]``)
    *before* validators run, so ``CORS_ORIGINS=http://localhost:8080`` used to
    raise ``SettingsError`` long before :func:`_split_csv` could see it — which
    meant the application could not start under its own docker-compose file.
    Marking these fields as non-complex lets the ``BeforeValidator`` do the
    splitting, while a JSON list value still works because ``_split_csv``
    passes anything starting with ``[`` straight through.
    """

    def prepare_field_value(
        self, field_name: str, field: FieldInfo, value: Any, value_is_complex: bool
    ) -> Any:
        if field_name in CSV_FIELDS:
            # Return the raw string untouched: the base implementation decides
            # on its own that a list field is "complex" and JSON-decodes it,
            # so the `value_is_complex` flag alone is not enough to opt out.
            return value
        return super().prepare_field_value(field_name, field, value, value_is_complex)


class CsvAwareDotEnvSource(DotEnvSettingsSource):
    """Same exemption for values coming from a ``.env`` file."""

    def prepare_field_value(
        self, field_name: str, field: FieldInfo, value: Any, value_is_complex: bool
    ) -> Any:
        if field_name in CSV_FIELDS:
            # Return the raw string untouched: the base implementation decides
            # on its own that a list field is "complex" and JSON-decodes it,
            # so the `value_is_complex` flag alone is not enough to opt out.
            return value
        return super().prepare_field_value(field_name, field, value, value_is_complex)


class Settings(BaseSettings):
    """Typed application settings.

    Values come from environment variables (see ``backend/.env.example``).
    Nothing secret is ever defaulted to a real credential.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        protected_namespaces=(),
    )

    # ---------------------------------------------------------------- app
    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "SkillMatch AI"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = False

    # ------------------------------------------------------------- server
    cors_origins: CsvList = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    trusted_hosts: CsvList = Field(default_factory=lambda: ["*"])

    # -------------------------------------------------------------- files
    max_cv_file_size_mb: float = Field(default=10.0, gt=0, le=64)
    max_job_file_size_mb: float = Field(default=5.0, gt=0, le=64)
    max_job_text_chars: int = Field(default=40_000, gt=0)
    min_extracted_chars: int = Field(default=120, gt=0)
    #: Below this ratio of characters-per-page a PDF is treated as scanned.
    scanned_pdf_chars_per_page: int = Field(default=90, ge=0)

    # ----------------------------------------------------------- analyses
    analysis_ttl_minutes: int = Field(default=30, gt=0)
    max_stored_analyses: int = Field(default=200, gt=0)
    analysis_timeout_seconds: int = Field(default=300, gt=0)
    max_concurrent_analyses: int = Field(default=2, gt=0)

    # ---------------------------------------------------------------- nlp
    model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    #: When false the heavyweight transformer is never loaded and the
    #: deterministic lexical backend is used instead (used by CI and tests).
    enable_transformer_embeddings: bool = True
    model_cache_dir: str | None = None
    model_load_timeout_seconds: int = Field(default=180, gt=0)
    embedding_batch_size: int = Field(default=16, gt=0)
    max_embedding_chars: int = Field(default=1_200, gt=0)

    # ------------------------------------------------------------ scoring
    skill_match_threshold: float = Field(default=0.72, ge=0.0, le=1.0)
    semantic_match_threshold: float = Field(default=0.60, ge=0.0, le=1.0)
    fuzzy_match_threshold: float = Field(default=0.86, ge=0.0, le=1.0)
    partial_match_threshold: float = Field(default=0.55, ge=0.0, le=1.0)
    #: Raw cosine similarity is calibrated with these anchors before it is
    #: turned into a 0..100 score (see docs/scoring.md).
    semantic_floor: float = Field(default=0.15, ge=-1.0, le=1.0)
    semantic_ceiling: float = Field(default=0.78, ge=0.0, le=1.0)
    matching_weights: dict[str, float] = Field(
        default_factory=lambda: dict(DEFAULT_MATCHING_WEIGHTS)
    )

    # ------------------------------------------------------------ privacy
    redact_pii_in_reports: bool = True
    temp_dir: str | None = None

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,  # noqa: ARG003 - replaced below
        dotenv_settings: PydanticBaseSettingsSource,  # noqa: ARG003 - replaced below
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Swap in the sources that leave CSV fields undecoded.

        ``env_settings`` and ``dotenv_settings`` are deliberately discarded:
        the CSV-aware subclasses take their place.
        """
        return (
            init_settings,
            CsvAwareEnvSource(settings_cls),
            CsvAwareDotEnvSource(settings_cls),
            file_secret_settings,
        )

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_cors(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("Wildcard CORS origin is not allowed; list explicit origins instead.")
        return value

    @field_validator("matching_weights")
    @classmethod
    def _validate_weight_keys(cls, value: dict[str, float]) -> dict[str, float]:
        expected = {component.value for component in ScoreComponent}
        received = set(value)
        if received != expected:
            missing = sorted(expected - received)
            unknown = sorted(received - expected)
            raise ValueError(
                f"matching_weights key mismatch (missing={missing}, unknown={unknown})"
            )
        negative = sorted(key for key, weight in value.items() if weight < 0)
        if negative:
            raise ValueError(f"matching_weights must be non-negative: {negative}")
        return value

    @model_validator(mode="after")
    def _validate_weight_sum(self) -> Settings:
        total = sum(self.matching_weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                f"matching_weights must sum to 1.0 (got {total:.6f}). "
                "Fix MATCHING_WEIGHTS before starting the application."
            )
        if self.semantic_ceiling <= self.semantic_floor:
            raise ValueError("semantic_ceiling must be greater than semantic_floor")
        return self

    @property
    def max_cv_file_bytes(self) -> int:
        return int(self.max_cv_file_size_mb * 1024 * 1024)

    @property
    def max_job_file_bytes(self) -> int:
        return int(self.max_job_file_size_mb * 1024 * 1024)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def weight_of(self, component: ScoreComponent) -> float:
        return self.matching_weights[component.value]


@functools.lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear the settings cache. Only used by tests."""
    get_settings.cache_clear()
