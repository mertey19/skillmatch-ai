"""FastAPI application factory: wiring, middleware and the error envelope.

Nothing in this module knows anything about CVs. It assembles the process —
logging, the taxonomy, the embedding warm-up, the TTL sweeper — installs the
middleware stack and makes sure that *every* failure leaves the process as the
same JSON envelope, with a correlation id and without a traceback.

Middleware order matters and is stated once, here. Starlette applies the last
registered middleware first, so the list is built inside out; the effective
outside-in order is::

    RequestId → Timing → SecurityHeaders → TrustedHost → CORS → GZip → router

The correlation id is therefore established before anything else can log, and
the security headers are applied to rejections from ``TrustedHostMiddleware``
too.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections.abc import AsyncIterator, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response

from app.api.dependencies import get_repository
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.logging import configure_logging, get_logger, get_request_id
from app.core.security import (
    REQUEST_ID_HEADER,
    RequestIdMiddleware,
    SecurityHeadersMiddleware,
    TimingMiddleware,
)
from app.nlp.model_manager import get_model_manager
from app.nlp.taxonomy import get_taxonomy
from app.repositories.in_memory_analysis_repository import AnalysisRepository
from app.schemas.common import ErrorDetail, ErrorResponse

logger = get_logger(__name__)

__all__ = ["app", "create_app"]

#: The TTL sweeper runs this many times per retention window. Records are also
#: evicted lazily on every read, so the sweeper only bounds the memory held by
#: analyses nobody polls again — four passes per TTL is ample for that.
PURGE_SWEEPS_PER_TTL = 4
#: Floor for the sweep interval, so a very short TTL cannot spin the loop.
MIN_PURGE_INTERVAL_SECONDS = 30.0
#: Responses below this size are not worth compressing.
GZIP_MINIMUM_SIZE_BYTES = 1024
#: How many field errors a validation failure reports back.
MAX_REPORTED_VALIDATION_ERRORS = 20

#: HTTP status codes Starlette raises on its own, mapped onto our error codes.
_HTTP_STATUS_ERROR_CODES: dict[int, ErrorCode] = {
    404: ErrorCode.ANALYSIS_NOT_FOUND,
    422: ErrorCode.VALIDATION_ERROR,
}

#: Turkish fallbacks for the statuses Starlette produces without a domain error.
_HTTP_STATUS_MESSAGES: dict[int, str] = {
    404: "İstenen kaynak bulunamadı.",
    405: "Bu adres için kullanılan HTTP metodu desteklenmiyor.",
    413: "Gönderilen içerik izin verilen sınırın üzerinde.",
}

API_DESCRIPTION = (
    "CV ile iş ilanı arasındaki teknik uyumu **açıklanabilir** biçimde ölçen "
    "API. Her skor bir alt skor kırılımına, her alt skor kanıta ve bir güven "
    "değerine bağlıdır.\n\n"
    "Bu bir işe alım karar aracı değildir: cinsiyet, yaş, uyruk, medeni durum "
    "gibi kişisel özellikler maskelenir ve hiçbir skora girmez. Yüklenen "
    "belgeler kalıcı olarak saklanmaz; sonuçlar yalnızca yapılandırılan TTL "
    "boyunca bellekte tutulur ve `DELETE /analyses/{analysis_id}` ile hemen "
    "silinebilir.\n\n"
    'Başarısız her istek aynı zarfı döner: `{"error": {"code", "message", '
    '"details", "request_id"}}`.'
)

OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "Sistem",
        "description": "Canlılık ve hazırlık kontrolleri; aktif embedding backend'i.",
    },
    {
        "name": "Analiz",
        "description": "Analiz başlatma, aşama izleme, sonuç okuma ve silme.",
    },
    {
        "name": "Raporlar",
        "description": "Tamamlanmış bir analizin JSON ve PDF dışa aktarımı.",
    },
    {
        "name": "Demo",
        "description": "Tamamen sentetik demo senaryoları; sonuçlar canlı hesaplanır.",
    },
]


# ------------------------------------------------------------------ startup
def _warmup_embedding_backend() -> None:
    """Load the embedding backend off the startup path.

    Downloading or loading a transformer can take minutes; doing it inline
    would make the container look unhealthy while it is merely getting ready.
    The manager already degrades to the lexical backend on failure, so the
    broad catch here only protects the thread from dying noisily.
    """
    manager = get_model_manager()
    started = time.perf_counter()
    try:
        manager.warmup()
    except Exception:
        # Broad on purpose and never silent: this runs on a background thread
        # with nobody to propagate to, and the manager has already fallen back.
        logger.exception("model_warmup_failed")
        return
    logger.info(
        "model_warmup_completed",
        extra={
            "duration_seconds": round(time.perf_counter() - started, 2),
            "degraded": manager.is_degraded,
        },
    )


def _purge_interval_seconds(settings: Settings) -> float:
    """Seconds between two TTL sweeps, derived from the retention window."""
    window = settings.analysis_ttl_minutes * 60 / PURGE_SWEEPS_PER_TTL
    return max(MIN_PURGE_INTERVAL_SECONDS, window)


async def _purge_expired_periodically(
    repository: AnalysisRepository, interval_seconds: float
) -> None:
    """Drop analyses whose retention window elapsed, forever until cancelled."""
    while True:
        await asyncio.sleep(interval_seconds)
        purged = repository.purge_expired()
        if purged:
            logger.info("analysis_ttl_sweep", extra={"purged": purged})


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepare the process, then tear down everything it started."""
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.log_json)

    # Loading the taxonomy here turns a packaging mistake into a failed
    # startup instead of a 500 on the first analysis.
    taxonomy = get_taxonomy()
    repository = get_repository()
    interval = _purge_interval_seconds(settings)

    logger.info(
        "application_starting",
        extra={
            "app_env": settings.app_env,
            "app_version": settings.app_version,
            "route_count": len(app.routes),
            "taxonomy_skills": len(taxonomy),
            "taxonomy_version": taxonomy.version,
            "transformer_enabled": settings.enable_transformer_embeddings,
            "purge_interval_seconds": interval,
        },
    )

    warmup = threading.Thread(target=_warmup_embedding_backend, name="model-warmup", daemon=True)
    warmup.start()
    purge_task = asyncio.create_task(_purge_expired_periodically(repository, interval))

    try:
        yield
    finally:
        purge_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await purge_task
        remaining = repository.active_count()
        logger.info("application_stopped", extra={"remaining_analyses": remaining})


