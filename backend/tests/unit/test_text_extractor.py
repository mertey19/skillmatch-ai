"""Unit tests for :mod:`app.parsers.text_extractor`.

This module is the single funnel every reader goes through, so the invariants
tested here are the ones that must not drift between formats: normalisation,
the characters-per-page scanned heuristic, and the encodings a Turkish plain
text upload realistically arrives in.
"""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.exceptions import ScannedPdfError
from app.domain.enums import DocumentFormat
from app.parsers.text_extractor import (
    EXTRACTOR_PLAIN_TEXT,
    EXTRACTOR_PYMUPDF,
    EXTRACTOR_PYTHON_DOCX,
    ExtractedText,
    build_extracted_text,
    extract_plain_text,
    extract_text,
)
from app.privacy.file_validator import ValidatedUpload
from tests.fixtures.documents import make_docx, make_pdf, make_scanned_pdf

_LINE = "Sipariş servisini FastAPI ile yeniden yazdım ve gecikmeyi düşürdüm."


def _upload(content: bytes, document_format: DocumentFormat, name: str) -> ValidatedUpload:
    return ValidatedUpload(
        safe_name=name,
        content=content,
        document_format=document_format,
        size_bytes=len(content),
    )


class TestBuildExtractedText:
    def test_the_text_is_cleaned_and_counted(self) -> None:
        result = build_extracted_text("  bir   iki  \n\n\n\n üç ", extractor="test")
        assert result.text == "bir iki\n\nüç"
        assert result.character_count == len(result.text)

    def test_a_byte_order_mark_never_reaches_the_first_token(self) -> None:
        result = build_extracted_text("﻿Python", extractor="test")
        assert result.text == "Python"

    def test_a_format_without_pages_is_never_flagged_as_scanned(self) -> None:
        result = build_extracted_text("kısa", extractor="test", scanned_threshold=1000)
        assert result.page_count is None
        assert result.is_probably_scanned is False

    def test_the_density_below_the_threshold_flags_a_scan(self) -> None:
        result = build_extracted_text(
            "a" * 50, extractor="test", page_count=2, scanned_threshold=90
        )
        assert result.is_probably_scanned is True
        assert any("taranmış" in warning for warning in result.warnings)

    def test_the_density_above_the_threshold_does_not_flag(self) -> None:
        result = build_extracted_text(
            "a" * 400, extractor="test", page_count=2, scanned_threshold=90
        )
        assert result.is_probably_scanned is False
        assert result.warnings == ()

    def test_caller_warnings_are_preserved_before_the_generated_one(self) -> None:
        result = build_extracted_text(
            "a" * 10,
            extractor="test",
            page_count=1,
            warnings=["önceki uyarı"],
            scanned_threshold=90,
        )
        assert result.warnings[0] == "önceki uyarı"
        assert len(result.warnings) == 2

    def test_the_container_is_immutable(self) -> None:
        result = build_extracted_text("Python", extractor="test")
        with pytest.raises((AttributeError, TypeError)):
            result.text = "başka"  # type: ignore[misc]


class TestPlainTextDecoding:
    def test_utf8_is_decoded_without_a_warning(self) -> None:
        result = extract_plain_text("Öğrenci İşleri şubesi".encode())
        assert result.text == "Öğrenci İşleri şubesi"
        assert result.warnings == ()
        assert result.extractor == EXTRACTOR_PLAIN_TEXT

    def test_a_utf8_bom_is_stripped(self) -> None:
        result = extract_plain_text("Python".encode("utf-8-sig"))
        assert result.text == "Python"

    def test_cp1254_bytes_from_a_turkish_windows_editor_are_decoded(self) -> None:
        original = "Ağustos ışığı, şirket içi eğitim ve çözüm"
        payload = original.encode("cp1254")
        # The point of the test: these bytes are not valid UTF-8.
        with pytest.raises(UnicodeDecodeError):
            payload.decode("utf-8")

        result = extract_plain_text(payload)
        assert result.text == original
        assert result.warnings == ()

    def test_undecodable_bytes_fall_back_to_latin1_with_a_warning(self) -> None:
        payload = b"\x81\x8d\x9e ham veri"
        result = extract_plain_text(payload)
        assert "ham veri" in result.text
        assert len(result.warnings) == 1
        assert "Latin-1" in result.warnings[0]

    def test_an_empty_payload_produces_empty_text(self) -> None:
        result = extract_plain_text(b"")
        assert result.text == ""
        assert result.character_count == 0


