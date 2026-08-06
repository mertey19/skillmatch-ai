"""Downloadable JSON and PDF exports of a finished analysis.

Both endpoints rebuild the artefact from the stored result on every request
instead of caching it: a report is cheap next to the analysis that produced it,
and a cached copy would be one more place where a user's data outlives the
``DELETE`` they just issued.

Rendering a PDF is CPU-bound ReportLab work, so it is pushed onto a worker
thread; blocking the event loop would stall every other client's status poll.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Response

from app.api.dependencies import (
    AnalysisIdPath,
    RepositoryDep,
    SettingsDep,
    error_responses,
    load_completed_result,
)
from app.core.logging import get_logger
from app.reports.json_report import build_json_report
from app.reports.pdf_report import render_pdf_report
from app.schemas.reports import JsonReport

logger = get_logger(__name__)

router = APIRouter(prefix="/analyses/{analysis_id}/reports", tags=["Raporlar"])

#: How much of the opaque identifier ends up in the download file name.
SHORT_ID_LENGTH = 8
#: Stem of every exported file, mirrored by the frontend download helper.
REPORT_FILENAME_STEM = "cv-uyum-raporu"


@router.get(
    "/json",
    response_model=JsonReport,
    summary="JSON raporunu indir",
    description=(
        "Analiz çıktısını makine tarafından okunabilir bir rapor olarak "
        "döner. Rapor bir *sonuç* dışa aktarımıdır: ayrıştırılmış CV ve ilan "
        "yapıları ile ham belge metni bilinçli olarak dışarıda bırakılır. "
        "Yanıt `Content-Disposition` başlığıyla indirilebilir dosya olarak "
        "işaretlenir."
    ),
    responses=error_responses(404, 409, 422, 500),
)
async def download_json_report(
    analysis_id: AnalysisIdPath,
    repository: RepositoryDep,
    settings: SettingsDep,
    response: Response,
) -> JsonReport:
    """Return the analysis result repackaged as the JSON artefact."""
    result = load_completed_result(repository, analysis_id)
    report = build_json_report(result, settings=settings)
    response.headers["content-disposition"] = _content_disposition(analysis_id, "json")
    return report


@router.get(
    "/pdf",
    response_model=None,
    response_class=Response,
    summary="PDF raporunu indir",
    description=(
        "Aynı analiz çıktısını yazdırılabilir bir PDF olarak döner: skor "
        "kırılımı, eşleşen ve eksik yetkinlik tabloları, deneyim ve eğitim "
        "değerlendirmesi, önceliklendirilmiş öneriler, yöntem özeti ve "
        "gizlilik notu. Kişisel bilgiler varsayılan olarak maskelenmiştir."
    ),
    responses={
        200: {
            "description": "PDF raporu.",
            "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses(404, 409, 422, 500),
    },
)
async def download_pdf_report(
    analysis_id: AnalysisIdPath,
    repository: RepositoryDep,
    settings: SettingsDep,
) -> Response:
    """Render and return the printable report."""
    result = load_completed_result(repository, analysis_id)
    report = build_json_report(result, settings=settings)
    payload = await asyncio.to_thread(render_pdf_report, report, settings=settings)
    logger.info(
        "pdf_report_delivered",
        extra={"analysis_id": analysis_id, "size_bytes": len(payload)},
    )
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"content-disposition": _content_disposition(analysis_id, "pdf")},
    )


def _content_disposition(analysis_id: str, extension: str) -> str:
    """Build an attachment header whose file name cannot contain a surprise.

    The identifier is already constrained by the path validator; it is filtered
    again here because this value ends up inside a quoted header and, on the
    client, inside a file name.
    """
    short_id = "".join(
        char for char in analysis_id[:SHORT_ID_LENGTH] if char.isalnum() or char == "-"
    )
    return f'attachment; filename="{REPORT_FILENAME_STEM}-{short_id}.{extension}"'
