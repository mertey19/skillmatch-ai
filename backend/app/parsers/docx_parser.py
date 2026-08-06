"""DOCX text extraction that keeps document order and table content.

Real CVs put half their content inside layout tables (Europass templates nest
them several levels deep), so a paragraph-only reader silently loses whole
sections. This module walks the story in document order, descends into table
cells, and reads the section headers where the contact block usually lives.
"""

# The user-facing warnings below are Turkish and legitimately contain the
# dotless "i", which RUF001 reports as confusable with ASCII "i".

from __future__ import annotations

import io
import time
from collections.abc import Iterator
from typing import Protocol

import docx
from docx.document import Document as DocxDocument
from docx.oxml.table import CT_Tc
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.core.exceptions import CorruptDocxError
from app.core.logging import get_logger
from app.parsers.text_extractor import (
    EXTRACTOR_PYTHON_DOCX,
    ExtractedText,
    build_extracted_text,
)

logger = get_logger(__name__)

#: Guard against pathologically nested layout tables. Four levels covers every
#: template seen in practice; deeper cells are read as flat text.
_MAX_TABLE_DEPTH = 4

_HEADER_WARNING = "Belge üst bilgileri okunamadı; içerik bunlar olmadan işlendi."
_DEPTH_WARNING = (
    "İç içe tablo derinliği sınırı aşıldı; en derindeki tablo içerikleri kısmen alınmış olabilir."
)
_IMAGE_ONLY_WARNING = "Belgeden metin çıkarılamadı; içerik büyük olasılıkla görsel olarak gömülmüş."


class _StoryContainer(Protocol):
    """Anything python-docx can iterate as an ordered paragraph/table story."""

    def iter_inner_content(self) -> Iterator[Paragraph | Table]: ...


class _DocxTextCollector:
    """Collects the visible text of a DOCX story in document order.

    Instances are single-use: they remember which table cells were already
    read so that merged cells -- which python-docx reports once per grid
    position they span -- do not duplicate their text. The seen-set holds the
    ``w:tc`` elements themselves rather than their ``id()``: lxml proxies are
    created on demand, so an id would be recycled once a proxy is collected
    and a later cell would be silently dropped.
    """

    def __init__(self, max_table_depth: int = _MAX_TABLE_DEPTH) -> None:
        self._max_table_depth = max_table_depth
        self._seen_cells: set[CT_Tc] = set()
        self.depth_limit_reached = False
        self.unreadable_tables = 0

    def collect(self, container: _StoryContainer, depth: int = 0) -> list[str]:
        """Return the non-empty text lines of ``container``, tables included."""
        lines: list[str] = []
        for block in container.iter_inner_content():
            if isinstance(block, Paragraph):
                text = block.text.strip()
                if text:
                    lines.append(text)
                continue
            try:
                lines.extend(self._collect_table(block, depth))
            except Exception as error:  # noqa: BLE001 - one bad table must not fail the CV
                self.unreadable_tables += 1
                logger.warning("docx_table_skipped", extra={"error_type": type(error).__name__})
        return lines

    def _collect_table(self, table: Table, depth: int) -> list[str]:
        """Read a table cell by cell, one line per cell.

        Emitting one line per cell rather than joining a row keeps two-column
        layout tables ("DENEYİM" | the actual entries) readable for the
        section detector, which looks for short standalone heading lines.
        """
        lines: list[str] = []
        for row in table.rows:
            for cell in row.cells:
                element = cell._tc
                if element in self._seen_cells:
                    continue
                self._seen_cells.add(element)
                if depth + 1 >= self._max_table_depth:
                    self.depth_limit_reached = True
                    text = cell.text.strip()
                    if text:
                        lines.append(text)
                    continue
                lines.extend(self.collect(cell, depth + 1))
        return lines


def _header_lines(document: DocxDocument, collector: _DocxTextCollector) -> list[str]:
    """Return the text of every header that defines its own content.

    Headers linked to the previous section carry no definition of their own,
    so skipping them avoids repeating the same contact block once per section.
    """
    lines: list[str] = []
    seen: set[str] = set()
    for section in document.sections:
        for header in (section.first_page_header, section.header, section.even_page_header):
            if header.is_linked_to_previous:
                continue
            for line in collector.collect(header):
                if line not in seen:
                    seen.add(line)
                    lines.append(line)
    return lines


def extract_docx_text(content: bytes) -> ExtractedText:
    """Extract the text of a DOCX upload, including tables and headers.

    Raises :class:`CorruptDocxError` when the package cannot be opened or its
    main story cannot be walked; smaller problems (an unreadable table, an
    unreadable header) degrade into warnings instead of losing the document.
    """
    started = time.perf_counter()
    try:
        document = docx.Document(io.BytesIO(content))
    except Exception as error:
        logger.warning("docx_open_failed", extra={"error_type": type(error).__name__})
        raise CorruptDocxError() from error

    notes: list[str] = []
    collector = _DocxTextCollector()

    try:
        header_lines = _header_lines(document, collector)
    except Exception as error:  # noqa: BLE001 - headers are a bonus, not a requirement
        logger.warning("docx_header_read_failed", extra={"error_type": type(error).__name__})
        header_lines = []
        notes.append(_HEADER_WARNING)

    try:
        body_lines = collector.collect(document)
    except Exception as error:
        logger.warning("docx_body_read_failed", extra={"error_type": type(error).__name__})
        raise CorruptDocxError() from error

    if collector.depth_limit_reached:
        notes.append(_DEPTH_WARNING)
    if collector.unreadable_tables:
        notes.append(
            f"{collector.unreadable_tables} tablo okunamadı ve atlandı; "
            "bu tablolardaki bilgiler analize dahil edilmedi."
        )

    lines = header_lines + body_lines
    if not lines and len(document.inline_shapes) > 0:
        notes.append(_IMAGE_ONLY_WARNING)

    result = build_extracted_text("\n".join(lines), extractor=EXTRACTOR_PYTHON_DOCX, warnings=notes)
    logger.info(
        "docx_text_extracted",
        extra={
            "extractor": EXTRACTOR_PYTHON_DOCX,
            "line_count": len(lines),
            "header_line_count": len(header_lines),
            "character_count": result.character_count,
            "unreadable_tables": collector.unreadable_tables,
            "duration_ms": int((time.perf_counter() - started) * 1000),
        },
    )
    return result