class TestDispatch:
    def test_a_pdf_upload_is_routed_to_the_pdf_reader(self, settings: Settings) -> None:
        upload = _upload(make_pdf("\n".join([_LINE] * 4)), DocumentFormat.PDF, "cv.pdf")
        result = extract_text(upload, settings)
        assert result.extractor == EXTRACTOR_PYMUPDF
        assert result.page_count == 1
        assert "FastAPI" in result.text

    def test_a_docx_upload_is_routed_to_the_docx_reader(self, settings: Settings) -> None:
        upload = _upload(make_docx(["ÖZET", _LINE]), DocumentFormat.DOCX, "cv.docx")
        result = extract_text(upload, settings)
        assert result.extractor == EXTRACTOR_PYTHON_DOCX
        assert result.text.splitlines() == ["ÖZET", _LINE]

    def test_a_txt_upload_is_routed_to_the_plain_text_reader(self, settings: Settings) -> None:
        upload = _upload(_LINE.encode("cp1254"), DocumentFormat.TXT, "ilan.txt")
        result = extract_text(upload, settings)
        assert result.extractor == EXTRACTOR_PLAIN_TEXT
        assert result.text == _LINE

    def test_the_dispatcher_returns_the_reader_result_unchanged(self, settings: Settings) -> None:
        content = make_docx(["ÖZET", _LINE])
        upload = _upload(content, DocumentFormat.DOCX, "cv.docx")
        assert isinstance(extract_text(upload, settings), ExtractedText)


class TestScannedRejection:
    def test_an_image_only_pdf_is_rejected(self, settings: Settings) -> None:
        upload = _upload(make_scanned_pdf(pages=2), DocumentFormat.PDF, "tarama.pdf")
        with pytest.raises(ScannedPdfError) as excinfo:
            extract_text(upload, settings)
        assert excinfo.value.code.value == "SCANNED_PDF_UNSUPPORTED"
        assert "OCR" in excinfo.value.message

    def test_a_sparse_but_usable_pdf_is_kept_with_only_a_warning(self, settings: Settings) -> None:
        # Three thin pages: below the per-page density threshold, but the whole
        # document still carries more than ``min_extracted_chars``.
        page_text = "Python FastAPI PostgreSQL Docker Kubernetes Git REST"
        assert len(page_text) < settings.scanned_pdf_chars_per_page
        content = make_pdf("\n".join([page_text] * 3), pages=3)
        result = extract_text(_upload(content, DocumentFormat.PDF, "seyrek.pdf"), settings)

        assert result.is_probably_scanned is True
        assert result.character_count >= settings.min_extracted_chars

    def test_a_txt_upload_is_never_rejected_as_scanned(self, settings: Settings) -> None:
        upload = _upload(b"kisa", DocumentFormat.TXT, "ilan.txt")
        result = extract_text(upload, settings)
        assert result.is_probably_scanned is False

    def test_the_rejection_threshold_follows_the_settings(self, settings: Settings) -> None:
        content = make_pdf("\n".join([_LINE] * 6))
        upload = _upload(content, DocumentFormat.PDF, "cv.pdf")

        assert extract_text(upload, settings).is_probably_scanned is False

        paranoid = settings.model_copy(
            update={"scanned_pdf_chars_per_page": 100_000, "min_extracted_chars": 100_000}
        )
        with pytest.raises(ScannedPdfError):
            extract_text(upload, paranoid)
