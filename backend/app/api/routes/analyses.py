"""Analysis lifecycle endpoints: create, poll, read, forget.

These handlers contain no parsing, no scoring and no NLP. They read the
multipart body, hand the bytes to the validator, ask the service to register
the run, schedule the pipeline and translate whatever the domain raises into
the shared error envelope.

Validation happens *inside* the request, before the record exists: a file the
engine cannot read must fail with a 4xx the user can act on, not with an
analysis that is queued only to fail a second later.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Response, UploadFile, status

from app.api.dependencies import (
    AnalysisIdPath,
    AnalysisServiceDep,
    FileValidatorDep,
    RepositoryDep,
    SettingsDep,
    build_created_response,
    build_status_response,
    error_responses,
    load_completed_result,
)
from app.core.exceptions import FileTooLargeError
from app.core.logging import get_logger
from app.domain.enums import LanguagePreference
from app.privacy.file_validator import FileValidator, ValidatedUpload
from app.schemas.analysis import (
    AnalysisCreatedResponse,
    AnalysisOptions,
    AnalysisResult,
    AnalysisStatusResponse,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/analyses", tags=["Analiz"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AnalysisCreatedResponse,
    summary="Yeni analiz başlat",
    description=(
        "CV dosyasını ve iş ilanını alır, doğrular ve analizi arka planda "
        "kuyruğa alır. `job_file` ve `job_text` alanlarından en az biri "
        "zorunludur; ikisi birlikte gönderilirse **dosya** kullanılır ve "
        "sonuçtaki `job.parse_warnings` listesine bu durum eklenir.\n\n"
        "Yanıt hemen döner (`202`); ilerleme `status_url` adresinden izlenir. "
        "Yüklenen belgeler diske kalıcı olarak yazılmaz ve sonuç yalnızca "
        "yapılandırılmış TTL boyunca bellekte tutulur."
    ),
    responses=error_responses(400, 413, 415, 422, 503),
)
async def create_analysis(
    background_tasks: BackgroundTasks,
    service: AnalysisServiceDep,
    validator: FileValidatorDep,
    settings: SettingsDep,
    cv_file: Annotated[UploadFile, File(description="CV dosyası (PDF veya DOCX).")],
    job_file: Annotated[
        UploadFile | None,
        File(description="İş ilanı dosyası (PDF, DOCX veya TXT). İsteğe bağlı."),
    ] = None,
    job_text: Annotated[
        str | None,
        Form(description="İş ilanı metni. Dosya gönderilmediyse zorunludur."),
    ] = None,
    language_preference: Annotated[
        LanguagePreference,
        Form(description="Dil tercihi; `auto` belgeden tespit eder."),
    ] = LanguagePreference.AUTO,
    include_optional_skills: Annotated[
        bool,
        Form(description="Tercih edilen (opsiyonel) yetkinlikler puanlansın mı."),
    ] = True,
) -> AnalysisCreatedResponse:
    """Validate the upload, register the run and schedule the pipeline."""
    cv_upload = validator.validate_cv(
        cv_file.filename,
        await _read_upload(cv_file, settings.max_cv_file_bytes),
        cv_file.content_type,
    )
    job_upload = await _read_job_file(job_file, validator, settings.max_job_file_bytes)
    normalized_job_text = job_text.strip() if job_text and job_text.strip() else None

    options = AnalysisOptions(
        language_preference=language_preference,
        include_optional_skills=include_optional_skills,
    )
    record = await service.create_analysis(
        cv_upload=cv_upload,
        job_upload=job_upload,
        job_text=normalized_job_text,
        options=options,
    )
    background_tasks.add_task(
        service.run_pipeline,
        record.analysis_id,
        cv_upload=cv_upload,
        job_upload=job_upload,
        job_text=normalized_job_text,
        options=options,
    )
    return build_created_response(record, settings)


@router.get(
    "/{analysis_id}/status",
    response_model=AnalysisStatusResponse,
    summary="Analiz durumunu sorgula",
    description=(
        "Hafif durum sorgusu; istemci bunu saniyede bir çeker. `progress` "
        "değeri gerçek aşama sırasından türetilir, bir zamanlayıcıdan değil. "
        "Analiz başarısız olduysa `error` alanı doldurulur ve `is_terminal` "
        "`true` olur."
    ),
    responses=error_responses(404, 422),
)
async def read_analysis_status(
    analysis_id: AnalysisIdPath,
    repository: RepositoryDep,
) -> AnalysisStatusResponse:
    """Report which stage the pipeline is in right now."""
    return build_status_response(repository.get(analysis_id))


@router.get(
    "/{analysis_id}",
    response_model=AnalysisResult,
    summary="Analiz sonucunu getir",
    description=(
        "Tamamlanmış analizin tüm çıktısını döner: skor kırılımı, yetkinlik "
        "eşleşmeleri, deneyim ve eğitim değerlendirmesi, açıklamalar ve "
        "öneriler. Analiz sürüyorsa `409 ANALYSIS_NOT_READY`, başarısız "
        "olduysa `422 ANALYSIS_FAILED` döner. Yanıt ham CV veya ilan metni "
        "içermez; yalnızca kişisel bilgileri maskelenmiş kısa alıntılar taşır."
    ),
    responses=error_responses(404, 409, 422),
)
async def read_analysis_result(
    analysis_id: AnalysisIdPath,
    repository: RepositoryDep,
) -> AnalysisResult:
    """Return the finished result, or explain why it cannot be returned yet."""
    return load_completed_result(repository, analysis_id)


@router.delete(
    "/{analysis_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    response_class=Response,
    summary="Analizi sil",
    description=(
        "Analizi ve sonucunu bellekten hemen siler; TTL'in dolmasını "
        "beklemez. Silinen bir kimlik için sonraki istekler `404` alır."
    ),
    responses=error_responses(404, 422),
)
async def delete_analysis(
    analysis_id: AnalysisIdPath,
    repository: RepositoryDep,
) -> Response:
    """Honour an immediate deletion request."""
    repository.delete(analysis_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _read_upload(upload: UploadFile, max_bytes: int) -> bytes:
    """Read one part into memory, refusing an oversized body up front.

    Starlette already knows the part's size once it has been spooled, so the
    limit is enforced before the bytes are copied into a ``bytes`` object; the
    validator re-checks the real length afterwards and stays the single source
    of truth for the limit.
    """
    declared = upload.size
    if declared is not None and declared > max_bytes:
        raise FileTooLargeError(
            details={"reason": "declared_size_exceeded", "max_bytes": max_bytes}
        )
    try:
        return await upload.read()
    finally:
        await upload.close()


async def _read_job_file(
    job_file: UploadFile | None,
    validator: FileValidator,
    max_bytes: int,
) -> ValidatedUpload | None:
    """Validate the posting file when the client actually sent one.

    Browsers happily submit an empty file part for an untouched file input, so
    a part without a name and without content counts as "not sent" rather than
    as an empty upload the user has to be told about.
    """
    if job_file is None:
        return None
    content = await _read_upload(job_file, max_bytes)
    if not content and not job_file.filename:
        return None
    return validator.validate_job_file(job_file.filename, content, job_file.content_type)
