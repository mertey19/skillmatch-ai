"""Short-lived scratch files for parsers that insist on a real path.

Uploads are held in memory wherever possible; a few third-party parsers only
accept a file name, and this manager is the single place allowed to put user
content on disk. Every file lives in a dedicated subdirectory, gets an
unguessable name, is created with owner-only permissions where the platform
supports them, and is unlinked in a ``finally`` block even when the parser
raised. Clean-up never masks the original failure: only a missing file is
silently accepted, anything else is logged and the real error keeps
propagating.
"""

from __future__ import annotations

import contextlib
import os
import secrets
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

#: Subdirectory created inside the temp root so a sweep can never touch
#: unrelated files belonging to other processes.
TEMP_SUBDIRECTORY = "cv-job-matcher"
#: Owner-only permissions for the directory and the files inside it.
DIRECTORY_MODE = 0o700
FILE_MODE = 0o600
#: Random bytes used for the file name prefix.
NAME_TOKEN_BYTES = 16
#: Longest suffix accepted; a suffix is a hint for the parser, not a name.
MAX_SUFFIX_LENGTH = 16
#: Default age above which :meth:`TempFileManager.cleanup_stale` deletes.
DEFAULT_STALE_SECONDS = 3600


class TempFileManager:
    """Creates and destroys the process' scratch files.

    ``base_dir`` is resolved once at construction: the explicit argument wins,
    then ``settings.temp_dir``, then the platform temp directory.
    """

    def __init__(self, base_dir: str | Path | None = None) -> None:
        root = _resolve_root(base_dir)
        self._directory = root / TEMP_SUBDIRECTORY
        self._directory.mkdir(parents=True, exist_ok=True)
        _restrict_permissions(self._directory, DIRECTORY_MODE)

    @property
    def directory(self) -> Path:
        """The directory every scratch file of this manager lives in."""
        return self._directory

    @contextlib.contextmanager
    def temporary_file(self, content: bytes, suffix: str) -> Iterator[Path]:
        """Write ``content`` to a private file and remove it on the way out."""
        descriptor, raw_path = tempfile.mkstemp(
            prefix=f"{secrets.token_hex(NAME_TOKEN_BYTES)}-",
            suffix=_normalise_suffix(suffix),
            dir=self._directory,
        )
        path = Path(raw_path)
        try:
            _write_all(descriptor, content)
        except OSError:
            _remove(path)
            raise
        _restrict_permissions(path, FILE_MODE)
        try:
            yield path
        finally:
            _remove(path)

    def cleanup_stale(self, older_than_seconds: int = DEFAULT_STALE_SECONDS) -> int:
        """Delete files left behind by a crash and return how many went away.

        A sweep is best effort: an entry that cannot be inspected or deleted is
        logged as a warning and skipped, because failing here would hide the
        request that actually matters.
        """
        cutoff = time.time() - max(0, older_than_seconds)
        try:
            entries = sorted(self._directory.iterdir())
        except OSError as exc:
            logger.warning(
                "temp_directory_listing_failed", extra={"error_type": type(exc).__name__}
            )
            return 0

        removed = 0
        for entry in entries:
            try:
                if not entry.is_file() or entry.stat().st_mtime > cutoff:
                    continue
            except FileNotFoundError:
                continue
            except OSError as exc:
                logger.warning(
                    "temp_file_inspection_failed", extra={"error_type": type(exc).__name__}
                )
                continue
            if _remove(entry):
                removed += 1

        if removed:
            logger.info("temp_files_cleaned", extra={"removed": removed})
        return removed


def _resolve_root(base_dir: str | Path | None) -> Path:
    if base_dir is not None:
        return Path(base_dir)
    configured = get_settings().temp_dir
    if configured:
        return Path(configured)
    return Path(tempfile.gettempdir())


def _normalise_suffix(suffix: str) -> str:
    """Reduce a caller supplied suffix to a harmless ``.ext`` form."""
    cleaned = "".join(char for char in suffix if char.isalnum() or char == ".").strip(".")
    if not cleaned:
        return ""
    return f".{cleaned[:MAX_SUFFIX_LENGTH]}"


def _write_all(descriptor: int, content: bytes) -> None:
    """Write the whole buffer to ``descriptor`` and always close it."""
    try:
        written = 0
        while written < len(content):
            written += os.write(descriptor, content[written:])
    finally:
        os.close(descriptor)


def _restrict_permissions(path: Path, mode: int) -> None:
    """Tighten permissions where the platform has POSIX semantics."""
    if os.name != "posix":
        return
    try:
        path.chmod(mode)
    except OSError as exc:
        logger.warning("temp_permission_hardening_failed", extra={"error_type": type(exc).__name__})


def _remove(path: Path) -> bool:
    """Unlink ``path``; a file that is already gone is not an error."""
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError as exc:
        logger.warning("temp_file_removal_failed", extra={"error_type": type(exc).__name__})
        return False
    return True
