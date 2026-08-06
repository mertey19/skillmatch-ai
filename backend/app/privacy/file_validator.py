"""Gatekeeper for every byte that enters the pipeline.

An upload is only trusted once its name, its declared type, its size and its
*actual* leading bytes agree with each other. The extension is never believed
on its own, and a DOCX archive is inspected for the two shapes that turn a
harmless ZIP into an attack: entries whose path escapes the archive (zip-slip)
and entries that expand far beyond their compressed size (zip-bomb).

Nothing in this module logs the file name: a CV is usually named after its
owner, so the name is personal data and only its extension may be recorded.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Literal, NoReturn

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AppError,
    EmptyFileError,
    FileSignatureMismatchError,
    FileTooLargeError,
    UnsafeFileNameError,
    UnsupportedFileTypeError,
)
from app.core.logging import get_logger
from app.domain.enums import DocumentFormat

logger = get_logger(__name__)

#: Leading bytes every accepted container must carry.
PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
#: The part that turns a plain ZIP archive into a WordprocessingML document.
DOCX_DOCUMENT_ENTRY = "word/document.xml"

#: An archive part expanding more than this many times is treated as a bomb.
MAX_ZIP_COMPRESSION_RATIO = 200.0
#: Small parts compress unpredictably well, so the ratio check starts here.
RATIO_CHECK_MIN_BYTES = 64 * 1024
#: Hard ceiling on how much a DOCX archive may expand to in total.
MAX_ZIP_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
#: A genuine DOCX has a few dozen parts; thousands means someone is fuzzing.
MAX_ZIP_ENTRIES = 2048
#: Read window used while a part is decompressed for the bomb check.
ZIP_READ_CHUNK = 1 << 20

#: Share of undisplayable bytes above which a "text" file is really binary.
MAX_TXT_CONTROL_RATIO = 0.02
#: Only the head of a text file is sampled for the control-character ratio.
TXT_CONTROL_SAMPLE_BYTES = 64 * 1024
#: Longest basename handed back; long names are a UI hazard, not a threat.
MAX_SAFE_NAME_LENGTH = 128

_EXTENSION_FORMATS: dict[str, DocumentFormat] = {
    ".pdf": DocumentFormat.PDF,
    ".docx": DocumentFormat.DOCX,
    ".txt": DocumentFormat.TXT,
}

_CONTENT_TYPE_FORMATS: dict[str, DocumentFormat] = {
    "application/pdf": DocumentFormat.PDF,
    "application/x-pdf": DocumentFormat.PDF,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
        DocumentFormat.DOCX
    ),
    "text/plain": DocumentFormat.TXT,
}

_CV_FORMATS: frozenset[DocumentFormat] = frozenset({DocumentFormat.PDF, DocumentFormat.DOCX})
_JOB_FORMATS: frozenset[DocumentFormat] = frozenset(
    {DocumentFormat.PDF, DocumentFormat.DOCX, DocumentFormat.TXT}
)

#: Characters that must never survive into a basename we hand to the OS.
_FORBIDDEN_NAME_CHARS = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|]')
#: Punctuation kept verbatim by the sanitiser; everything else becomes "_".
_SAFE_NAME_PUNCTUATION = frozenset("._ ()[]+-")
#: Device names that Windows resolves even inside an ordinary directory.
_RESERVED_WINDOWS_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{index}" for index in range(1, 10)}
    | {f"lpt{index}" for index in range(1, 10)}
)
#: Bytes that make a "plain text" file unreadable (tab/newline/FF/CR excluded).
_CONTROL_BYTES = bytes(
    value for value in range(0x20) if value not in (0x09, 0x0A, 0x0C, 0x0D)
) + bytes([0x7F])
#: Encodings a Turkish plain-text CV realistically uses.
_TEXT_ENCODINGS = ("utf-8-sig", "cp1254")
#: Drive-letter prefix, checked separately from the forbidden-character sweep.
_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")


@dataclass(frozen=True, slots=True)
class ValidatedUpload:
    """An upload that passed every check, carried by value from here on."""

    safe_name: str
    content: bytes
    document_format: DocumentFormat
    size_bytes: int


class FileValidator:
    """Validates uploads against the per-endpoint format and size policy.

    The instance holds the settings so that a test can validate against a
    tightened limit without touching the process-wide singleton.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def validate_cv(
        self,
        filename: str | None,
        content: bytes,
        declared_content_type: str | None = None,
    ) -> ValidatedUpload:
        """Validate a CV upload; only real PDF and DOCX documents pass."""
        return self._validate(
            filename=filename,
            content=content,
            declared_content_type=declared_content_type,
            allowed=_CV_FORMATS,
            max_bytes=self._settings.max_cv_file_bytes,
            kind="cv",
        )

    def validate_job_file(
        self,
        filename: str | None,
        content: bytes,
        declared_content_type: str | None = None,
    ) -> ValidatedUpload:
        """Validate a job-posting upload; PDF, DOCX and plain text pass."""
        return self._validate(
            filename=filename,
            content=content,
            declared_content_type=declared_content_type,
            allowed=_JOB_FORMATS,
            max_bytes=self._settings.max_job_file_bytes,
            kind="job",
        )

    def _validate(
        self,
        *,
        filename: str | None,
        content: bytes,
        declared_content_type: str | None,
        allowed: frozenset[DocumentFormat],
        max_bytes: int,
        kind: Literal["cv", "job"],
    ) -> ValidatedUpload:
        """Run the checks in the fixed order: empty, name, type, size, bytes."""
        if not content:
            _reject(EmptyFileError, "empty_content", kind=kind)

        safe_name = _safe_basename(filename, kind=kind)
        document_format = _resolve_format(
            safe_name, declared_content_type, allowed=allowed, kind=kind
        )

        size_bytes = len(content)
        if size_bytes > max_bytes:
            _reject(
                FileTooLargeError,
                "size_limit_exceeded",
                kind=kind,
                size_bytes=size_bytes,
                max_bytes=max_bytes,
            )

        _verify_signature(content, document_format, kind=kind)

        logger.info(
            "upload_validated",
            extra={
                "kind": kind,
                "document_format": document_format.value,
                "size_bytes": size_bytes,
            },
        )
        return ValidatedUpload(
            safe_name=safe_name,
            content=content,
            document_format=document_format,
            size_bytes=size_bytes,
        )


