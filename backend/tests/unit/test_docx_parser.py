"""Unit tests for :mod:`app.parsers.docx_parser`.

Half the content of a real CV lives in layout tables, so the table walk — in
document order, into nested cells, without repeating a merged cell — is the
part that actually decides whether a section survives to the extractors.
"""

from __future__ import annotations

import io
import zipfile
from typing import Any

import docx
import fitz
import pytest
from docx.document import Document as DocxDocument

from app.core.exceptions import CorruptDocxError
from app.parsers import docx_parser
from app.parsers.docx_parser import extract_docx_text
from app.parsers.text_extractor import EXTRACTOR_PYTHON_DOCX
from tests.fixtures.documents import make_docx, make_zip


def _tiny_png() -> bytes:
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 4, 4), False)
    pixmap.clear_with(200)
    payload: bytes = pixmap.tobytes("png")
    return payload


def _document_bytes(document: DocxDocument) -> bytes:
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class TestParagraphs:
    def test_paragraphs_are_returned_in_document_order(self) -> None:
        result = extract_docx_text(make_docx(["ÖZET", "Backend geliştirici", "DENEYİM"]))
        assert result.text.splitlines() == ["ÖZET", "Backend geliştirici", "DENEYİM"]

    def test_the_extractor_is_reported_and_there_is_no_page_count(self) -> None:
        result = extract_docx_text(make_docx(["Tek satır"]))
        assert result.extractor == EXTRACTOR_PYTHON_DOCX
        assert result.page_count is None
        assert result.is_probably_scanned is False

    def test_blank_paragraphs_are_dropped(self) -> None:
        result = extract_docx_text(make_docx(["Bir", "", "   ", "İki"]))
        assert result.text.splitlines() == ["Bir", "İki"]

    def test_turkish_characters_survive(self) -> None:
        result = extract_docx_text(make_docx(["Öğrenci İşleri şubesi, ığdır"]))
        assert result.text == "Öğrenci İşleri şubesi, ığdır"

    def test_character_count_matches_the_text(self) -> None:
        result = extract_docx_text(make_docx(["Python", "FastAPI"]))
        assert result.character_count == len(result.text)


