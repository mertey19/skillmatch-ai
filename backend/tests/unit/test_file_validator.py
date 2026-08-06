"""Unit tests for :mod:`app.privacy.file_validator`.

Every hostile shape the validator exists for is built here from real bytes: a
PDF wearing a ``.docx`` name, a traversal file name, a ZIP that is not a DOCX,
an archive entry that escapes the extraction root, and an archive part that
expands far beyond its compressed size.
"""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest

from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    EmptyFileError,
    FileSignatureMismatchError,
    FileTooLargeError,
    UnsafeFileNameError,
    UnsupportedFileTypeError,
)
from app.domain.enums import DocumentFormat
from app.privacy.file_validator import (
    MAX_SAFE_NAME_LENGTH,
    MAX_ZIP_ENTRIES,
    RATIO_CHECK_MIN_BYTES,
    FileValidator,
)
from tests.fixtures.documents import make_docx, make_pdf, make_zip

_PDF = make_pdf("Sipariş servisini FastAPI ile yazdım.\n" * 4)
_DOCX = make_docx(["ÖZET", "Backend geliştirici"])
_DOCX_PART = "word/document.xml"


@pytest.fixture
def validator(settings: Settings) -> FileValidator:
    return FileValidator(settings)


def _repack_docx(extra: dict[str, bytes]) -> bytes:
    """A genuine DOCX with additional archive entries bolted on."""
    buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(_DOCX)) as source,
        zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for info in source.infolist():
            target.writestr(info.filename, source.read(info.filename))
        for name, payload in extra.items():
            target.writestr(name, payload)
    return buffer.getvalue()


def _reason(error: AppError) -> str:
    assert error.details is not None
    return str(error.details["reason"])


class TestAcceptedUploads:
    def test_a_real_pdf_cv_is_accepted(self, validator: FileValidator) -> None:
        upload = validator.validate_cv("Aday A CV.pdf", _PDF)
        assert upload.document_format is DocumentFormat.PDF
        assert upload.safe_name == "Aday A CV.pdf"
        assert upload.size_bytes == len(_PDF)
        assert upload.content == _PDF

    def test_a_real_docx_cv_is_accepted(self, validator: FileValidator) -> None:
        upload = validator.validate_cv("cv.docx", _DOCX)
        assert upload.document_format is DocumentFormat.DOCX

    def test_the_extension_comparison_is_case_insensitive(self, validator: FileValidator) -> None:
        assert validator.validate_cv("CV.PDF", _PDF).document_format is DocumentFormat.PDF

    def test_a_txt_job_posting_in_cp1254_is_accepted(self, validator: FileValidator) -> None:
        upload = validator.validate_job_file("ilan.txt", "İş ilanı metni".encode("cp1254"))
        assert upload.document_format is DocumentFormat.TXT

    def test_a_matching_content_type_is_accepted(self, validator: FileValidator) -> None:
        upload = validator.validate_cv("cv.pdf", _PDF, "application/pdf; charset=binary")
        assert upload.document_format is DocumentFormat.PDF

    def test_an_unknown_content_type_is_ignored_rather_than_fatal(
        self, validator: FileValidator
    ) -> None:
        # Browsers routinely send application/octet-stream for a real PDF.
        upload = validator.validate_cv("cv.pdf", _PDF, "application/octet-stream")
        assert upload.document_format is DocumentFormat.PDF