def _reject(error_class: type[AppError], reason: str, **context: object) -> NoReturn:
    """Log the rejection with metadata only, then raise the domain error."""
    payload: dict[str, object] = {"error_code": error_class.code.value, "reason": reason}
    payload.update(context)
    logger.warning("upload_rejected", extra=payload)
    details: dict[str, Any] = {"reason": reason}
    details.update(context)
    raise error_class(details=details)


def _safe_basename(filename: str | None, *, kind: str) -> str:
    """Return a basename that cannot address anything outside its directory.

    The name is NFKC-normalised first so that look-alike separators such as
    U+FF0F FULLWIDTH SOLIDUS collapse onto the ASCII characters the rejection
    list actually covers.
    """
    if filename is None or not filename.strip():
        _reject(UnsafeFileNameError, "missing_filename", kind=kind)

    candidate = unicodedata.normalize("NFKC", filename).strip()
    if any(unicodedata.category(char) in {"Cc", "Cf"} for char in candidate):
        _reject(UnsafeFileNameError, "control_characters", kind=kind)
    if ".." in candidate:
        _reject(UnsafeFileNameError, "path_traversal", kind=kind)
    if _FORBIDDEN_NAME_CHARS.search(candidate):
        _reject(UnsafeFileNameError, "path_separator", kind=kind)
    if _DRIVE_PREFIX.match(candidate):
        _reject(UnsafeFileNameError, "absolute_path", kind=kind)

    sanitised = "".join(
        char if char.isalnum() or char in _SAFE_NAME_PUNCTUATION else "_" for char in candidate
    )
    sanitised = sanitised.strip(" .")
    if not sanitised:
        _reject(UnsafeFileNameError, "empty_after_sanitisation", kind=kind)

    parsed = PurePosixPath(sanitised)
    if parsed.stem.lower() in _RESERVED_WINDOWS_NAMES:
        _reject(UnsafeFileNameError, "reserved_device_name", kind=kind)

    if len(sanitised) > MAX_SAFE_NAME_LENGTH:
        suffix = parsed.suffix[:16]
        keep = max(1, MAX_SAFE_NAME_LENGTH - len(suffix))
        sanitised = parsed.stem[:keep] + suffix
    return sanitised


def _resolve_format(
    safe_name: str,
    declared_content_type: str | None,
    *,
    allowed: frozenset[DocumentFormat],
    kind: str,
) -> DocumentFormat:
    """Derive the format from the extension and cross-check the declared type.

    A browser may omit or generalise the content type, so an unknown value is
    ignored; a *known* value that contradicts the extension is a mismatch and
    the upload is refused rather than guessed at.
    """
    suffix = PurePosixPath(safe_name).suffix.lower()
    document_format = _EXTENSION_FORMATS.get(suffix)
    supported = sorted(item.value for item in allowed)
    if document_format is None or document_format not in allowed:
        _reject(
            UnsupportedFileTypeError,
            "unsupported_extension",
            kind=kind,
            extension=suffix or None,
            supported_formats=supported,
        )

    declared = _declared_format(declared_content_type)
    if declared is not None and declared is not document_format:
        _reject(
            FileSignatureMismatchError,
            "content_type_extension_mismatch",
            kind=kind,
            extension=suffix,
            declared_format=declared.value,
        )
    return document_format


def _declared_format(declared_content_type: str | None) -> DocumentFormat | None:
    """Map a MIME type onto a known format, ignoring parameters and casing."""
    if not declared_content_type:
        return None
    value = declared_content_type.split(";", 1)[0].strip().lower()
    return _CONTENT_TYPE_FORMATS.get(value)


def _verify_signature(content: bytes, document_format: DocumentFormat, *, kind: str) -> None:
    """Confirm that the payload really is what the extension promised."""
    if document_format is DocumentFormat.PDF:
        _verify_pdf(content, kind=kind)
    elif document_format is DocumentFormat.DOCX:
        _verify_docx(content, kind=kind)
    else:
        _verify_txt(content, kind=kind)


