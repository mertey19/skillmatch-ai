"""Unit tests for :mod:`app.parsers.pdf_parser`.

Every fixture is synthesised with PyMuPDF at test time. The interesting cases
are the ones a real upload actually produces: several pages, Turkish
diacritics, a page whose text layer is missing, a password-protected file and a
byte string that only pretends to be a PDF.
"""

from __future__ import annotations

from typing import Any

import fitz
import pytest

from app.core.config import Settings
from app.core.exceptions import CorruptPdfError
from app.parsers import pdf_parser
from app.parsers.pdf_parser import extract_pdf_text
from app.parsers.text_extractor import EXTRACTOR_PYMUPDF, EXTRACTOR_PYPDF
from tests.fixtures.documents import make_pdf, make_scanned_pdf

_LONG_LINE = "Sipariş servisini FastAPI ile yeniden yazdım ve gecikmeyi düşürdüm."


def _encrypted_pdf() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text(fitz.Point(60, 80), "Gizli içerik " * 20, fontsize=10)
    payload: bytes = document.tobytes(
        encryption=fitz.PDF_ENCRYPT_AES_256,
        owner_pw="owner-secret",
        user_pw="user-secret",
    )
    document.close()
    return payload


class TestHappyPath:
    def test_single_page_text_is_extracted_verbatim(self) -> None:
        result = extract_pdf_text(make_pdf(f"{_LONG_LINE}\nPython, FastAPI, PostgreSQL"))
        assert "Python, FastAPI, PostgreSQL" in result.text
        assert result.page_count == 1
        assert result.extractor == EXTRACTOR_PYMUPDF

    def test_multi_page_pdf_returns_every_page_in_order(self) -> None:
        pages = [f"BÖLÜM {index}: {_LONG_LINE}" for index in range(1, 4)]
        result = extract_pdf_text(make_pdf("\n".join(pages), pages=3))
        assert result.page_count == 3
        positions = [result.text.index(f"BÖLÜM {index}") for index in (1, 2, 3)]
        assert positions == sorted(positions)

    def test_turkish_diacritics_survive_the_round_trip(self) -> None:
        text = f"Öğrenci İşleri şubesinde çalıştım, ığdır ve şırnak\n{_LONG_LINE}"
        result = extract_pdf_text(make_pdf(text))
        for word in ("Öğrenci", "İşleri", "çalıştım", "ığdır", "şırnak"):
            assert word in result.text

    def test_character_count_matches_the_returned_text(self) -> None:
        result = extract_pdf_text(make_pdf(f"{_LONG_LINE}\n{_LONG_LINE}"))
        assert result.character_count == len(result.text)

    def test_a_clean_document_produces_no_warnings(self) -> None:
        result = extract_pdf_text(make_pdf("\n".join([_LONG_LINE] * 4)))
        assert result.warnings == ()

    def test_pages_are_separated_by_a_paragraph_break(self) -> None:
        result = extract_pdf_text(make_pdf(f"{_LONG_LINE}\nİKİNCİ SAYFA BAŞLIĞI", pages=2))
        assert "\n\n" in result.text


class TestScannedDetection:
    def test_image_only_pdf_is_flagged_as_probably_scanned(self) -> None:
        result = extract_pdf_text(make_scanned_pdf(pages=2))
        assert result.is_probably_scanned is True
        assert result.character_count == 0
        assert result.page_count == 2

    def test_the_scanned_warning_names_the_measured_density(self) -> None:
        result = extract_pdf_text(make_scanned_pdf(pages=3))
        assert any("taranmış" in warning for warning in result.warnings)

    def test_a_text_rich_pdf_is_not_flagged(self) -> None:
        result = extract_pdf_text(make_pdf("\n".join([_LONG_LINE] * 6)))
        assert result.is_probably_scanned is False

    def test_the_threshold_comes_from_the_settings(self, settings: Settings) -> None:
        content = make_pdf("\n".join([_LONG_LINE] * 6))
        assert extract_pdf_text(content, settings).is_probably_scanned is False

        strict = settings.model_copy(update={"scanned_pdf_chars_per_page": 100_000})
        assert extract_pdf_text(content, strict).is_probably_scanned is True

    def test_a_missing_text_layer_on_one_page_only_warns(self) -> None:
        # One long unbroken line lands on page 1; page 2 gets no line at all.
        result = extract_pdf_text(make_pdf(_LONG_LINE * 4, pages=2))
        assert result.is_probably_scanned is False
        assert any("metin katmanı bulunamadı" in warning for warning in result.warnings)


