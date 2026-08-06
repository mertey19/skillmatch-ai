"""Unit tests for :mod:`app.privacy.temp_file_manager`.

This is the only module allowed to put user content on disk, so the guarantee
under test is narrow and absolute: whatever happens inside the context manager,
the file is gone when it exits. Every fixture writes inside ``tmp_path``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.core.config import Settings, reset_settings_cache
from app.privacy.temp_file_manager import (
    MAX_SUFFIX_LENGTH,
    TEMP_SUBDIRECTORY,
    TempFileManager,
    _normalise_suffix,
)

_CONTENT = b"%PDF-1.7 sahte icerik"


@pytest.fixture
def manager(tmp_path: Path) -> TempFileManager:
    return TempFileManager(tmp_path)


class TestDirectory:
    def test_the_managed_directory_is_created_under_the_base(
        self, manager: TempFileManager, tmp_path: Path
    ) -> None:
        assert manager.directory == tmp_path / TEMP_SUBDIRECTORY
        assert manager.directory.is_dir()

    def test_a_second_manager_reuses_the_same_directory(self, tmp_path: Path) -> None:
        first = TempFileManager(tmp_path)
        second = TempFileManager(tmp_path)
        assert first.directory == second.directory
        assert second.directory.is_dir()

    def test_an_explicit_base_dir_wins_over_the_settings(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        other = tmp_path / "settings-root"
        monkeypatch.setenv("TEMP_DIR", str(other))
        reset_settings_cache()
        try:
            explicit = tmp_path / "explicit-root"
            assert TempFileManager(explicit).directory == explicit / TEMP_SUBDIRECTORY
        finally:
            monkeypatch.delenv("TEMP_DIR", raising=False)
            reset_settings_cache()

    def test_the_settings_temp_dir_is_used_when_no_base_is_given(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        configured = tmp_path / "configured-root"
        monkeypatch.setenv("TEMP_DIR", str(configured))
        reset_settings_cache()
        try:
            assert TempFileManager().directory == configured / TEMP_SUBDIRECTORY
        finally:
            monkeypatch.delenv("TEMP_DIR", raising=False)
            reset_settings_cache()
            assert Settings().temp_dir is None


class TestTemporaryFileLifecycle:
    def test_the_file_exists_with_the_content_inside_the_context(
        self, manager: TempFileManager
    ) -> None:
        with manager.temporary_file(_CONTENT, ".pdf") as path:
            assert path.is_file()
            assert path.read_bytes() == _CONTENT
            assert path.parent == manager.directory

    def test_the_file_is_gone_after_the_context(self, manager: TempFileManager) -> None:
        with manager.temporary_file(_CONTENT, ".pdf") as path:
            recorded = path
        assert not recorded.exists()
        assert list(manager.directory.iterdir()) == []

    def test_the_file_is_gone_when_the_body_raises(self, manager: TempFileManager) -> None:
        recorded: Path | None = None
        with (
            pytest.raises(ValueError, match="parser exploded"),
            manager.temporary_file(_CONTENT, ".docx") as path,
        ):
            recorded = path
            assert path.is_file()
            raise ValueError("parser exploded")

        assert recorded is not None
        assert not recorded.exists()
        assert list(manager.directory.iterdir()) == []

    def test_the_original_error_is_not_masked_by_the_cleanup(
        self, manager: TempFileManager
    ) -> None:
        with (
            pytest.raises(KeyError, match="ozgun-hata"),
            manager.temporary_file(_CONTENT, ".pdf"),
        ):
            raise KeyError("ozgun-hata")

    def test_a_body_that_deletes_the_file_itself_is_tolerated(
        self, manager: TempFileManager
    ) -> None:
        with manager.temporary_file(_CONTENT, ".pdf") as path:
            path.unlink()
        assert list(manager.directory.iterdir()) == []

    def test_two_files_never_collide(self, manager: TempFileManager) -> None:
        with (
            manager.temporary_file(b"bir", ".pdf") as first,
            manager.temporary_file(b"iki", ".pdf") as second,
        ):
            assert first != second
            assert first.read_bytes() == b"bir"
            assert second.read_bytes() == b"iki"

    def test_the_name_does_not_leak_the_original_document(self, manager: TempFileManager) -> None:
        with manager.temporary_file(b"Ahmet Yilmaz ozgecmisi", ".pdf") as path:
            assert "Ahmet" not in path.name
            assert path.suffix == ".pdf"
            assert len(path.stem) > 32

    def test_an_empty_payload_produces_an_empty_file(self, manager: TempFileManager) -> None:
        with manager.temporary_file(b"", ".txt") as path:
            assert path.read_bytes() == b""

    def test_a_large_payload_is_written_completely(self, manager: TempFileManager) -> None:
        payload = os.urandom(1024 * 512)
        with manager.temporary_file(payload, ".pdf") as path:
            assert path.read_bytes() == payload


class TestSuffixNormalisation:
    @pytest.mark.parametrize(
        ("given", "expected"),
        [
            (".pdf", ".pdf"),
            ("pdf", ".pdf"),
            ("..pdf", ".pdf"),
            (".p d f", ".pdf"),
            ("../../etc/passwd", ".etcpasswd"),
            ("", ""),
            ("...", ""),
            ("/", ""),
        ],
    )
    def test_a_caller_suffix_is_reduced_to_a_harmless_extension(
        self, given: str, expected: str
    ) -> None:
        assert _normalise_suffix(given) == expected

    def test_an_absurdly_long_suffix_is_cut(self) -> None:
        assert _normalise_suffix("a" * 200) == "." + "a" * MAX_SUFFIX_LENGTH

    def test_a_hostile_suffix_cannot_escape_the_directory(self, manager: TempFileManager) -> None:
        with manager.temporary_file(_CONTENT, "../../evil") as path:
            assert path.parent == manager.directory
            assert ".." not in path.name


class TestCleanupStale:
    def _age(self, path: Path, seconds: int) -> None:
        stamp = path.stat().st_mtime - seconds
        os.utime(path, (stamp, stamp))

    def test_an_artificially_old_file_is_removed(self, manager: TempFileManager) -> None:
        leftover = manager.directory / "crashed-run.pdf"
        leftover.write_bytes(_CONTENT)
        self._age(leftover, 7200)

        assert manager.cleanup_stale(3600) == 1
        assert not leftover.exists()

    def test_a_fresh_file_survives_the_sweep(self, manager: TempFileManager) -> None:
        fresh = manager.directory / "running.pdf"
        fresh.write_bytes(_CONTENT)

        assert manager.cleanup_stale(3600) == 0
        assert fresh.exists()

    def test_only_the_stale_files_are_counted_and_deleted(self, manager: TempFileManager) -> None:
        stale = []
        for index in range(3):
            path = manager.directory / f"old-{index}.pdf"
            path.write_bytes(_CONTENT)
            self._age(path, 10_000)
            stale.append(path)
        fresh = manager.directory / "new.pdf"
        fresh.write_bytes(_CONTENT)

        assert manager.cleanup_stale(3600) == 3
        assert all(not path.exists() for path in stale)
        assert fresh.exists()

    def test_a_zero_age_sweep_removes_everything_already_on_disk(
        self, manager: TempFileManager
    ) -> None:
        path = manager.directory / "leftover.pdf"
        path.write_bytes(_CONTENT)
        self._age(path, 1)

        assert manager.cleanup_stale(0) == 1

    def test_subdirectories_are_never_deleted(self, manager: TempFileManager) -> None:
        nested = manager.directory / "nested"
        nested.mkdir()
        self._age(nested, 10_000)

        assert manager.cleanup_stale(3600) == 0
        assert nested.is_dir()

    def test_an_empty_directory_sweeps_to_zero(self, manager: TempFileManager) -> None:
        assert manager.cleanup_stale(3600) == 0

    def test_a_missing_directory_is_reported_as_zero_rather_than_raising(
        self, manager: TempFileManager
    ) -> None:
        manager.directory.rmdir()
        assert manager.cleanup_stale(3600) == 0
