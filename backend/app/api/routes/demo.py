"""Endpoints for the built-in synthetic demo scenarios.

A demo run is not a special case of the pipeline: this module builds the same
``ValidatedUpload`` a real upload produces, calls the same service and returns
the same ``202`` envelope. Nothing here is pre-computed, so the demo numbers
move whenever the scoring code moves — which is the only reason a demo is
worth shipping.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, status
from fastapi import Path as PathParam

from app.api.dependencies import (
    AnalysisServiceDep,
    DemoServiceDep,
    SettingsDep,
    build_created_response,
    error_responses,
)
from app.schemas.analysis import AnalysisCreatedResponse, AnalysisOptions
from app.schemas.demo import DemoScenarioList

router = APIRouter(prefix="/demo-scenarios", tags=["Demo"])

#: Scenario identifiers are slugs declared in ``app/data/demo_scenarios.json``.
DemoScenarioIdPath = Annotated[
    str,
    PathParam(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9-]+$",
        description="Demo senaryo kimliği (örn. `strong-python-backend`).",
    ),
]


@router.get(
    "",
    response_model=DemoScenarioList,
    summary="Demo senaryolarını listele",
    description=(
        "Kendi CV'sini yüklemek istemeyen bir kullanıcı için hazırlanmış, "
        "tamamen kurgusal üç CV / ilan çiftinin metadata'sını döner. "
        "Metinlerde gerçek kişisel veri yoktur; sonuçlar önceden hesaplanmış "
        "değildir."
    ),
    responses=error_responses(503),
)
async def list_demo_scenarios(demo_service: DemoServiceDep) -> DemoScenarioList:
    """Return the shipped scenario catalogue in declaration order."""
    return DemoScenarioList(scenarios=demo_service.list_scenarios())


@router.post(
    "/{scenario_id}/analyses",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AnalysisCreatedResponse,
    summary="Demo senaryosunu çalıştır",
    description=(
        "Seçilen senaryoyu gerçek yüklemelerle **aynı** boru hattından "
        "geçirir ve `POST /analyses` ile birebir aynı yanıtı döner. "
        "Sonuç önceden hesaplanmış değildir; skorlama değişirse demo çıktısı "
        "da değişir."
    ),
    responses=error_responses(404, 422, 503),
)
async def create_demo_analysis(
    scenario_id: DemoScenarioIdPath,
    background_tasks: BackgroundTasks,
    demo_service: DemoServiceDep,
    service: AnalysisServiceDep,
    settings: SettingsDep,
) -> AnalysisCreatedResponse:
    """Queue an analysis of one scenario's CV against its posting."""
    scenario_data = demo_service.get_scenario(scenario_id)
    cv_upload = demo_service.build_cv_upload(scenario_data)
    options = AnalysisOptions()

    record = await service.create_analysis(
        cv_upload=cv_upload,
        job_upload=None,
        job_text=scenario_data.job_text,
        options=options,
        demo_scenario_id=scenario_data.scenario.id,
    )
    background_tasks.add_task(
        service.run_pipeline,
        record.analysis_id,
        cv_upload=cv_upload,
        job_upload=None,
        job_text=scenario_data.job_text,
        options=options,
    )
    return build_created_response(record, settings)