class TestFormatPolicy:
    def test_an_executable_is_rejected_as_an_unsupported_type(
        self, validator: FileValidator
    ) -> None:
        with pytest.raises(UnsupportedFileTypeError) as excinfo:
            validator.validate_cv("virus.exe", b"MZ\x90\x00")
        assert _reason(excinfo.value) == "unsupported_extension"
        assert excinfo.value.details is not None
        assert excinfo.value.details["extension"] == ".exe"

    def test_a_txt_cv_is_rejected_but_a_txt_job_posting_is_not(
        self, validator: FileValidator
    ) -> None:
        with pytest.raises(UnsupportedFileTypeError):
            validator.validate_cv("cv.txt", b"duz metin")
        accepted = validator.validate_job_file("ilan.txt", b"duz metin")
        assert accepted.document_format is DocumentFormat.TXT
        assert accepted.size_bytes == len(b"duz metin")

    def test_a_missing_extension_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(UnsupportedFileTypeError):
            validator.validate_cv("cv", _PDF)

    def test_a_declared_type_contradicting_the_extension_is_a_mismatch(
        self, validator: FileValidator
    ) -> None:
        docx_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.pdf", _PDF, docx_mime)
        assert _reason(excinfo.value) == "content_type_extension_mismatch"


class TestSizeAndEmptiness:
    def test_an_empty_upload_is_rejected_before_anything_else(
        self, validator: FileValidator
    ) -> None:
        with pytest.raises(EmptyFileError) as excinfo:
            validator.validate_cv("../../etc/passwd", b"")
        # Emptiness wins over the unsafe name: the order is fixed on purpose.
        assert _reason(excinfo.value) == "empty_content"

    def test_an_oversized_cv_is_rejected_with_both_numbers(self, settings: Settings) -> None:
        tightened = FileValidator(settings.model_copy(update={"max_cv_file_size_mb": 0.001}))
        with pytest.raises(FileTooLargeError) as excinfo:
            tightened.validate_cv("cv.pdf", _PDF)
        details = excinfo.value.details
        assert details is not None
        assert details["size_bytes"] == len(_PDF)
        assert details["max_bytes"] == 1048
        assert details["size_bytes"] > details["max_bytes"]

    def test_the_job_limit_is_separate_from_the_cv_limit(self, settings: Settings) -> None:
        tightened = FileValidator(
            settings.model_copy(update={"max_cv_file_size_mb": 8.0, "max_job_file_size_mb": 0.001})
        )
        assert tightened.validate_cv("cv.pdf", _PDF).size_bytes == len(_PDF)
        with pytest.raises(FileTooLargeError):
            tightened.validate_job_file("ilan.pdf", _PDF)

    def test_a_file_exactly_on_the_limit_is_accepted(self, settings: Settings) -> None:
        limit_mb = len(_PDF) / (1024 * 1024)
        exact = FileValidator(settings.model_copy(update={"max_cv_file_size_mb": limit_mb}))
        assert exact.validate_cv("cv.pdf", _PDF).size_bytes == len(_PDF)


