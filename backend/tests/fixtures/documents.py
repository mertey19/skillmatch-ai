"""Programmatic binary fixtures: PDF and DOCX files built at test time.

Nothing here is committed as a blob. PDFs are synthesised with PyMuPDF and
DOCX packages with ``python-docx`` so the suite stays reviewable and every
fixture can be tuned from code.

The PDF writer embeds Bitstream Vera Sans (shipped with ``reportlab``, which is
already a hard dependency of the backend) because the PDF base-14 fonts cannot
encode ``ş``, ``ğ`` or ``İ`` — a Turkish fixture written with ``helv`` would
round-trip as mojibake and every Turkish assertion would be meaningless.
"""

from __future__ import annotations

import io
import textwrap
import zipfile
from pathlib import Path

import docx
import fitz
import reportlab

__all__ = [
    "PAGE_HEIGHT",
    "PAGE_WIDTH",
    "make_docx",
    "make_docx_with_entry",
    "make_pdf",
    "make_scanned_pdf",
    "make_zip",
]

#: A4 in PostScript points, the default PyMuPDF page size.
PAGE_WIDTH = 595.0
PAGE_HEIGHT = 842.0
_MARGIN = 50.0
#: Font sizes tried in order until the page's lines fit vertically.
_FONT_SIZES = (10.0, 9.0, 8.0, 7.0, 6.0, 5.0)
#: Rough average glyph width of Vera Sans as a fraction of the font size.
_AVERAGE_GLYPH_RATIO = 0.52
_LINE_SPACING = 1.35
_FONT_ALIAS = "F0"

_VERA_TTF = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"


def _wrap(lines: list[str], font_size: float) -> list[str]:
    """Hard-wrap ``lines`` to the usable page width at ``font_size``."""
    usable = PAGE_WIDTH - 2 * _MARGIN
    width = max(8, int(usable / (font_size * _AVERAGE_GLYPH_RATIO)))
    wrapped: list[str] = []
    for line in lines:
        if not line.strip():
            wrapped.append("")
            continue
        wrapped.extend(textwrap.wrap(line, width=width) or [""])
    return wrapped


def _fits(wrapped: list[str], font_size: float) -> bool:
    usable = PAGE_HEIGHT - 2 * _MARGIN
    return len(wrapped) * font_size * _LINE_SPACING <= usable


def _split_pages(text: str, pages: int) -> list[list[str]]:
    """Cut ``text`` into ``pages`` contiguous, roughly equal line blocks."""
    lines = text.split("\n")
    size, remainder = divmod(len(lines), pages)
    blocks: list[list[str]] = []
    cursor = 0
    for index in range(pages):
        take = size + (1 if index < remainder else 0)
        blocks.append(lines[cursor : cursor + take])
        cursor += take
    return blocks


def make_pdf(text: str, pages: int = 1) -> bytes:
    """Render ``text`` into a real PDF carrying a text layer.

    ``text`` is split across ``pages`` contiguous blocks, so a multi-page
    fixture genuinely holds different content on each page. Lines are wrapped
    to the page width and the font is shrunk until the block fits, so nothing
    silently falls off the canvas.

    Note for callers: the extractor flags a PDF as *probably scanned* below
    ``Settings.scanned_pdf_chars_per_page`` (90) characters per page, so pass
    enough text per page unless that is what the test is after.
    """
    if pages < 1:
        raise ValueError("pages must be >= 1")

    document = fitz.open()
    try:
        for block in _split_pages(text, pages):
            page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            page.insert_font(fontname=_FONT_ALIAS, fontfile=str(_VERA_TTF))
            for font_size in _FONT_SIZES:
                wrapped = _wrap(block, font_size)
                if _fits(wrapped, font_size) or font_size == _FONT_SIZES[-1]:
                    break
            else:  # pragma: no cover - the loop always breaks
                raise RuntimeError("unreachable")
            page.insert_text(
                fitz.Point(_MARGIN, _MARGIN + font_size),
                "\n".join(wrapped),
                fontname=_FONT_ALIAS,
                fontsize=font_size,
                lineheight=_LINE_SPACING,
            )
        return bytes(document.tobytes())
    finally:
        document.close()


def make_scanned_pdf(pages: int = 2) -> bytes:
    """Build a PDF whose pages carry drawn shapes and no text layer at all."""
    if pages < 1:
        raise ValueError("pages must be >= 1")
    document = fitz.open()
    try:
        for index in range(pages):
            page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            outer = fitz.Rect(_MARGIN, _MARGIN, PAGE_WIDTH - _MARGIN, PAGE_HEIGHT - _MARGIN)
            page.draw_rect(outer, color=(0.1, 0.1, 0.1), fill=(0.85, 0.85, 0.85), width=1.5)
            inner = fitz.Rect(
                _MARGIN * 2,
                _MARGIN * 2 + index * 10,
                PAGE_WIDTH - _MARGIN * 2,
                _MARGIN * 2 + 120 + index * 10,
            )
            page.draw_rect(inner, color=(0.2, 0.2, 0.2), fill=(0.55, 0.55, 0.55), width=1.0)
        return bytes(document.tobytes())
    finally:
        document.close()


def make_docx(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    """Build a DOCX package with ``paragraphs`` and one optional table."""
    document = docx.Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table_rows:
        columns = max(len(row) for row in table_rows)
        table = document.add_table(rows=len(table_rows), cols=columns)
        for row_index, row in enumerate(table_rows):
            for column_index, value in enumerate(row):
                table.cell(row_index, column_index).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_zip(entries: dict[str, bytes], *, compress: bool = True) -> bytes:
    """Build an arbitrary ZIP archive; used for the not-a-DOCX cases."""
    mode = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", mode) as archive:
        for name, payload in entries.items():
            archive.writestr(name, payload)
    return buffer.getvalue()


def make_docx_with_entry(name: str, payload: bytes, *, keep_real_parts: bool = True) -> bytes:
    """Return a DOCX package with one extra (possibly hostile) archive entry.

    ``keep_real_parts`` copies every part of a genuine minimal DOCX first, so
    the resulting archive is rejected for the injected entry alone rather than
    for being an incomplete package.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if keep_real_parts:
            source = zipfile.ZipFile(io.BytesIO(make_docx(["Merhaba"])))
            with source:
                for info in source.infolist():
                    archive.writestr(info.filename, source.read(info.filename))
        archive.writestr(name, payload)
    return buffer.getvalue()
