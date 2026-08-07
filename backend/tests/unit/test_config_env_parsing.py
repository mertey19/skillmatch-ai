"""Regression tests for how ``Settings`` reads list-valued environment variables.

These exist because of a real production failure: pydantic-settings
JSON-decodes any "complex" field before validators run, so the perfectly
ordinary ``CORS_ORIGINS=http://localhost:8080`` that ``docker-compose.yml``
sets made the application refuse to boot. Every unit test passed at the time —
none of them set the variable. CI caught it only when the Docker image was
actually started.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_defaults_are_used_when_nothing_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("TRUSTED_HOSTS", raising=False)

    settings = Settings()

    assert settings.cors_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]
    assert settings.trusted_hosts == ["*"]


def test_comma_separated_origins_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    """The exact form ``docker-compose.yml`` uses."""
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080")

    assert Settings().cors_origins == ["http://localhost:8080", "http://127.0.0.1:8080"]


def test_single_origin_without_commas_parses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://skillmatch.example")

    assert Settings().cors_origins == ["https://skillmatch.example"]


def test_surrounding_whitespace_is_trimmed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "  http://a.example ,  http://b.example  ")

    assert Settings().cors_origins == ["http://a.example", "http://b.example"]


def test_json_array_still_parses(monkeypatch: pytest.MonkeyPatch) -> None:
    """The documented pydantic form must keep working for existing deployments."""
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.example", "http://b.example"]')

    assert Settings().cors_origins == ["http://a.example", "http://b.example"]


def test_malformed_json_array_is_reported_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.example",')

    with pytest.raises(ValidationError, match="JSON array"):
        Settings()


def test_empty_value_yields_an_empty_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "")

    assert Settings().cors_origins == []


def test_trusted_hosts_accepts_the_wildcard(monkeypatch: pytest.MonkeyPatch) -> None:
    """``TRUSTED_HOSTS`` may be ``*``; only CORS forbids it."""
    monkeypatch.setenv("TRUSTED_HOSTS", "*")

    assert Settings().trusted_hosts == ["*"]


def test_trusted_hosts_comma_form_parses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_HOSTS", "skillmatch.example,www.skillmatch.example")

    assert Settings().trusted_hosts == ["skillmatch.example", "www.skillmatch.example"]


def test_wildcard_cors_is_still_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """The security guarantee must survive the parsing change."""
    monkeypatch.setenv("CORS_ORIGINS", "*")

    with pytest.raises(ValidationError, match="Wildcard CORS"):
        Settings()


def test_wildcard_cors_inside_a_list_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8080,*")

    with pytest.raises(ValidationError, match="Wildcard CORS"):
        Settings()


def test_dict_fields_are_still_json_decoded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the CSV fields opt out of JSON decoding; weights must not."""
    monkeypatch.setenv(
        "MATCHING_WEIGHTS",
        '{"semantic_similarity": 0.30, "required_skills": 0.25, "preferred_skills": 0.10,'
        ' "experience": 0.12, "education": 0.08, "keyword_coverage": 0.05,'
        ' "project_relevance": 0.10}',
    )

    settings = Settings()

    assert settings.matching_weights["semantic_similarity"] == pytest.approx(0.30)
    assert sum(settings.matching_weights.values()) == pytest.approx(1.0)


def test_weights_that_do_not_sum_to_one_refuse_to_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "MATCHING_WEIGHTS",
        '{"semantic_similarity": 0.50, "required_skills": 0.25, "preferred_skills": 0.10,'
        ' "experience": 0.15, "education": 0.08, "keyword_coverage": 0.07,'
        ' "project_relevance": 0.10}',
    )

    with pytest.raises(ValidationError, match=r"must sum to 1\.0"):
        Settings()


def test_docker_compose_environment_boots(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every variable docker-compose.yml sets, applied together.

    If this test fails, `docker compose up` is broken — which is exactly the
    failure mode that shipped before these tests existed.
    """
    compose_env = {
        "APP_ENV": "production",
        "LOG_LEVEL": "INFO",
        "LOG_JSON": "true",
        "API_V1_PREFIX": "/api/v1",
        "CORS_ORIGINS": "http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173",
        "TRUSTED_HOSTS": "*",
        "ENABLE_TRANSFORMER_EMBEDDINGS": "true",
        "MODEL_NAME": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "MODEL_CACHE_DIR": "/home/appuser/.cache/huggingface",
        "ANALYSIS_TTL_MINUTES": "30",
        "MAX_CONCURRENT_ANALYSES": "2",
    }
    for key, value in compose_env.items():
        monkeypatch.setenv(key, value)

    settings = Settings()

    assert settings.app_env == "production"
    assert settings.log_json is True
    assert len(settings.cors_origins) == 3
    assert settings.trusted_hosts == ["*"]
    assert settings.analysis_ttl_minutes == 30
    assert settings.max_concurrent_analyses == 2
