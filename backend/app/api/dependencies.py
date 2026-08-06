"""Composition root and shared request/response plumbing of the HTTP layer.

The route modules deliberately construct nothing. Everything they need is
resolved here, which keeps two properties true at once: a route stays a thin
translation between HTTP and the domain, and a test can swap a collaborator by
overriding a single dependency instead of monkey-patching an import.

The collaborators are process-wide singletons because they hold state that must
be shared: the repository *is* the analysis store, and rebuilding the analysis
service per request would rebuild its concurrency semaphore and every parser it
owns. They are created under one re-entrant lock so two concurrent first
requests cannot end up looking at two different stores.
"""

from __future__ import annotations

import threading
from typing import Annotated, Any

from fastapi import Depends
from fastapi import Path as PathParam

from app.core.config import Settings, get_settings
from app.core.exceptions import AnalysisFailedError, AnalysisNotReadyError
from app.domain.enums import AnalysisStage, progress_ratio
from app.domain.services.analysis_service import AnalysisService
from app.domain.services.demo_service import DemoService
from app.nlp.model_manager import ModelManager, get_model_manager
from app.nlp.taxonomy import SkillTaxonomy, get_taxonomy
from app.privacy.file_validator import FileValidator
from app.repositories.in_memory_analysis_repository import (
    AnalysisRecord,
    AnalysisRepository,
    InMemoryAnalysisRepository,
)
from app.schemas.analysis import (
    STAGE_LABELS,
    AnalysisCreatedResponse,
    AnalysisResult,
    AnalysisStatusResponse,
)
from app.schemas.common import ErrorResponse

__all__ = [
    "AnalysisIdPath",
    "AnalysisServiceDep",
    "DemoServiceDep",
    "FileValidatorDep",
    "ModelManagerDep",
    "RepositoryDep",
    "SettingsDep",
    "TaxonomyDep",
    "build_created_response",
    "build_status_response",
    "error_responses",
    "get_analysis_service",
    "get_demo_service",
    "get_file_validator",
    "get_repository",
    "load_completed_result",
    "reset_dependencies",
]

_singleton_lock = threading.RLock()
_repository: AnalysisRepository | None = None
_analysis_service: AnalysisService | None = None
_demo_service: DemoService | None = None
_file_validator: FileValidator | None = None


# --------------------------------------------------------------- singletons
def get_repository() -> AnalysisRepository:
    """Return the process-wide analysis store."""
    global _repository
    with _singleton_lock:
        if _repository is None:
            _repository = InMemoryAnalysisRepository()
        return _repository


def get_analysis_service() -> AnalysisService:
    """Return the pipeline orchestrator bound to the shared store."""
    global _analysis_service
    with _singleton_lock:
        if _analysis_service is None:
            _analysis_service = AnalysisService(repository=get_repository())
        return _analysis_service


def get_demo_service() -> DemoService:
    """Return the demo catalogue service.

    Building it parses and PII-checks the shipped scenario file, so it happens
    once rather than on every demo request.
    """
    global _demo_service
    with _singleton_lock:
        if _demo_service is None:
            _demo_service = DemoService()
        return _demo_service


def get_file_validator() -> FileValidator:
    """Return the upload gatekeeper used by the multipart endpoint."""
    global _file_validator
    with _singleton_lock:
        if _file_validator is None:
            _file_validator = FileValidator()
        return _file_validator


def reset_dependencies() -> None:
    """Drop every singleton. Only used by tests between isolated cases."""
    global _repository, _analysis_service, _demo_service, _file_validator
    with _singleton_lock:
        _repository = None
        _analysis_service = None
        _demo_service = None
        _file_validator = None