class TestTables:
    def test_every_table_cell_reaches_the_text(self) -> None:
        result = extract_docx_text(
            make_docx(
                ["ÖZET"],
                table_rows=[["DENEYİM", "Örnek A.Ş. 2021-2023"], ["EĞİTİM", "Hacettepe"]],
            )
        )
        lines = result.text.splitlines()
        assert lines == ["ÖZET", "DENEYİM", "Örnek A.Ş. 2021-2023", "EĞİTİM", "Hacettepe"]

    def test_one_line_per_cell_keeps_a_two_column_heading_standalone(self) -> None:
        result = extract_docx_text(make_docx([], table_rows=[["BECERİLER", "Python, SQL"]]))
        # The heading must not be glued to its content, or the section detector
        # would never see a short heading line.
        assert "BECERİLER" in result.text.splitlines()

    def test_a_merged_cell_is_read_exactly_once(self) -> None:
        document = docx.Document()
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Sol"
        table.cell(0, 1).text = "Sağ"
        table.cell(1, 0).merge(table.cell(1, 1))
        table.cell(1, 0).text = "BİRLEŞTİRİLMİŞ"

        text = extract_docx_text(_document_bytes(document)).text
        assert text.count("BİRLEŞTİRİLMİŞ") == 1

    def test_nested_tables_are_descended_into(self) -> None:
        document = docx.Document()
        outer = document.add_table(rows=1, cols=1)
        inner = outer.cell(0, 0).add_table(rows=1, cols=1)
        inner.cell(0, 0).text = "İÇ İÇE HÜCRE"

        result = extract_docx_text(_document_bytes(document))
        assert "İÇ İÇE HÜCRE" in result.text
        assert result.warnings == ()

    def test_pathological_nesting_stops_at_the_limit_and_says_so(self) -> None:
        document = docx.Document()
        table = document.add_table(rows=1, cols=1)
        cell = table.cell(0, 0)
        for depth in range(6):
            nested = cell.add_table(rows=1, cols=1)
            cell = nested.cell(0, 0)
            cell.text = f"SEVIYE{depth}"

        result = extract_docx_text(_document_bytes(document))
        # Everything down to _MAX_TABLE_DEPTH is kept; below it the cell is read
        # as flat text, which by definition cannot reach a deeper table. The
        # user is told that the tail may be missing instead of it vanishing
        # silently.
        assert result.text.splitlines() == ["SEVIYE0", "SEVIYE1", "SEVIYE2"]
        assert docx_parser._DEPTH_WARNING in result.warnings

    def test_a_table_that_cannot_be_read_is_skipped_with_a_warning(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _boom(self: Any, table: Any, depth: int) -> list[str]:
            raise RuntimeError("broken table")

        monkeypatch.setattr(docx_parser._DocxTextCollector, "_collect_table", _boom)
        result = extract_docx_text(
            make_docx(["ÖZET"], table_rows=[["DENEYİM", "Örnek A.Ş."]]),
        )
        assert "ÖZET" in result.text
        assert "DENEYİM" not in result.text
        assert any("tablo okunamadı" in warning for warning in result.warnings)


class TestHeaders:
    def test_a_header_that_defines_its_own_content_is_read_first(self) -> None:
        document = docx.Document()
        header = document.sections[0].header
        header.is_linked_to_previous = False
        header.paragraphs[0].text = "Aday A - aday.a@ornek-mail.com"
        document.add_paragraph("ÖZET")

        lines = extract_docx_text(_document_bytes(document)).text.splitlines()
        assert lines[0] == "Aday A - aday.a@ornek-mail.com"
        assert lines[1] == "ÖZET"

    def test_a_linked_header_is_not_repeated(self) -> None:
        document = docx.Document()
        document.add_paragraph("ÖZET")
        text = extract_docx_text(_document_bytes(document)).text
        assert text == "ÖZET"

    def test_an_unreadable_header_degrades_to_a_warning(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _boom(document: Any, collector: Any) -> list[str]:
            raise RuntimeError("header definition broken")

        monkeypatch.setattr(docx_parser, "_header_lines", _boom)
        result = extract_docx_text(make_docx(["ÖZET", "Backend geliştirici"]))
        assert "Backend geliştirici" in result.text
        assert docx_parser._HEADER_WARNING in result.warnings


class TestFailures:
    @pytest.mark.parametrize(
        "content",
        [
            b"",
            b"not a zip at all",
            b"%PDF-1.7 a pdf renamed to .docx",
        ],
    )
    def test_unopenable_bytes_raise_corrupt_docx(self, content: bytes) -> None:
        with pytest.raises(CorruptDocxError):
            extract_docx_text(content)

    def test_a_zip_without_the_word_part_raises_corrupt_docx(self) -> None:
        archive = make_zip({"hello.txt": b"merhaba", "data/notes.md": b"# not a docx"})
        with pytest.raises(CorruptDocxError) as excinfo:
            extract_docx_text(archive)
        assert excinfo.value.code.value == "CORRUPT_DOCX"

    def test_a_docx_with_a_shredded_document_part_raises_corrupt_docx(self) -> None:
        source = make_docx(["ÖZET"])
        buffer = io.BytesIO()
        with (
            zipfile.ZipFile(io.BytesIO(source)) as original,
            zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as damaged,
        ):
            for info in original.infolist():
                payload = original.read(info.filename)
                if info.filename == "word/document.xml":
                    payload = b"<w:document><this is not xml"
                damaged.writestr(info.filename, payload)
        with pytest.raises(CorruptDocxError):
            extract_docx_text(buffer.getvalue())

    def test_a_body_that_cannot_be_walked_raises_corrupt_docx(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        original = docx_parser._DocxTextCollector.collect

        def _collect(self: Any, container: Any, depth: int = 0) -> list[str]:
            if hasattr(container, "sections"):
                raise RuntimeError("body story broken")
            return list(original(self, container, depth))

        monkeypatch.setattr(docx_parser._DocxTextCollector, "collect", _collect)
        with pytest.raises(CorruptDocxError):
            extract_docx_text(make_docx(["ÖZET"]))

    def test_the_error_message_never_quotes_the_document(self) -> None:
        secret = "GIZLIICERIK9876"
        with pytest.raises(CorruptDocxError) as excinfo:
            extract_docx_text(f"PK\x03\x04{secret}".encode())
        assert secret not in excinfo.value.message


class TestImageOnlyDocument:
    def test_a_document_whose_content_is_only_a_picture_warns(self) -> None:
        document = docx.Document()
        document.add_picture(io.BytesIO(_tiny_png()))

        result = extract_docx_text(_document_bytes(document))
        assert result.text == ""
        assert docx_parser._IMAGE_ONLY_WARNING in result.warnings

    def test_a_document_with_a_picture_and_text_does_not_warn(self) -> None:
        document = docx.Document()
        document.add_paragraph("ÖZET")
        document.add_picture(io.BytesIO(_tiny_png()))

        result = extract_docx_text(_document_bytes(document))
        assert "ÖZET" in result.text
        assert docx_parser._IMAGE_ONLY_WARNING not in result.warnings