# --------------------------------------------------------- error envelope
def _error_response(
    *,
    status_code: int,
    code: ErrorCode,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Render the one error shape every failing endpoint returns."""
    payload = ErrorResponse(
        error=ErrorDetail(
            code=code.value,
            message=message,
            details=details,
            request_id=get_request_id(),
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers={REQUEST_ID_HEADER: get_request_id()},
    )


async def app_error_handler(request: Request, exc: Exception) -> Response:
    """Translate a domain error into its documented status and code."""
    error = exc if isinstance(exc, AppError) else AppError()
    logger.info(
        "request_rejected",
        extra={
            "path": request.url.path,
            "status_code": error.status_code,
            "error_code": error.code.value,
        },
    )
    return _error_response(
        status_code=error.status_code,
        code=error.code,
        message=error.message,
        details=error.details,
    )


async def validation_error_handler(request: Request, exc: Exception) -> Response:
    """Report which fields were rejected, never what they contained."""
    raw = exc.errors() if isinstance(exc, RequestValidationError) else []
    logger.info(
        "request_validation_failed",
        extra={"path": request.url.path, "error_count": len(raw)},
    )
    return _error_response(
        status_code=422,
        code=ErrorCode.VALIDATION_ERROR,
        message="Gönderilen alanlar geçersiz.",
        details=_validation_details(raw),
    )


async def http_exception_handler(request: Request, exc: Exception) -> Response:
    """Wrap Starlette's own 404/405 style errors in the same envelope."""
    status_code = exc.status_code if isinstance(exc, StarletteHTTPException) else 500
    message = _HTTP_STATUS_MESSAGES.get(status_code, "İstek işlenemedi.")
    logger.info(
        "http_exception",
        extra={"path": request.url.path, "status_code": status_code},
    )
    return _error_response(
        status_code=status_code,
        code=_HTTP_STATUS_ERROR_CODES.get(status_code, ErrorCode.VALIDATION_ERROR)
        if status_code < 500
        else ErrorCode.INTERNAL_ERROR,
        message=message,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> Response:
    """Log the real cause with a traceback and return a generic 500.

    An unexpected exception's message can quote the document that triggered it,
    so it stays in the server log and never reaches the client.
    """
    logger.error(
        "unhandled_exception",
        extra={"path": request.url.path, "error_type": type(exc).__name__},
        exc_info=exc,
    )
    generic = AppError()
    return _error_response(
        status_code=generic.status_code,
        code=generic.code,
        message=generic.message,
    )


def _validation_details(errors: Sequence[Any]) -> dict[str, Any]:
    """Summarise pydantic's report without copying any submitted value."""
    fields = [
        {
            "field": ".".join(str(part) for part in error.get("loc", ())),
            "type": str(error.get("type", "unknown")),
            "message": str(error.get("msg", "")),
        }
        for error in errors[:MAX_REPORTED_VALIDATION_ERRORS]
    ]
    return {"error_count": len(errors), "fields": fields}


# ----------------------------------------------------------------- factory
def _install_middleware(app: FastAPI, settings: Settings) -> None:
    """Register the stack; see the module docstring for the resulting order."""
    documentation_paths = {path for path in (app.docs_url, app.redoc_url) if path is not None} | {
        "/docs/oauth2-redirect"
    }

    app.add_middleware(GZipMiddleware, minimum_size=GZIP_MINIMUM_SIZE_BYTES)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        # The API is stateless and token-free; refusing credentials keeps a
        # browser from ever attaching an ambient cookie to an upload.
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "X-Request-ID"],
        expose_headers=["Content-Disposition", "X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.trusted_hosts))
    app.add_middleware(SecurityHeadersMiddleware, documentation_paths=documentation_paths)
    app.add_middleware(TimingMiddleware)
    app.add_middleware(RequestIdMiddleware)


def _install_exception_handlers(app: FastAPI) -> None:
    """Route every failure class onto the shared envelope."""
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)


def create_app() -> FastAPI:
    """Build the configured application.

    Exposed as a factory so the OpenAPI export script and the test-suite can
    build an app without importing a half-initialised module-level global.
    """
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        summary="Açıklanabilir CV / iş ilanı uyum motoru.",
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    _install_middleware(application, settings)
    _install_exception_handlers(application)
    return application


app = create_app()