SettingsDep = Annotated[Settings, Depends(get_settings)]
RepositoryDep = Annotated[AnalysisRepository, Depends(get_repository)]
AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
DemoServiceDep = Annotated[DemoService, Depends(get_demo_service)]
FileValidatorDep = Annotated[FileValidator, Depends(get_file_validator)]
ModelManagerDep = Annotated[ModelManager, Depends(get_model_manager)]
TaxonomyDep = Annotated[SkillTaxonomy, Depends(get_taxonomy)]

#: Identifiers are opaque uuid4 hex strings; anything else never reaches the
#: store, the log line or a report file name.
AnalysisIdPath = Annotated[
    str,
    PathParam(
        min_length=8,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Analiz kimliği (POST /analyses yanıtındaki `analysis_id`).",
    ),
]


# ------------------------------------------------------------- translation
def build_created_response(record: AnalysisRecord, settings: Settings) -> AnalysisCreatedResponse:
    """Describe a freshly queued analysis and where to follow it.

    The URLs are absolute paths built from the configured prefix so the client
    never has to know how the API is mounted.
    """
    base = f"{settings.api_v1_prefix.rstrip('/')}/analyses/{record.analysis_id}"
    return AnalysisCreatedResponse(
        analysis_id=record.analysis_id,
        stage=record.stage,
        status_url=f"{base}/status",
        result_url=base,
        expires_at=record.expires_at,
    )


def build_status_response(record: AnalysisRecord) -> AnalysisStatusResponse:
    """Project a stored record onto the lightweight polling response."""
    label_tr, label_en = STAGE_LABELS[record.stage]
    return AnalysisStatusResponse(
        analysis_id=record.analysis_id,
        stage=record.stage,
        progress=progress_ratio(record.stage),
        stage_label_tr=label_tr,
        stage_label_en=label_en,
        started_at=record.created_at,
        updated_at=record.updated_at,
        expires_at=record.expires_at,
        error=record.error,
    )


def load_completed_result(repository: AnalysisRepository, analysis_id: str) -> AnalysisResult:
    """Return a finished result or raise the error the caller should see.

    Both the result endpoint and the two report endpoints need exactly this
    three-way decision, and it is the only place where a stored failure is
    turned back into an HTTP error, so it lives here instead of being repeated.
    """
    record = repository.get(analysis_id)
    if record.stage is AnalysisStage.FAILED:
        raise _failure_error(record)
    if record.result is None:
        raise AnalysisNotReadyError(
            details={
                "stage": record.stage.value,
                "progress": progress_ratio(record.stage),
            }
        )
    return record.result


def _failure_error(record: AnalysisRecord) -> AnalysisFailedError:
    """Rebuild the user-facing error a failed run recorded.

    The stored detail already went through the service's leak guard, so its
    Turkish message is safe to repeat; the original code travels in ``details``
    so the client can still branch on the real cause.
    """
    detail = record.error
    if detail is None:
        return AnalysisFailedError(details={"stage": AnalysisStage.FAILED.value})
    return AnalysisFailedError(
        detail.message,
        details={"stage": AnalysisStage.FAILED.value, "cause_code": detail.code},
    )


# ----------------------------------------------------------------- OpenAPI
#: Turkish descriptions of the error responses documented in ``docs/api.md``.
_ERROR_DESCRIPTIONS: dict[int, str] = {
    400: "İstek ya da yüklenen belge geçersiz.",
    404: "Kayıt bulunamadı veya süresi dolmuş.",
    409: "Analiz henüz tamamlanmadı.",
    413: "Dosya boyutu izin verilen sınırın üzerinde.",
    415: "Dosya biçimi desteklenmiyor.",
    422: "Alan doğrulaması başarısız oldu ya da analiz başarısız sonuçlandı.",
    500: "Beklenmeyen sunucu hatası.",
    503: "Servis geçici olarak kullanılamıyor.",
    504: "Analiz zaman aşımına uğradı.",
}


def error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    """Document the shared error envelope for the given status codes."""
    return {
        code: {"model": ErrorResponse, "description": _ERROR_DESCRIPTIONS[code]}
        for code in status_codes
    }
