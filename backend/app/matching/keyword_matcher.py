"""Domain-keyword coverage between a job posting and a CV.

This component answers a narrow question: do the role-specific terms of the
posting ("mikroservis mimarisi", "A/B testi", "ölçeklenebilirlik") actually
appear in the candidate's own words? It is deliberately lexical — semantics are
scored by ``semantic_matcher`` and taxonomy skills by ``skill_matcher``, so
double counting them here would inflate the overall score.

**Availability flag.** ``KeywordCoverageResult`` carries no ``data_available``
field, so this module signals "component unavailable" with
``confidence == 0.0``: the score calculator must treat a zero confidence as
*no data* and redistribute the weight instead of scoring 0 points. That happens
when the posting yielded fewer than :data:`MIN_JOB_KEYWORDS` distinct keywords,
in which case the covered/missing lists are also left empty so nothing
downstream reports a gap it cannot substantiate. Use
:func:`keyword_component_available` rather than re-deriving the rule.
"""

from __future__ import annotations

from rapidfuzz import fuzz

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.nlp.text_preprocessor import fold
from app.schemas.cv import ParsedCV
from app.schemas.job import ParsedJobDescription
from app.schemas.matching import KeywordCoverageResult

logger = get_logger(__name__)

#: Below this many distinct posting keywords the sample is too small to judge
#: coverage, so the component is reported as unavailable (docs/scoring.md §2.6).
MIN_JOB_KEYWORDS = 3

#: Number of distinct posting keywords at which the component reaches full
#: confidence; below it the confidence scales linearly.
KEYWORD_CONFIDENCE_SATURATION = 8

#: RapidFuzz ``token_set_ratio`` (0..100) above which a CV term is accepted as
#: containing the posting keyword. Chosen high because a keyword is a short
#: phrase: a loose threshold would match unrelated terms sharing one token.
KEYWORD_FUZZY_MIN_RATIO = 92.0


def keyword_component_available(result: KeywordCoverageResult) -> bool:
    """Whether ``result`` carries usable signal for the weighted score."""
    return result.confidence > 0.0


class KeywordMatcher:
    """Measures how much of the posting's domain vocabulary the CV echoes."""

    def __init__(self, *, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def match(
        self,
        cv: ParsedCV,
        job: ParsedJobDescription,
        cv_text_keywords: list[str],
    ) -> KeywordCoverageResult:
        """Score the posting's domain keywords against everything the CV says.

        ``cv_text_keywords`` are the terms the keyword extractor pulled from the
        CV body; they join the CV's own keyword list and its canonical skills to
        form the haystack, so a term is credited whether it surfaced as a
        taxonomy skill or as free text.
        """
        job_keywords = self._distinct_keywords(job.domain_keywords)
        if len(job_keywords) < MIN_JOB_KEYWORDS:
            logger.info(
                "keyword_coverage_unavailable",
                extra={"job_keyword_count": len(job_keywords)},
            )
            return KeywordCoverageResult(
                covered_keywords=[],
                missing_keywords=[],
                coverage_ratio=0.0,
                score=0.0,
                confidence=0.0,
            )

        haystack = self._cv_haystack(cv, cv_text_keywords)
        covered: list[str] = []
        missing: list[str] = []
        for display_form, folded_form in job_keywords:
            if self._is_covered(folded_form, haystack):
                covered.append(display_form)
            else:
                missing.append(display_form)

        coverage_ratio = len(covered) / len(job_keywords)
        confidence = min(1.0, len(job_keywords) / KEYWORD_CONFIDENCE_SATURATION)
        logger.info(
            "keyword_coverage_completed",
            extra={
                "job_keyword_count": len(job_keywords),
                "cv_term_count": len(haystack),
                "covered_count": len(covered),
            },
        )
        return KeywordCoverageResult(
            covered_keywords=covered,
            missing_keywords=missing,
            coverage_ratio=round(coverage_ratio, 4),
            score=round(100.0 * coverage_ratio, 2),
            confidence=round(confidence, 4),
        )

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _distinct_keywords(keywords: list[str]) -> list[tuple[str, str]]:
        """Deduplicate on the folded form, keeping the first display spelling.

        The distinct count — not the raw list length — drives both the
        availability gate and the confidence: a posting that repeats one term
        three times has not told us about three different topics.
        """
        distinct: list[tuple[str, str]] = []
        seen: set[str] = set()
        for keyword in keywords:
            folded = fold(keyword).strip()
            if not folded or folded in seen:
                continue
            seen.add(folded)
            distinct.append((keyword.strip(), folded))
        return distinct

    @staticmethod
    def _cv_haystack(cv: ParsedCV, cv_text_keywords: list[str]) -> tuple[str, ...]:
        """Folded CV vocabulary: extracted keywords plus canonical skill names."""
        sources: list[str] = [
            *cv.keywords,
            *cv_text_keywords,
            *(skill.canonical_name for skill in cv.skills),
        ]
        folded: list[str] = []
        seen: set[str] = set()
        for term in sources:
            candidate = fold(term).strip()
            if not candidate or candidate in seen:
                continue
            seen.add(candidate)
            folded.append(candidate)
        return tuple(folded)

    @staticmethod
    def _is_covered(folded_keyword: str, haystack: tuple[str, ...]) -> bool:
        """Folded exact identity first, then ``token_set_ratio`` containment."""
        if folded_keyword in haystack:
            return True
        return any(
            float(fuzz.token_set_ratio(folded_keyword, term)) >= KEYWORD_FUZZY_MIN_RATIO
            for term in haystack
        )
