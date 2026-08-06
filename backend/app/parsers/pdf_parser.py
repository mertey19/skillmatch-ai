"""PDF text extraction with a two-reader strategy.

PyMuPDF is the primary reader because it keeps reading order and Turkish
diacritics intact on the CV templates people actually upload. When it refuses
a file, pypdf gets a second chance before the upload is declared unreadable:
the two libraries fail on different kinds of damage, so the fallback recovers
a real subset of documents rather than being decorative.
"""

# The user-facing warnings below are Turkish and legitimately contain the
# dotless "i", which RUF001 reports as confusable with ASCII "i".

from __future__ import annotations

import io
import time

import fitz
from pypdf import PdfReader

from app.core.config import Settings, get_settings
from app.core.exceptions import CorruptPdfError
from app.core.logging import get_logger
from app.parsers.text_extractor import (
    EXTRACTOR_PYMUPDF,
    EXTRACTOR_PYPDF,
    ExtractedText,
    build_extracted_text,
)

logger = get_logger(__name__)

_ENCRYPTED_MESSAGE = (
    "PDF parola korumalı olduğu için açılamadı. Lütfen parolasız bir kopya yükleyin."
)
_FALLBACK_WARNING = "PDF birincil okuyucuyla açılamadı; yedek okuyucu ile işlendi."
_NO_PAGES_WARNING = "PDF hiç sayfa içermiyor."
#: Pages are joined with a blank line so the section detector still sees a
#: paragraph break where a page break was.
_PAGE_SEPARATOR = "\n\n"


class _EncryptedPdf(Exception):
    """Internal marker: the file needs a password, so no reader can help."""


def _extract_with_pymupdf(content: bytes) -> tuple[list[str], int]:
    """Return the per-page text and the page count as reported by PyMuPDF."""
    with fitz.open(stream=content, filetype="pdf") as document:
        if bool(document.needs_pass):
            raise _EncryptedPdf
        page_count = int(document.page_count)
        pages = [str(page.get_text("text")) for page in document]
    return pages, page_count


def _extract_with_pypdf(content: bytes) -> tuple[list[str], int]:
    """Return the per-page text and the page count as reported by pypdf."""
    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted:
        raise _EncryptedPdf
    pages = [page.extract_text() or "" for page in reader.pages]
    return pages, len(pages)


def extract_pdf_text(content: bytes, settings: Settings | None = None) -> ExtractedText:
    """Extract the text layer of a PDF, flagging image-only documents.

    Raises :class:`CorruptPdfError` when neither reader can open the file or
    when it is password protected. A file that opens but carries too little
    text per page is *not* an error here: it is returned with
    ``is_probably_scanned=True`` so the caller can decide how to react.
    """
    active = settings or get_settings()
    started = time.perf_counter()
    notes: list[str] = []

    try:
        pages, page_count = _extract_with_pymupdf(content)
        extractor = EXTRACTOR_PYMUPDF
    except _EncryptedPdf as error:
        logger.warning("pdf_encrypted", extra={"reader": EXTRACTOR_PYMUPDF})
        raise CorruptPdfError(_ENCRYPTED_MESSAGE) from error
    except Exception as primary_error:  # noqa: BLE001 - the fallback is the point
        logger.warning(
            "pdf_primary_reader_failed",
            extra={"reader": EXTRACTOR_PYMUPDF, "error_type": type(primary_error).__name__},
        )
        notes.append(_FALLBACK_WARNING)
        try:
            pages, page_count = _extract_with_pypdf(content)
        except _EncryptedPdf as error:
            logger.warning("pdf_encrypted", extra={"reader": EXTRACTOR_PYPDF})
            raise CorruptPdfError(_ENCRYPTED_MESSAGE) from error
        except Exception as fallback_error:
            logger.warning(
                "pdf_fallback_reader_failed",
                extra={"reader": EXTRACTOR_PYPDF, "error_type": type(fallback_error).__name__},
            )
            raise CorruptPdfError() from fallback_error
        extractor = EXTRACTOR_PYPDF

    if page_count == 0:
        notes.append(_NO_PAGES_WARNING)
    empty_pages = sum(1 for page in pages if not page.strip())
    if 0 < empty_pages < len(pages):
        notes.append(f"{len(pages)} sayfanın {empty_pages} tanesinde metin katmanı bulunamadı.")

    result = build_extracted_text(
        _PAGE_SEPARATOR.join(pages),
        extractor=extractor,
        page_count=page_count,
        warnings=notes,
        scanned_threshold=active.scanned_pdf_chars_per_page,
    )
    logger.info(
        "pdf_text_extracted",
        extra={
            "extractor": extractor,
            "page_count": page_count,
            "empty_pages": empty_pages,
            "character_count": result.character_count,
            "is_probably_scanned": result.is_probably_scanned,
            "duration_ms": int((time.perf_counter() - started) * 1000),
        },
    )
    return result