class TestFailures:
    @pytest.mark.parametrize(
        "content",
        [
            b"%PDF-1.7 this is not really a pdf body",
            b"",
            b"\x00\x01\x02\x03",
            b"PK\x03\x04 a docx renamed to .pdf",
        ],
    )
    def test_unreadable_bytes_raise_corrupt_pdf(self, content: bytes) -> None:
        with pytest.raises(CorruptPdfError):
            extract_pdf_text(content)

    def test_a_truncated_but_real_pdf_raises_corrupt_pdf(self) -> None:
        truncated = make_pdf("\n".join([_LONG_LINE] * 4))[:400]
        with pytest.raises(CorruptPdfError):
            extract_pdf_text(truncated)

    def test_a_repairable_header_only_file_yields_zero_pages_and_a_warning(self) -> None:
        # MuPDF repairs a structurally broken file into an empty document rather
        # than refusing it; the reader must report that instead of pretending
        # it read something.
        result = extract_pdf_text(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer")
        assert result.page_count == 0
        assert result.text == ""
        assert result.is_probably_scanned is False
        assert pdf_parser._NO_PAGES_WARNING in result.warnings

    def test_password_protected_pdf_reports_the_password_message(self) -> None:
        with pytest.raises(CorruptPdfError) as excinfo:
            extract_pdf_text(_encrypted_pdf())
        assert "parola" in excinfo.value.message
        assert excinfo.value.code.value == "CORRUPT_PDF"

    def test_the_error_message_never_quotes_the_document(self) -> None:
        secret = "GIZLIPAROLA1234"
        with pytest.raises(CorruptPdfError) as excinfo:
            extract_pdf_text(f"%PDF-1.4 {secret}".encode())
        assert secret not in excinfo.value.message


class TestFallbackReader:
    """PyMuPDF and pypdf fail on different damage, so the second reader matters."""

    def test_pypdf_takes_over_when_pymupdf_refuses_the_file(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        content = make_pdf("\n".join([_LONG_LINE] * 4))

        def _boom(_: bytes) -> tuple[list[str], int]:
            raise RuntimeError("primary reader unavailable")

        monkeypatch.setattr(pdf_parser, "_extract_with_pymupdf", _boom)
        result = extract_pdf_text(content)

        assert result.extractor == EXTRACTOR_PYPDF
        assert "FastAPI" in result.text
        assert pdf_parser._FALLBACK_WARNING in result.warnings

    def test_both_readers_failing_raises_corrupt_pdf(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _boom(_: bytes) -> tuple[list[str], int]:
            raise RuntimeError("reader unavailable")

        monkeypatch.setattr(pdf_parser, "_extract_with_pymupdf", _boom)
        monkeypatch.setattr(pdf_parser, "_extract_with_pypdf", _boom)
        with pytest.raises(CorruptPdfError):
            extract_pdf_text(make_pdf("\n".join([_LONG_LINE] * 4)))

    def test_an_encrypted_file_is_not_retried_with_the_fallback(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []
        original = pdf_parser._extract_with_pypdf

        def _spy(content: bytes) -> Any:
            calls.append("pypdf")
            return original(content)

        monkeypatch.setattr(pdf_parser, "_extract_with_pypdf", _spy)
        with pytest.raises(CorruptPdfError):
            extract_pdf_text(_encrypted_pdf())
        assert calls == []
