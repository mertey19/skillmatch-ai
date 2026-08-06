"""The job posting parser, kept importable under its historic module path.

The implementation lives in :mod:`app.parsers.job`; this module re-exports the
parser and the warnings it publishes so that ``app.parsers.job_parser`` keeps
resolving for existing callers.
"""

from __future__ import annotations

from app.parsers.job import (
    LANGUAGE_UNKNOWN_WARNING,
    NO_HEADING_WARNING,
    NO_REQUIRED_BLOCK_WARNING,
    NO_RESPONSIBILITIES_WARNING,
    NO_SKILLS_WARNING,
    NO_TITLE_WARNING,
    RESPONSIBILITIES_FALLBACK_WARNING,
    SHORT_JOB_WARNING,
    JobParser,
)

__all__ = [
    "LANGUAGE_UNKNOWN_WARNING",
    "NO_HEADING_WARNING",
    "NO_REQUIRED_BLOCK_WARNING",
    "NO_RESPONSIBILITIES_WARNING",
    "NO_SKILLS_WARNING",
    "NO_TITLE_WARNING",
    "RESPONSIBILITIES_FALLBACK_WARNING",
    "SHORT_JOB_WARNING",
    "JobParser",
]
