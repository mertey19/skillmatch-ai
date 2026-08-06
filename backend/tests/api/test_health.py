"""Liveness and readiness must answer honestly about the active backend."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.api.routes.health import DEGRADED_STATUS, READY_STATUS
from app.core.config import Settings
from app.domain.enums import EmbeddingBackendKind
from app.nlp.model_manager import get_model_manager
from app.nlp.taxonomy import SkillTaxonomy
from app.schemas.common import HealthResponse, ReadinessResponse
from tests.fixtures.api_helpers import API_PREFIX, create_analysis


def _readiness(client: TestClient) -> ReadinessResponse:
    response = client.get(f"{API_PREFIX}/readiness")
    assert response.status_code == 200, response.text
    return ReadinessResponse.model_validate(response.json())


def test_health_reports_the_running_application(client: TestClient, settings: Settings) -> None:
    response = client.get(f"{API_PREFIX}/health")

    assert response.status_code == 200
    payload = HealthResponse.model_validate(response.json())
    assert payload.status == "ok"
    assert payload.app_name == settings.app_name
    assert payload.version == settings.app_version
    assert payload.environment == settings.app_env
    assert set(response.json()) == {"status", "app_name", "version", "environment"}


def test_health_answers_without_touching_a_heavy_resource(client: TestClient) -> None:
    """It must answer identically whether or not the model has loaded yet."""
    first = client.get(f"{API_PREFIX}/health")
    get_model_manager().warmup()
    second = client.get(f"{API_PREFIX}/health")

    assert first.json() == second.json()
    assert first.headers["cache-control"] == "no-store"


def test_readiness_describes_the_engine_that_would_answer_now(
    client: TestClient, taxonomy: SkillTaxonomy
) -> None:
    payload = _readiness(client)

    assert payload.status in {READY_STATUS, DEGRADED_STATUS}
    assert payload.taxonomy_skills == len(taxonomy)
    assert payload.taxonomy_skills > 0
    assert payload.active_analyses == 0
    assert payload.model_name
    assert set(ReadinessResponse.model_fields) == {
        "status",
        "embedding_backend",
        "model_name",
        "model_loaded",
        "taxonomy_skills",
        "active_analyses",
        "detail",
    }


def test_readiness_reports_the_lexical_fallback_as_degraded(client: TestClient) -> None:
    # The warm-up normally runs on a background thread; force it so the reported
    # backend is the loaded one rather than "not_loaded" at an arbitrary moment.
    get_model_manager().warmup()

    payload = _readiness(client)

    # The whole suite runs with ENABLE_TRANSFORMER_EMBEDDINGS=false.
    assert payload.embedding_backend == EmbeddingBackendKind.LEXICAL_TFIDF.value
    assert payload.model_loaded is True
    assert payload.status == DEGRADED_STATUS
    assert payload.detail is not None
    assert "ENABLE_TRANSFORMER_EMBEDDINGS=false" in payload.detail


def test_readiness_counts_the_analyses_currently_held(
    client: TestClient,
    make_pdf_bytes: Callable[..., bytes],
    turkish_cv_text: str,
    turkish_job_text: str,
) -> None:
    before = _readiness(client).active_analyses

    created = create_analysis(
        client,
        cv_bytes=make_pdf_bytes(turkish_cv_text, 2),
        job_text=turkish_job_text,
    )

    assert created.status_code == 202
    assert _readiness(client).active_analyses == before + 1
