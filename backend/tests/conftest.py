"""Shared fixtures for the whole backend test-suite.

The transformer backend is switched off **before** ``app.core.config`` is first
imported: ``get_settings`` is an ``lru_cache`` singleton, so a settings object
built from an environment that still allowed the transformer would keep the
whole session online and non-deterministic. Setting the variable at module
import time is what makes the ordering guarantee real; the autouse fixture then
re-asserts it and drops both caches so an out-of-order import cannot leak a
stale singleton into the session either.
"""

from __future__ import annotations

import os

# Must precede every ``app.*`` import in this file.
os.environ["ENABLE_TRANSFORMER_EMBEDDINGS"] = "false"

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import reset_dependencies
from app.core.config import Settings, get_settings, reset_settings_cache
from app.domain.services.analysis_service import AnalysisService
from app.main import create_app
from app.nlp.embedding_service import EmbeddingService
from app.nlp.model_manager import reset_model_manager
from app.nlp.taxonomy import SkillTaxonomy, get_taxonomy
from app.repositories.in_memory_analysis_repository import (
    InMemoryAnalysisRepository,
)
from tests.fixtures.documents import make_docx, make_pdf, make_scanned_pdf
from tests.fixtures.texts import (
    ENGLISH_CV_TEXT,
    ENGLISH_JOB_TEXT,
    TURKISH_CV_TEXT,
    TURKISH_JOB_TEXT,
)

MakePdf = Callable[..., bytes]
MakeScannedPdf = Callable[..., bytes]
MakeDocx = Callable[..., bytes]


@pytest.fixture(scope="session", autouse=True)
def _force_lexical_backend() -> Iterator[None]:
    """Pin the deterministic, offline embedding backend for the whole session."""
    os.environ["ENABLE_TRANSFORMER_EMBEDDINGS"] = "false"
    reset_settings_cache()
    reset_model_manager()
    assert get_settings().enable_transformer_embeddings is False
    yield
    reset_settings_cache()
    reset_model_manager()


@pytest.fixture
def settings() -> Settings:
    """The process-wide settings singleton (lexical backend forced)."""
    return get_settings()


@pytest.fixture(scope="session")
def taxonomy() -> SkillTaxonomy:
    """The shipped skill taxonomy; immutable, so one instance is enough."""
    return get_taxonomy()


@pytest.fixture
def embedding_service() -> Iterator[EmbeddingService]:
    """A fresh embedding service; its cache holds document text, so it is
    rebuilt per test and cleared afterwards."""
    service = EmbeddingService()
    yield service
    service.clear_cache()


# ------------------------------------------------------------ binary fixtures
@pytest.fixture
def make_pdf_bytes() -> MakePdf:
    return make_pdf


@pytest.fixture
def make_scanned_pdf_bytes() -> MakeScannedPdf:
    return make_scanned_pdf


@pytest.fixture
def make_docx_bytes() -> MakeDocx:
    return make_docx


#: The contract names these fixtures after the helpers themselves; both names
#: resolve to the same callable so either spelling works in a test signature.
@pytest.fixture(name="make_pdf")
def make_pdf_fixture() -> MakePdf:
    return make_pdf


@pytest.fixture(name="make_scanned_pdf")
def make_scanned_pdf_fixture() -> MakeScannedPdf:
    return make_scanned_pdf


@pytest.fixture(name="make_docx")
def make_docx_fixture() -> MakeDocx:
    return make_docx


# -------------------------------------------------------------- text fixtures
@pytest.fixture
def turkish_cv_text() -> str:
    return TURKISH_CV_TEXT


@pytest.fixture
def english_cv_text() -> str:
    return ENGLISH_CV_TEXT


@pytest.fixture
def turkish_job_text() -> str:
    return TURKISH_JOB_TEXT


@pytest.fixture
def english_job_text() -> str:
    return ENGLISH_JOB_TEXT


# ------------------------------------------------------------------- services
@pytest.fixture
def analysis_repository() -> InMemoryAnalysisRepository:
    return InMemoryAnalysisRepository()


@pytest.fixture
def analysis_service(analysis_repository: InMemoryAnalysisRepository) -> AnalysisService:
    """A fully wired service over a private, empty in-memory store."""
    return AnalysisService(repository=analysis_repository)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A ``TestClient`` over a freshly built app with clean singletons."""
    reset_dependencies()
    application = create_app()
    with TestClient(application) as test_client:
        yield test_client
    reset_dependencies()
