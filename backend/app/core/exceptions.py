"""Domain exceptions and their stable, user-facing error codes.

Every exception carries a machine readable ``code`` plus a message that is
safe to show to an end user: it never contains a traceback, a file path, or
any fragment of the uploaded document.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    """Stable error identifiers consumed by the frontend."""

    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    EMPTY_FILE = "EMPTY_FILE"
    FILE_SIGNATURE_MISMATCH = "FILE_SIGNATURE_MISMATCH"
    UNSAFE_FILE_NAME = "UNSAFE_FILE_NAME"
    CORRUPT_PDF = "CORRUPT_PDF"
    CORRUPT_DOCX = "CORRUPT_DOCX"
    SCANNED_PDF_UNSUPPORTED = "SCANNED_PDF_UNSUPPORTED"
    CV_TEXT_EXTRACTION_FAILED = "CV_TEXT_EXTRACTION_FAILED"
    JOB_TEXT_EXTRACTION_FAILED = "JOB_TEXT_EXTRACTION_FAILED"
    EMPTY_CV = "EMPTY_CV"
    EMPTY_JOB_DESCRIPTION = "EMPTY_JOB_DESCRIPTION"
    JOB_INPUT_REQUIRED = "JOB_INPUT_REQUIRED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    MODEL_LOAD_FAILED = "MODEL_LOAD_FAILED"
    ANALYSIS_NOT_FOUND = "ANALYSIS_NOT_FOUND"
    ANALYSIS_NOT_READY = "ANALYSIS_NOT_READY"
    ANALYSIS_FAILED = "ANALYSIS_FAILED"
    ANALYSIS_TIMEOUT = "ANALYSIS_TIMEOUT"
    ANALYSIS_EXPIRED = "ANALYSIS_EXPIRED"
    REPORT_GENERATION_FAILED = "REPORT_GENERATION_FAILED"
    DEMO_SCENARIO_NOT_FOUND = "DEMO_SCENARIO_NOT_FOUND"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class AppError(Exception):
    """Base class for every error that maps onto a clean HTTP response."""

    status_code: int = 500
    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    default_message = "Beklenmeyen bir sunucu hatası oluştu."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details
        super().__init__(self.message)


# --------------------------------------------------------------------- 4xx
class BadRequestError(AppError):
    status_code = 400
    code = ErrorCode.VALIDATION_ERROR
    default_message = "İstek geçersiz."


class JobInputRequiredError(BadRequestError):
    code = ErrorCode.JOB_INPUT_REQUIRED
    default_message = "İş ilanı metni veya iş ilanı dosyasından en az biri gönderilmelidir."


class UnsupportedFileTypeError(AppError):
    status_code = 415
    code = ErrorCode.UNSUPPORTED_FILE_TYPE
    default_message = "Bu dosya biçimi desteklenmiyor."


class FileTooLargeError(AppError):
    status_code = 413
    code = ErrorCode.FILE_TOO_LARGE
    default_message = "Dosya boyutu izin verilen sınırın üzerinde."


class EmptyFileError(BadRequestError):
    code = ErrorCode.EMPTY_FILE
    default_message = "Yüklenen dosya boş."


class FileSignatureMismatchError(BadRequestError):
    code = ErrorCode.FILE_SIGNATURE_MISMATCH
    default_message = (
        "Dosya içeriği uzantısıyla uyuşmuyor. Lütfen gerçek bir PDF veya DOCX dosyası yükleyin."
    )


class UnsafeFileNameError(BadRequestError):
    code = ErrorCode.UNSAFE_FILE_NAME
    default_message = "Dosya adı güvenli değil."


class CorruptPdfError(BadRequestError):
    code = ErrorCode.CORRUPT_PDF
    default_message = "PDF dosyası okunamadı; dosya bozuk veya şifreli olabilir."


class CorruptDocxError(BadRequestError):
    code = ErrorCode.CORRUPT_DOCX
    default_message = "DOCX dosyası okunamadı; dosya bozuk olabilir."


class ScannedPdfError(BadRequestError):
    code = ErrorCode.SCANNED_PDF_UNSUPPORTED
    default_message = (
        "Bu PDF görüntü tabanlı (taranmış) görünüyor. Bu sürümde OCR "
        "desteklenmiyor; lütfen metin içeren bir PDF veya DOCX yükleyin."
    )


class CvTextExtractionError(BadRequestError):
    code = ErrorCode.CV_TEXT_EXTRACTION_FAILED
    default_message = "CV dosyasından okunabilir metin çıkarılamadı."


class JobTextExtractionError(BadRequestError):
    code = ErrorCode.JOB_TEXT_EXTRACTION_FAILED
    default_message = "İş ilanı dosyasından okunabilir metin çıkarılamadı."


class EmptyCvError(BadRequestError):
    code = ErrorCode.EMPTY_CV
    default_message = "CV içeriği analiz için yetersiz."


class EmptyJobDescriptionError(BadRequestError):
    code = ErrorCode.EMPTY_JOB_DESCRIPTION
    default_message = "İş ilanı içeriği analiz için yetersiz."


class AnalysisNotFoundError(AppError):
    status_code = 404
    code = ErrorCode.ANALYSIS_NOT_FOUND
    default_message = "Analiz bulunamadı veya süresi dolmuş olabilir."


class AnalysisNotReadyError(AppError):
    status_code = 409
    code = ErrorCode.ANALYSIS_NOT_READY
    default_message = "Analiz henüz tamamlanmadı."


class AnalysisFailedError(AppError):
    status_code = 422
    code = ErrorCode.ANALYSIS_FAILED
    default_message = "Analiz tamamlanamadı."


class DemoScenarioNotFoundError(AppError):
    status_code = 404
    code = ErrorCode.DEMO_SCENARIO_NOT_FOUND
    default_message = "Demo senaryosu bulunamadı."


# --------------------------------------------------------------------- 5xx
class AnalysisTimeoutError(AppError):
    status_code = 504
    code = ErrorCode.ANALYSIS_TIMEOUT
    default_message = "Analiz beklenenden uzun sürdü ve durduruldu."


class ModelLoadError(AppError):
    status_code = 503
    code = ErrorCode.MODEL_LOAD_FAILED
    default_message = "Dil modeli yüklenemedi."


class ReportGenerationError(AppError):
    status_code = 500
    code = ErrorCode.REPORT_GENERATION_FAILED
    default_message = "Rapor oluşturulamadı."


class ServiceUnavailableError(AppError):
    status_code = 503
    code = ErrorCode.SERVICE_UNAVAILABLE
    default_message = "Servis şu anda kullanılamıyor."
