"""Liveness and readiness endpoints.

The two are separated on purpose: an orchestrator restarting the container
because a 400 MB model had not finished downloading yet would be a worse
outcome than serving a request with the lexical fallback. ``/health`` therefore
answers as long as the process is alive, and ``/readiness`` reports *how* the
engine would answer right now — including that it is running degraded.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import (
    ModelManagerDep,
    RepositoryDep,
    SettingsDep,
    TaxonomyDep,
    error_responses,
)
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter(tags=["Sistem"])

#: Reported by ``/readiness`` when the transformer backend is unavailable and
#: the deterministic lexical backend is answering instead.
DEGRADED_STATUS = "degraded"
READY_STATUS = "ready"


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Servis ayakta mı",
    description=(
        "Sürecin çalışıp çalışmadığını bildirir. Dil modeli henüz yüklenmemiş "
        "olsa bile `200` döner; bu uç nokta yalnızca canlılık kontrolü içindir "
        "ve hiçbir ağır kaynağa dokunmaz."
    ),
)
async def read_health(settings: SettingsDep) -> HealthResponse:
    """Answer while the process can serve requests at all."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get(
    "/readiness",
    response_model=ReadinessResponse,
    summary="Analiz alınabilir mi",
    description=(
        "Motorun şu anda hangi embedding backend'i ile çalıştığını, yetkinlik "
        "sözlüğünün büyüklüğünü ve bellekte tutulan analiz sayısını bildirir. "
        "Sözlüksel yedek backend devredeyse durum `degraded` olur ve `detail` "
        "alanında nedeni yazar — bu durumda da analiz kabul edilir, sonuç "
        "`is_degraded` işaretiyle döner."
    ),
    responses=error_responses(503),
)
async def read_readiness(
    model_manager: ModelManagerDep,
    repository: RepositoryDep,
    taxonomy: TaxonomyDep,
) -> ReadinessResponse:
    """Report the engine's current capability without loading anything."""
    status = model_manager.status()
    is_degraded = model_manager.is_degraded
    return ReadinessResponse(
        status=DEGRADED_STATUS if is_degraded else READY_STATUS,
        embedding_backend=str(status["backend"]),
        model_name=str(status["model_name"]),
        model_loaded=model_manager.is_loaded,
        taxonomy_skills=len(taxonomy),
        active_analyses=repository.active_count(),
        detail=model_manager.degradation_reason,
    )