class TestFileNames:
    def test_a_traversal_name_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(UnsafeFileNameError) as excinfo:
            validator.validate_cv("../../etc/passwd", _PDF)
        assert _reason(excinfo.value) == "path_traversal"

    def test_a_windows_traversal_name_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(UnsafeFileNameError):
            validator.validate_cv("..\\..\\Windows\\System32\\cv.pdf", _PDF)

    def test_a_look_alike_separator_is_normalised_before_the_check(
        self, validator: FileValidator
    ) -> None:
        # U+FF0F FULLWIDTH SOLIDUS collapses onto "/" under NFKC.
        with pytest.raises(UnsafeFileNameError) as excinfo:
            validator.validate_cv("cv\uff0f..\uff0fpasswd.pdf", _PDF)
        assert _reason(excinfo.value) == "path_traversal"

    def test_a_bare_path_separator_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(UnsafeFileNameError) as excinfo:
            validator.validate_cv("belgeler/cv.pdf", _PDF)
        assert _reason(excinfo.value) == "path_separator"

    def test_a_drive_letter_prefix_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(UnsafeFileNameError):
            validator.validate_cv("C:cv.pdf", _PDF)

    def test_a_control_character_in_the_name_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(UnsafeFileNameError) as excinfo:
            validator.validate_cv("cv\u202e fdp.pdf", _PDF)
        assert _reason(excinfo.value) == "control_characters"

    @pytest.mark.parametrize("name", ["con.pdf", "NUL.pdf", "com1.pdf", "LPT9.pdf"])
    def test_reserved_windows_device_names_are_rejected(
        self, validator: FileValidator, name: str
    ) -> None:
        with pytest.raises(UnsafeFileNameError) as excinfo:
            validator.validate_cv(name, _PDF)
        assert _reason(excinfo.value) == "reserved_device_name"

    @pytest.mark.parametrize("name", [None, "", "   "])
    def test_a_missing_name_is_rejected(self, validator: FileValidator, name: str | None) -> None:
        with pytest.raises(UnsafeFileNameError) as excinfo:
            validator.validate_cv(name, _PDF)
        assert _reason(excinfo.value) == "missing_filename"

    def test_exotic_punctuation_is_replaced_not_rejected(self, validator: FileValidator) -> None:
        upload = validator.validate_cv("my＠cv;v2.pdf", _PDF)
        assert upload.safe_name == "my_cv_v2.pdf"

    def test_turkish_letters_survive_in_the_safe_name(self, validator: FileValidator) -> None:
        assert validator.validate_cv("Özgeçmiş.pdf", _PDF).safe_name == "Özgeçmiş.pdf"

    def test_a_very_long_name_is_truncated_but_keeps_its_extension(
        self, validator: FileValidator
    ) -> None:
        upload = validator.validate_cv("a" * 300 + ".pdf", _PDF)
        assert len(upload.safe_name) == MAX_SAFE_NAME_LENGTH
        assert upload.safe_name.endswith(".pdf")

    def test_a_name_that_sanitises_away_to_nothing_is_rejected(
        self, validator: FileValidator
    ) -> None:
        with pytest.raises(UnsafeFileNameError) as excinfo:
            validator.validate_cv("  . .  ", _PDF)
        assert _reason(excinfo.value) == "empty_after_sanitisation"


class TestSignatureVerification:
    def test_pdf_bytes_wearing_a_docx_name_are_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", _PDF)
        assert _reason(excinfo.value) == "zip_magic_missing"

    def test_docx_bytes_wearing_a_pdf_name_are_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.pdf", _DOCX)
        assert _reason(excinfo.value) == "pdf_magic_missing"

    def test_html_pretending_to_be_a_pdf_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(FileSignatureMismatchError):
            validator.validate_cv("cv.pdf", b"<html><body>merhaba</body></html>")

    def test_the_rejection_never_echoes_the_file_name(self, validator: FileValidator) -> None:
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("Ahmet Yilmaz Ozgecmis.docx", _PDF)
        assert "Ahmet" not in excinfo.value.message
        assert excinfo.value.details is not None
        assert "Ahmet" not in str(excinfo.value.details)