def _verify_pdf(content: bytes, *, kind: str) -> None:
    if not content.startswith(PDF_MAGIC):
        _reject(FileSignatureMismatchError, "pdf_magic_missing", kind=kind)


def _verify_docx(content: bytes, *, kind: str) -> None:
    """Check the ZIP container, its entry names and its expansion ratio."""
    if not content.startswith(ZIP_MAGIC):
        _reject(FileSignatureMismatchError, "zip_magic_missing", kind=kind)

    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        _reject(
            FileSignatureMismatchError,
            "zip_unreadable",
            kind=kind,
            error_type=type(exc).__name__,
        )

    with archive:
        entries = archive.infolist()
        _guard_zip_entries(entries, kind=kind)
        if DOCX_DOCUMENT_ENTRY not in {entry.filename for entry in entries}:
            _reject(FileSignatureMismatchError, "docx_part_missing", kind=kind)
        _assert_part_expands_sanely(archive, DOCX_DOCUMENT_ENTRY, kind=kind)


def _guard_zip_entries(entries: Sequence[zipfile.ZipInfo], *, kind: str) -> None:
    """Reject zip-slip paths, encrypted parts and bomb-shaped expansion.

    Only the central-directory headers are read here, which is cheap and never
    decompresses attacker-controlled data.
    """
    if not entries:
        _reject(FileSignatureMismatchError, "zip_empty", kind=kind)
    if len(entries) > MAX_ZIP_ENTRIES:
        _reject(FileSignatureMismatchError, "zip_entry_count", kind=kind, entry_count=len(entries))

    total_uncompressed = 0
    total_compressed = 0
    for entry in entries:
        if entry.flag_bits & 0x1:
            _reject(FileSignatureMismatchError, "zip_encrypted", kind=kind)
        if _escapes_archive(entry.filename):
            _reject(FileSignatureMismatchError, "zip_slip", kind=kind)
        total_uncompressed += entry.file_size
        total_compressed += entry.compress_size
        if (
            entry.file_size > RATIO_CHECK_MIN_BYTES
            and entry.compress_size > 0
            and entry.file_size / entry.compress_size > MAX_ZIP_COMPRESSION_RATIO
        ):
            _reject(FileSignatureMismatchError, "zip_entry_ratio", kind=kind)

    if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
        _reject(
            FileSignatureMismatchError,
            "zip_total_size",
            kind=kind,
            uncompressed_bytes=total_uncompressed,
        )
    if (
        total_uncompressed > RATIO_CHECK_MIN_BYTES
        and total_compressed > 0
        and total_uncompressed / total_compressed > MAX_ZIP_COMPRESSION_RATIO
    ):
        _reject(FileSignatureMismatchError, "zip_total_ratio", kind=kind)


def _escapes_archive(name: str) -> bool:
    """True when an entry name would land outside the extraction root."""
    if not name or "\x00" in name or "\\" in name:
        return True
    if name.startswith("/"):
        return True
    if _DRIVE_PREFIX.match(name):
        return True
    return any(part == ".." for part in PurePosixPath(name).parts)


def _assert_part_expands_sanely(archive: zipfile.ZipFile, name: str, *, kind: str) -> None:
    """Actually decompress one part, because a header can lie about its size.

    The bytes are counted and discarded, so memory stays at one chunk while a
    zip bomb still hits the ceiling and is refused.
    """
    total = 0
    try:
        with archive.open(name) as handle:
            while True:
                chunk = handle.read(ZIP_READ_CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_ZIP_UNCOMPRESSED_BYTES:
                    _reject(
                        FileSignatureMismatchError,
                        "zip_bomb",
                        kind=kind,
                        uncompressed_bytes=total,
                    )
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, ValueError) as exc:
        _reject(
            FileSignatureMismatchError,
            "docx_part_unreadable",
            kind=kind,
            error_type=type(exc).__name__,
        )
    if total == 0:
        _reject(FileSignatureMismatchError, "docx_part_empty", kind=kind)


def _verify_txt(content: bytes, *, kind: str) -> None:
    """Accept plain text only when it decodes and looks like text."""
    if b"\x00" in content:
        _reject(FileSignatureMismatchError, "text_contains_nul", kind=kind)
    if _control_byte_ratio(content) > MAX_TXT_CONTROL_RATIO:
        _reject(FileSignatureMismatchError, "text_control_characters", kind=kind)
    for encoding in _TEXT_ENCODINGS:
        try:
            content.decode(encoding)
        except UnicodeDecodeError:
            continue
        return
    _reject(FileSignatureMismatchError, "text_undecodable", kind=kind)


def _control_byte_ratio(content: bytes) -> float:
    """Share of control bytes in the head of the payload."""
    sample = content[:TXT_CONTROL_SAMPLE_BYTES]
    if not sample:
        return 0.0
    remaining = sample.translate(None, delete=_CONTROL_BYTES)
    return (len(sample) - len(remaining)) / len(sample)
