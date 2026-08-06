"""Assembly of a :class:`ParsedJobDescription` from raw posting text.

A posting is read as a list of blocks. Each block inherits a requirement level
from its heading ("Aranan Nitelikler" → required, "Tercih Sebebi" → preferred,
anything else → unspecified) and every bullet inside it may override that
level with a marker of its own. A skill that is only ever mentioned without a
level is *not* silently promoted into the hard requirements: it becomes a
domain keyword unless the posting has no explicit requirements block at all,
in which case the body is all the evidence there is.

Two deliberate decisions are worth stating up front. Personal data is redacted
before anything is extracted, because a posting's contact line would otherwise
leak into ``domain_keywords`` and into every evidence quote. And soft skills
are reported through ``soft_skill_expectations`` only: they are self-declared
and unverifiable in a CV, so counting them as hard requirements would punish
honest candidates in the required-skills sub-score.

The reading is split over :mod:`~app.parsers.job.blocks` (headings and
requirement levels), :mod:`~app.parsers.job.skills` (skill demands and domain
keywords), :mod:`~app.parsers.job.requirements` (experience and education),
:mod:`~app.parsers.job.metadata` (title, seniority, spoken languages) and
:mod:`~app.parsers.job.parser`, which composes them.
"""

from __future__ import annotations

from app.parsers.job.parser import (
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