class TestDocxArchiveGuards:
    def test_a_plain_zip_without_the_word_part_is_rejected(self, validator: FileValidator) -> None:
        archive = make_zip({"readme.txt": b"merhaba", "data/notes.md": b"# hayir"})
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", archive)
        assert _reason(excinfo.value) == "docx_part_missing"

    def test_a_zip_with_a_broken_central_directory_is_rejected(
        self, validator: FileValidator
    ) -> None:
        broken = _DOCX[:-8]
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", broken)
        assert _reason(excinfo.value) == "zip_unreadable"

    @pytest.mark.parametrize(
        "entry_name",
        ["../../etc/passwd", "/etc/shadow", "a/../../b.txt", "C:/Windows/evil.dll"],
    )
    def test_a_zip_slip_entry_is_rejected(self, validator: FileValidator, entry_name: str) -> None:
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", _repack_docx({entry_name: b"payload"}))
        assert _reason(excinfo.value) == "zip_slip"

    def test_a_single_hugely_expanding_part_is_rejected(self, validator: FileValidator) -> None:
        bomb = b"\x00" * (RATIO_CHECK_MIN_BYTES * 16)
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", _repack_docx({"payload.bin": bomb}))
        assert _reason(excinfo.value) == "zip_entry_ratio"

    def test_many_small_but_absurdly_compressible_parts_are_rejected(
        self, validator: FileValidator
    ) -> None:
        # Each part sits just under the per-entry ratio check, so only the
        # archive-wide ratio can catch this shape.
        parts = {f"part{index}.bin": b"\x00" * RATIO_CHECK_MIN_BYTES for index in range(200)}
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", _repack_docx(parts))
        assert _reason(excinfo.value) == "zip_total_ratio"

    def test_an_archive_with_thousands_of_entries_is_rejected(
        self, validator: FileValidator
    ) -> None:
        parts = {f"p{index}.bin": b"x" for index in range(MAX_ZIP_ENTRIES + 1)}
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", _repack_docx(parts))
        assert _reason(excinfo.value) == "zip_entry_count"

    def test_an_encrypted_archive_entry_is_rejected(self, validator: FileValidator) -> None:
        data = bytearray(_DOCX)
        cursor = data.find(b"PK\x01\x02")
        while cursor >= 0:
            data[cursor + 8 : cursor + 10] = b"\x01\x00"  # general purpose bit 0
            cursor = data.find(b"PK\x01\x02", cursor + 4)

        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", bytes(data))
        assert _reason(excinfo.value) == "zip_encrypted"

    def test_an_empty_document_part_is_rejected(self, validator: FileValidator) -> None:
        buffer = io.BytesIO()
        with (
            zipfile.ZipFile(io.BytesIO(_DOCX)) as source,
            zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target,
        ):
            for info in source.infolist():
                payload = b"" if info.filename == _DOCX_PART else source.read(info.filename)
                target.writestr(info.filename, payload)

        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", buffer.getvalue())
        assert _reason(excinfo.value) == "docx_part_empty"

    def test_a_document_part_that_cannot_be_decompressed_is_rejected(
        self, validator: FileValidator
    ) -> None:
        # The central directory still advertises the part, but its local header
        # disagrees, so the actual read fails. A header alone must never be
        # enough to get a part accepted.
        data = bytearray(_DOCX)
        position = data.find(_DOCX_PART.encode())
        data[position : position + len(_DOCX_PART)] = b"word/document.zzz"

        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_cv("cv.docx", bytes(data))
        assert _reason(excinfo.value) == "docx_part_unreadable"


class TestPlainTextVerification:
    def test_a_nul_byte_disqualifies_a_text_upload(self, validator: FileValidator) -> None:
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_job_file("ilan.txt", b"merhaba\x00dunya")
        assert _reason(excinfo.value) == "text_contains_nul"

    def test_a_binary_blob_named_txt_is_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_job_file("ilan.txt", b"\x01\x02\x03\x04" * 64 + b"metin")
        assert _reason(excinfo.value) == "text_control_characters"

    def test_bytes_in_no_supported_encoding_are_rejected(self, validator: FileValidator) -> None:
        with pytest.raises(FileSignatureMismatchError) as excinfo:
            validator.validate_job_file("ilan.txt", b"\x81\x8d\x9e ham veri")
        assert _reason(excinfo.value) == "text_undecodable"

    def test_tabs_and_newlines_are_normal_text(self, validator: FileValidator) -> None:
        upload = validator.validate_job_file("ilan.txt", b"bir\tiki\r\nuc\n")
        assert upload.document_format is DocumentFormat.TXT


class TestLoggingHygiene:
    def test_no_rejection_log_record_carries_the_file_name(
        self, validator: FileValidator, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level("WARNING", logger="app.privacy.file_validator")
        with pytest.raises(UnsafeFileNameError):
            validator.validate_cv("../Ayse Kaya Ozgecmis 1990.pdf", _PDF, None)

        assert caplog.records, "the rejection must be logged"
        for record in caplog.records:
            payload: dict[str, Any] = record.__dict__
            assert "Ayse" not in record.getMessage()
            assert not any("Ayse" in str(value) for value in payload.values())
