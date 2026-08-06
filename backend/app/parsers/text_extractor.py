"""Extracted-document container plus the upload-format dispatcher.

The PDF, DOCX and plain-text readers all funnel through
:func:`build_extracted_text`, so whitespace normalisation, character counting
and the scanned-document heuristic cannot drift apart between formats. The
container deliberately keeps only the text and a few counters: nothing here
may ever reach a log line.
"""

# The user-facing warnings below are Turkish and legitimately contain the
# dotless "i", which RUF001 reports as confusable with ASCII "i".

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.config import Settings, get_settings
from app.core.exceptions import ScannedPdfError
from app.core.logging import get_logger
from app.domain.enums import DocumentFormat
from app.nlp.text_preprocessor import clean_text

if TYPE_CHECKING:  # pragma: no cover - import kept out of the runtime cycle
    from app.privacy.file_validator import ValidatedUpload

logger = get_logger(__name__)

#: Stable reader identifiers, surfaced through ``ExtractedText.extractor``.
EXTRACTOR_PYMUPDF = "pymupdf"
EXTRACTOR_PYPDF = "pypdf"
EXTRACTOR_PYTHON_DOCX = "python-docx"
EXTRACTOR_PLAIN_TEXT = "plain-text"

#: Decoding attempts for ``.txt`` uploads, in order. CP1254 covers files saved
#: by Turkish Windows editors.
_STRICT_TEXT_ENCODINGS: tuple[str, ...] = ("utf-8", "utf-8-sig", "cp1254")
#: Last resort: Latin-1 decodes every byte sequence, so it can only ever be
#: wrong, never fail — which is why using it produces a warning.
_FALLBACK_TEXT_ENCODING = "latin-1"

#: Zero-width no-break space; survives NFKC and would otherwise glue itself to
#: the first token of a document.
_BYTE_ORDER_MARK = "﻿"

_LOSSY_DECODE_WARNING = (
    "Metin dosyası UTF-8 veya CP1254 olarak çözümlenemedi; Latin-1 varsayıldı, "
    "bazı karakterler yanlış görünebilir."
)


@dataclass(frozen=True, slots=True)
class ExtractedText:
    """Plain text of one uploaded document together with its provenance.

    Downstream stages need to know *how* the text was obtained: a PDF read by
    the pypdf fallback or a document flagged as scanned deserves a different
    level of trust than a clean PyMuPDF extraction, and the user is told so
    through :attr:`warnings` (Turkish, ready to be shown as-is).
    """

    text: str
    page_count: int | None
    character_count: int
    extractor: str
    is_probably_scanned: bool
    warnings: tuple[str, ...]


def build_extracted_text(
    raw_text: str,
    *,
    extractor: str,
    page_count: int | None = None,
    warnings: Sequence[str] = (),
    scanned_threshold: int | None = None,
) -> ExtractedText:
    """Normalise ``raw_text`` and wrap it into an :class:`ExtractedText`.

    ``scanned_threshold`` is the characters-per-page floor below which a paged
    document is treated as image-only; pass ``None`` for formats that have no
    page concept. Byte-order marks are dropped here because they survive both
    NFKC normalisation and the control-character filter of ``clean_text``.
    """
    cleaned = clean_text(raw_text.replace(_BYTE_ORDER_MARK, ""))
    collected = list(warnings)
    is_probably_scanned = False
    if scanned_threshold is not None and page_count:
        chars_per_page = len(cleaned) / page_count
        if chars_per_page < scanned_threshold:
            is_probably_scanned = True
            collected.append(
                f"Sayfa başına ortalama {chars_per_page:.0f} karakter bulundu; "
                "belge taranmış (görüntü tabanlı) olabilir."
            )
    return ExtractedText(
        text=cleaned,
        page_count=page_count,
        character_count=len(cleaned),
        extractor=extractor,
        is_probably_scanned=is_probably_scanned,
        warnings=tuple(collected),
    )


def _decode_text(content: bytes) -> tuple[str, str, bool]:
    """Decode ``content`` and report the encoding plus whether it was lossy.

    Returns ``(text, encoding_name, used_fallback)``.
    """
    for encoding in _STRICT_TEXT_ENCODINGS:
        try:
            return content.decode(encoding), encoding, False
        except UnicodeDecodeError:
            continue
    return content.decode(_FALLBACK_TEXT_ENCODING), _FALLBACK_TEXT_ENCODING, True


def extract_plain_text(content: bytes) -> ExtractedText:
    """Read a plain-text upload, tolerating the encodings Turkish users produce.

    Windows editors still write CP1254, so a UTF-8-only reader would reject
    perfectly usable job postings pasted out of a local text file.
    """
    decoded, encoding, used_fallback = _decode_text(content)
    notes = [_LOSSY_DECODE_WARNING] if used_fallback else []
    logger.info(
        "plain_text_decoded",
        extra={"encoding": encoding, "size_bytes": len(content), "lossy": used_fallback},
    )
    return build_extracted_text(decoded, extractor=EXTRACTOR_PLAIN_TEXT, warnings=notes)


def extract_text(upload: ValidatedUpload, settings: Settings | None = None) -> ExtractedText:
    """Dispatch a validated upload to the reader matching its format.

    The concrete parsers are imported inside the function on purpose: they
    both depend on :class:`ExtractedText` defined above, and a module-level
    import here would close that cycle.
    """
    from app.parsers.docx_parser import extract_docx_text
    from app.parsers.pdf_parser import extract_pdf_text

    active = settings or get_settings()
    started = time.perf_counter()

    if upload.document_format is DocumentFormat.PDF:
        result = extract_pdf_text(upload.content, active)
    elif upload.document_format is DocumentFormat.DOCX:
        result = extract_docx_text(upload.content)
    else:
        # ``DocumentFormat`` has exactly three members; TXT is the remaining one.
        result = extract_plain_text(upload.content)

    if result.is_probably_scanned and result.character_count < active.min_extracted_chars:
        logger.warning(
            "scanned_document_rejected",
            extra={
                "document_format": upload.document_format.value,
                "page_count": result.page_count,
                "character_count": result.character_count,
            },
        )
        raise ScannedPdfError()

    logger.info(
        "document_text_extracted",
        extra={
            "document_format": upload.document_format.value,
            "extractor": result.extractor,
            "page_count": result.page_count,
            "character_count": result.character_count,
            "size_bytes": upload.size_bytes,
            "warning_count": len(result.warnings),
            "duration_ms": int((time.perf_counter() - started) * 1000),
        },
    )
    return result
