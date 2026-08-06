# RUF001 is disabled for this module only: every user-facing string is Turkish
# and U+0131 (dotless i) is a real letter there, not a homoglyph typo. Comments
# and docstrings stay pure ASCII, so RUF002/RUF003 remain in force.
"""Experience fit scoring — the ``experience`` sub-score of docs/scoring.md §2.4.

The piecewise curve implemented here is deliberately generous below the
requirement and flat above it: a candidate with eight years does not beat a
candidate with five when the posting asks for three, but a candidate with half
the demanded experience still earns a meaningful 55 points instead of a
demoralising zero. On top of the duration ratio the module applies a bounded
relevance correction, because "three years of experience" only counts when that
experience actually resembles the advertised responsibilities.

Missing-data protocol (consumed by ``app.matching.score_calculator``): when the
posting states no duration (``NOT_REQUIRED``) or the CV yields no trustworthy
duration (``UNDETERMINED``) this matcher returns ``score=0.0`` **and**
``confidence=0.0``. A zero confidence is the flag that the component carries no
data and must have its weight redistributed — it is never a zero-point verdict.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import ExperienceFitVerdict
from app.nlp.embedding_service import EmbeddingService
from app.nlp.text_preprocessor import join_non_empty
from app.schemas.cv import ExperienceSummary, ParsedCV
from app.schemas.job import ExperienceRequirement, ParsedJobDescription
from app.schemas.matching import ExperienceMatchResult

logger = get_logger(__name__)

MONTHS_PER_YEAR: Final[int] = 12

#: Internship time counts, but only at half the weight of professional time
#: (docs/scoring.md §2.4). It is kept in its own bucket so the explanation can
#: state the professional figure without it.
INTERNSHIP_WEIGHT: Final[float] = 0.5

#: Breakpoints and coefficients of the §2.4 piecewise curve. The two branches
#: meet at ratio 0.5 (both yield 55.0), so the curve is continuous.
FULL_MATCH_RATIO: Final[float] = 1.0
PARTIAL_RATIO_FLOOR: Final[float] = 0.5
PARTIAL_BASE_SCORE: Final[float] = 55.0
PARTIAL_SPAN_SCORE: Final[float] = 45.0
LOW_RATIO_SLOPE: Final[float] = 110.0

#: A candidate is reported as *exceeding* the requirement only once they are a
#: quarter above it; between 1.0 and this value the verdict is ``MEETS``.
EXCEEDS_RATIO: Final[float] = 1.25

#: Maximum absolute swing of the relevance correction, in score points.
RELEVANCE_ADJUSTMENT_POINTS: Final[float] = 10.0

#: How the two input confidences combine. Detecting the duration from a CV is
#: the harder, more error-prone half of the job, so it dominates.
DETECTION_CONFIDENCE_WEIGHT: Final[float] = 0.6
REQUIREMENT_CONFIDENCE_WEIGHT: Final[float] = 0.4

#: Floor applied whenever the component *does* have data, so that a weak but
#: real signal can never be mistaken for the "no data" flag (confidence 0.0).
MIN_AVAILABLE_CONFIDENCE: Final[float] = 0.1

#: Below this many points the relevance correction is not worth a sentence.
ADJUSTMENT_REPORTING_EPSILON: Final[float] = 0.05

_NOT_REQUIRED_EXPLANATION: Final[str] = (
    "İlan belirli bir deneyim süresi belirtmiyor; deneyim bileşeni puanlamaya dahil edilmedi."
)


@dataclass(frozen=True, slots=True)
class _DetectedDuration:
    """The CV-side duration figures the score is computed from."""

    professional_months: int
    internship_months: int
    effective_months: float
    is_determinable: bool


def _tr_decimal(value: float, digits: int = 2) -> str:
    """Format a number the way a Turkish reader expects (comma separator).

    Trailing zeros are dropped so that ``3.0`` reads as ``3`` and not ``3,00``.
    """
    rounded = round(value, digits)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(round(rounded))
    return f"{rounded:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",")


def _format_duration(months: int) -> str:
    """Render a whole number of months as a Turkish years-and-months phrase."""
    years, remainder = divmod(months, MONTHS_PER_YEAR)
    if years and remainder:
        return f"{years} yıl {remainder} ay"
    if years:
        return f"{years} yıl"
    return f"{remainder} ay"


def _required_years(requirement: ExperienceRequirement) -> float | None:
    """Return the demanded years, or ``None`` when the posting demands none.

    A stated minimum wins over a stated maximum, and a "0 years" requirement is
    treated as no requirement at all — it also keeps the ratio division safe.
    """
    if not requirement.is_specified:
        return None
    candidate = (
        requirement.min_years if requirement.min_years is not None else requirement.max_years
    )
    if candidate is None or candidate <= 0:
        return None
    return float(candidate)


def _detected_duration(summary: ExperienceSummary) -> _DetectedDuration:
    """Collapse the summary into the professional / internship / weighted trio."""
    professional = summary.professional_months if summary.professional_months is not None else 0
    internship = summary.internship_months if summary.internship_months is not None else 0
    effective = float(professional) + INTERNSHIP_WEIGHT * float(internship)
    if summary.total_months is not None:
        # ``total_months`` is the jointly merged union of every period, so it is
        # a hard upper bound: down-weighting the internship share can only ever
        # lower the figure. Without this clamp an internship that overlaps a
        # full-time job would be counted twice.
        effective = min(effective, float(summary.total_months))
    return _DetectedDuration(
        professional_months=professional,
        internship_months=internship,
        effective_months=effective,
        is_determinable=summary.is_determinable,
    )


def _base_score(ratio: float) -> float:
    """The bare §2.4 curve, before the relevance correction."""
    if ratio >= FULL_MATCH_RATIO:
        return 100.0
    if ratio >= PARTIAL_RATIO_FLOOR:
        span = (ratio - PARTIAL_RATIO_FLOOR) / PARTIAL_RATIO_FLOOR
        return PARTIAL_BASE_SCORE + PARTIAL_SPAN_SCORE * span
    return LOW_RATIO_SLOPE * ratio


def _verdict(ratio: float) -> ExperienceFitVerdict:
    """Bucket the duration ratio into a human-facing verdict."""
    if ratio >= EXCEEDS_RATIO:
        return ExperienceFitVerdict.EXCEEDS
    if ratio >= FULL_MATCH_RATIO:
        return ExperienceFitVerdict.MEETS
    if ratio >= PARTIAL_RATIO_FLOOR:
        return ExperienceFitVerdict.PARTIAL
    return ExperienceFitVerdict.INSUFFICIENT


class ExperienceMatcher:
    """Scores how well the CV's working history covers the posting's demand.

    One instance per analysis: it borrows the analysis-scoped
    :class:`EmbeddingService` so the relevance correction reuses vectors that
    other matchers already paid for.
    """

    def __init__(
        self,
        *,
        embedding_service: EmbeddingService,
        settings: Settings | None = None,
    ) -> None:
        self._embedding_service = embedding_service
        self._settings = settings or get_settings()

    # ------------------------------------------------------------------ api
    def match(self, cv: ParsedCV, job: ParsedJobDescription) -> ExperienceMatchResult:
        """Compare detected experience against the posting's stated minimum."""
        requirement = job.experience_requirement
        duration = _detected_duration(cv.experience_summary)
        required_years = _required_years(requirement)

        detected_months = duration.professional_months if duration.is_determinable else None
        detected_years = (
            round(detected_months / MONTHS_PER_YEAR, 2) if detected_months is not None else None
        )
        internship_months = duration.internship_months if duration.is_determinable else None

        if required_years is None:
            return ExperienceMatchResult(
                verdict=ExperienceFitVerdict.NOT_REQUIRED,
                required_years=None,
                detected_years=detected_years,
                detected_months=detected_months,
                internship_months=internship_months,
                score=0.0,
                confidence=0.0,
                explanation=_NOT_REQUIRED_EXPLANATION,
                relevant_experience_similarity=None,
            )

        if not duration.is_determinable:
            # Never assert "zero years" here: an unparseable date column is a
            # parsing failure, not a candidate without a career.
            return ExperienceMatchResult(
                verdict=ExperienceFitVerdict.UNDETERMINED,
                required_years=required_years,
                detected_years=None,
                detected_months=None,
                internship_months=None,
                score=0.0,
                confidence=0.0,
                explanation=(
                    f"İlan en az {_tr_decimal(required_years)} yıl deneyim istiyor. "
                    "CV'den güvenilir bir deneyim süresi tespit edilemedi; "
                    "deneyim bileşeni puanlamaya dahil edilmedi."
                ),
                relevant_experience_similarity=None,
            )

        similarity = self._relevance_similarity(cv, job)
        adjustment = self._relevance_adjustment(similarity)
        ratio = duration.effective_months / (required_years * MONTHS_PER_YEAR)
        score = round(min(100.0, max(0.0, _base_score(ratio) + adjustment)), 2)
        verdict = _verdict(ratio)
        confidence = self._confidence(cv.experience_summary, requirement)

        logger.debug(
            "experience_match_completed",
            extra={
                "verdict": verdict.value,
                "score": score,
                "ratio": round(ratio, 3),
                "relevance_applied": similarity is not None,
            },
        )

        return ExperienceMatchResult(
            verdict=verdict,
            required_years=required_years,
            detected_years=detected_years,
            detected_months=detected_months,
            internship_months=internship_months,
            score=score,
            confidence=confidence,
            explanation=self._explain(
                required_years=required_years,
                duration=duration,
                adjustment=adjustment,
                score=score,
            ),
            relevant_experience_similarity=similarity,
        )

    # ------------------------------------------------------------- internals
    def _relevance_similarity(self, cv: ParsedCV, job: ParsedJobDescription) -> float | None:
        """Mean best similarity of experience entries against responsibilities.

        Returns ``None`` — not ``0.0`` — when either side is empty, so that a
        posting without a responsibilities block cannot silently cost points.
        """
        descriptions = [
            text
            for entry in cv.experiences
            if (text := join_non_empty([entry.title, entry.description]))
        ]
        responsibilities = [item for item in job.responsibilities if item.strip()]
        if not descriptions or not responsibilities:
            return None
        return self._embedding_service.mean_best_similarity(descriptions, responsibilities)

    def _relevance_adjustment(self, similarity: float | None) -> float:
        """Map a raw similarity onto the ±10 point correction of §2.4.

        The raw cosine is calibrated first (the backend's own floor/ceiling
        anchors), then re-centred: a perfectly average match moves nothing, a
        fully on-topic history adds the full bonus and an unrelated one pays
        the full penalty.
        """
        if similarity is None:
            return 0.0
        calibrated = self._embedding_service.calibrate(similarity)
        return (2.0 * calibrated - 1.0) * RELEVANCE_ADJUSTMENT_POINTS

    def _confidence(self, summary: ExperienceSummary, requirement: ExperienceRequirement) -> float:
        """Blend CV-side date certainty with posting-side wording certainty."""
        raw = (
            DETECTION_CONFIDENCE_WEIGHT * summary.confidence
            + REQUIREMENT_CONFIDENCE_WEIGHT * requirement.confidence
        )
        return round(min(1.0, max(MIN_AVAILABLE_CONFIDENCE, raw)), 4)

    def _explain(
        self,
        *,
        required_years: float,
        duration: _DetectedDuration,
        adjustment: float,
        score: float,
    ) -> str:
        """Build the Turkish explanation, quoting the exact figures scored."""
        parts = [
            f"İlan en az {_tr_decimal(required_years)} yıl deneyim istiyor; "
            f"CV'de {_format_duration(duration.professional_months)} tespit edildi "
            "(staj hariç).",
        ]
        if duration.internship_months > 0:
            weighted_years = duration.effective_months / MONTHS_PER_YEAR
            parts.append(
                f"{_format_duration(duration.internship_months)} staj deneyimi "
                f"%{_tr_decimal(INTERNSHIP_WEIGHT * 100)} ağırlıkla sayıldı; "
                f"puanlamada kullanılan süre {_tr_decimal(weighted_years)} yıl."
            )
        if abs(adjustment) >= ADJUSTMENT_REPORTING_EPSILON:
            direction = "artırdı" if adjustment > 0 else "düşürdü"
            parts.append(
                "Deneyim açıklamalarının ilan sorumluluklarıyla benzerliği puanı "
                f"{_tr_decimal(abs(adjustment))} puan {direction}."
            )
        parts.append(f"Deneyim uyum puanı {_tr_decimal(score)}/100.")
        return " ".join(parts)
