# RUF001 is disabled for this module only: every user-facing string is Turkish
# and U+0131 (dotless i) is a real letter there, not a homoglyph typo. Comments
# and docstrings stay pure ASCII, so RUF002/RUF003 remain in force.
"""Education fit scoring — the ``education`` sub-score of docs/scoring.md §2.5.

The scoring table is intentionally small and fully enumerated: education is a
low-weight component, and a transparent lookup is far easier to defend to a
candidate than a formula.

FAIRNESS INVARIANT
==================
``EducationEntry.institution`` is **never** read by this module — not for the
score, not for the confidence, not for the explanation string. University name,
prestige and ranking must have zero influence on a candidate's result
(docs/scoring.md §2.5). Only three signals are used: the *degree level*, the
*field of study* and the *ongoing* flag. There is deliberately no code path
that touches the institution attribute; a search for it in this file must come
up empty apart from these comments.

Missing-data protocol (consumed by ``app.matching.score_calculator``): when the
posting demands no degree (``NOT_REQUIRED``) or the CV holds no entry with a
recognisable degree level (``UNDETERMINED``) this matcher returns ``score=0.0``
**and** ``confidence=0.0``. The zero confidence is the flag that the component
has no data and its weight must be redistributed — it is not a zero verdict.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from rapidfuzz import fuzz

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import EducationFitVerdict, EducationLevel
from app.nlp.embedding_service import EmbeddingService
from app.nlp.text_preprocessor import fold
from app.schemas.cv import EducationEntry, ParsedCV
from app.schemas.job import EducationRequirement, ParsedJobDescription
from app.schemas.matching import EducationMatchResult

logger = get_logger(__name__)

#: The docs/scoring.md §2.5 table, one constant per row.
SCORE_LEVEL_MET_FIELD_MATCH: Final[float] = 100.0
SCORE_LEVEL_MET_FIELD_MISMATCH: Final[float] = 75.0
SCORE_ONGOING_ACCEPTED: Final[float] = 85.0
SCORE_ONGOING_REJECTED: Final[float] = 55.0
SCORE_ONE_LEVEL_BELOW: Final[float] = 45.0
SCORE_TWO_OR_MORE_LEVELS_BELOW: Final[float] = 20.0

#: RapidFuzz ``token_set_ratio`` above which two field-of-study strings are the
#: same subject ("Bilgisayar Mühendisliği" vs "Bilgisayar Mühendisliği Bölümü").
FIELD_FUZZY_THRESHOLD: Final[float] = 85.0

#: How the two input confidences combine: reading a degree off a CV is the
#: harder half, so it outweighs the posting-side extraction.
DETECTION_CONFIDENCE_WEIGHT: Final[float] = 0.6
REQUIREMENT_CONFIDENCE_WEIGHT: Final[float] = 0.4

#: Applied when the posting names fields of study but the CV exposes none: the
#: mismatch verdict is then unverified rather than observed.
UNVERIFIABLE_FIELD_PENALTY: Final[float] = 0.8

#: Floor applied whenever the component *does* have data, so a weak but real
#: signal can never be mistaken for the "no data" flag (confidence 0.0).
MIN_AVAILABLE_CONFIDENCE: Final[float] = 0.1

EDUCATION_LEVEL_LABELS_TR: Final[Mapping[EducationLevel, str]] = {
    EducationLevel.HIGH_SCHOOL: "lise",
    EducationLevel.ASSOCIATE: "ön lisans",
    EducationLevel.BACHELOR: "lisans",
    EducationLevel.MASTER: "yüksek lisans",
    EducationLevel.PHD: "doktora",
    EducationLevel.UNKNOWN: "belirsiz",
}

_NOT_REQUIRED_EXPLANATION: Final[str] = (
    "İlan belirli bir eğitim seviyesi istemiyor; eğitim bileşeni puanlamaya dahil edilmedi."
)


def _required_level(requirement: EducationRequirement) -> EducationLevel | None:
    """Return the degree level to score against, or ``None`` when there is none.

    A stated minimum is the requirement; a posting that only names a *preferred*
    degree is still scored against that, because it is the only expectation the
    text expresses.
    """
    if requirement.minimum_level is not EducationLevel.UNKNOWN:
        return requirement.minimum_level
    if requirement.preferred_level is not EducationLevel.UNKNOWN:
        return requirement.preferred_level
    return None


def _entry_rank_key(entry: EducationEntry) -> tuple[int, float]:
    """Sort key that prefers the highest degree, then the best-parsed entry."""
    return (entry.degree_level.rank, entry.confidence)


def _unique_non_empty(values: Sequence[str | None]) -> list[str]:
    """De-duplicate while preserving order, dropping blanks."""
    seen: dict[str, None] = {}
    for value in values:
        if value and value.strip():
            seen.setdefault(value.strip(), None)
    return list(seen)


def _join_tr(values: Sequence[str]) -> str:
    return ", ".join(values)


def _tr_decimal(value: float, digits: int = 2) -> str:
    """Format a number the way a Turkish reader expects (comma separator)."""
    rounded = round(value, digits)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(round(rounded))
    return f"{rounded:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",")


class EducationMatcher:
    """Scores the CV's education against the posting's stated expectation.

    One instance per analysis: it borrows the analysis-scoped
    :class:`EmbeddingService` so that the semantic fallback used for field-of-
    study comparison reuses vectors other matchers already produced.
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
    def match(self, cv: ParsedCV, job: ParsedJobDescription) -> EducationMatchResult:
        """Apply the §2.5 table to this CV/posting pair."""
        requirement = job.education_requirement
        required_level = _required_level(requirement)

        # Only degree level / field / ongoing are read below. The institution
        # attribute is never consulted — see the module docstring.
        usable = [
            entry for entry in cv.education if entry.degree_level is not EducationLevel.UNKNOWN
        ]

        if required_level is None:
            highest = max(
                (entry.degree_level for entry in usable),
                key=lambda level: level.rank,
                default=None,
            )
            return EducationMatchResult(
                verdict=EducationFitVerdict.NOT_REQUIRED,
                required_level=None,
                detected_level=highest.value if highest is not None else None,
                field_match=None,
                matched_fields=[],
                is_ongoing=any(entry.is_ongoing for entry in usable),
                score=0.0,
                confidence=0.0,
                explanation=_NOT_REQUIRED_EXPLANATION,
            )

        required_label = EDUCATION_LEVEL_LABELS_TR[required_level]

        if not usable:
            return EducationMatchResult(
                verdict=EducationFitVerdict.UNDETERMINED,
                required_level=required_level.value,
                detected_level=None,
                field_match=None,
                matched_fields=[],
                is_ongoing=False,
                score=0.0,
                confidence=0.0,
                explanation=(
                    f"İlan {required_label} derecesi istiyor; CV'de derece seviyesi "
                    "belirlenebilen bir eğitim kaydı bulunamadı; eğitim bileşeni "
                    "puanlamaya dahil edilmedi."
                ),
            )

        job_fields = _unique_non_empty(requirement.fields_of_study)
        cv_fields = _unique_non_empty([entry.field_of_study for entry in usable])
        matched_fields = self._match_fields(cv_fields, job_fields)
        field_match: bool | None = bool(matched_fields) if job_fields else None

        decisive, verdict, score = self._apply_table(
            usable=usable,
            required_level=required_level,
            requirement=requirement,
            field_match=field_match,
        )
        confidence = self._confidence(
            decisive=decisive,
            requirement=requirement,
            field_unverifiable=bool(job_fields) and not cv_fields,
        )

        logger.debug(
            "education_match_completed",
            extra={
                "verdict": verdict.value,
                "score": score,
                "required_level": required_level.value,
                "detected_level": decisive.degree_level.value,
                "job_field_count": len(job_fields),
                "matched_field_count": len(matched_fields),
            },
        )

        return EducationMatchResult(
            verdict=verdict,
            required_level=required_level.value,
            detected_level=decisive.degree_level.value,
            field_match=field_match,
            matched_fields=matched_fields,
            is_ongoing=decisive.is_ongoing,
            score=score,
            confidence=confidence,
            explanation=self._explain(
                required_level=required_level,
                decisive=decisive,
                verdict=verdict,
                score=score,
                requirement=requirement,
                job_fields=job_fields,
                matched_fields=matched_fields,
                field_match=field_match,
            ),
        )

    # ------------------------------------------------------------- internals
    def _apply_table(
        self,
        *,
        usable: list[EducationEntry],
        required_level: EducationLevel,
        requirement: EducationRequirement,
        field_match: bool | None,
    ) -> tuple[EducationEntry, EducationFitVerdict, float]:
        """Pick the decisive entry and read its row out of the §2.5 table."""
        required_rank = required_level.rank
        completed = [entry for entry in usable if not entry.is_ongoing]
        ongoing = [entry for entry in usable if entry.is_ongoing]
        best_completed = max(completed, key=_entry_rank_key, default=None)
        best_ongoing = max(ongoing, key=_entry_rank_key, default=None)

        if best_completed is not None and best_completed.degree_level.rank >= required_rank:
            # ``field_match is None`` means the posting named no field, so there
            # is nothing to fail: the requirement is fully met.
            if field_match is False:
                return best_completed, EducationFitVerdict.PARTIAL, SCORE_LEVEL_MET_FIELD_MISMATCH
            return best_completed, EducationFitVerdict.MEETS, SCORE_LEVEL_MET_FIELD_MATCH

        if best_ongoing is not None and best_ongoing.degree_level.rank >= required_rank:
            accepted = requirement.accepts_students or requirement.accepts_new_graduates
            score = SCORE_ONGOING_ACCEPTED if accepted else SCORE_ONGOING_REJECTED
            return best_ongoing, EducationFitVerdict.IN_PROGRESS, score

        decisive = max(usable, key=_entry_rank_key)
        gap = required_rank - decisive.degree_level.rank
        if gap <= 1:
            return decisive, EducationFitVerdict.PARTIAL, SCORE_ONE_LEVEL_BELOW
        return decisive, EducationFitVerdict.INSUFFICIENT, SCORE_TWO_OR_MORE_LEVELS_BELOW

    def _match_fields(self, cv_fields: list[str], job_fields: list[str]) -> list[str]:
        """Return the posting's fields of study that the CV's fields satisfy.

        Lexical first (cheap, exact enough for "Computer Engineering" vs
        "Computer Engineering Dept."), embeddings only for the leftovers -- that
        is what catches a Turkish field name against its English equivalent.
        """
        if not job_fields or not cv_fields:
            return []

        folded_cv = [fold(value) for value in cv_fields]
        matched: list[str] = []
        unresolved: list[str] = []
        for job_field in job_fields:
            folded_job = fold(job_field)
            if any(
                float(fuzz.token_set_ratio(folded_job, candidate)) >= FIELD_FUZZY_THRESHOLD
                for candidate in folded_cv
            ):
                matched.append(job_field)
            else:
                unresolved.append(job_field)

        if unresolved:
            matrix = self._embedding_service.similarity_matrix(cv_fields, unresolved)
            if matrix.size:
                threshold = self._settings.semantic_match_threshold
                for column, job_field in enumerate(unresolved):
                    if float(matrix[:, column].max()) >= threshold:
                        matched.append(job_field)

        order = {field: index for index, field in enumerate(job_fields)}
        matched.sort(key=lambda field: order[field])
        return matched

    def _confidence(
        self,
        *,
        decisive: EducationEntry,
        requirement: EducationRequirement,
        field_unverifiable: bool,
    ) -> float:
        """Blend CV-side parse certainty with posting-side wording certainty."""
        raw = (
            DETECTION_CONFIDENCE_WEIGHT * decisive.confidence
            + REQUIREMENT_CONFIDENCE_WEIGHT * requirement.confidence
        )
        if field_unverifiable:
            raw *= UNVERIFIABLE_FIELD_PENALTY
        return round(min(1.0, max(MIN_AVAILABLE_CONFIDENCE, raw)), 4)

    def _explain(
        self,
        *,
        required_level: EducationLevel,
        decisive: EducationEntry,
        verdict: EducationFitVerdict,
        score: float,
        requirement: EducationRequirement,
        job_fields: list[str],
        matched_fields: list[str],
        field_match: bool | None,
    ) -> str:
        """Build the Turkish explanation from the figures actually scored.

        Only posting-side field names are quoted; nothing is echoed back out of
        the CV, and the institution is never mentioned.
        """
        required_label = EDUCATION_LEVEL_LABELS_TR[required_level]
        detected_label = EDUCATION_LEVEL_LABELS_TR[decisive.degree_level]
        parts: list[str] = []

        if verdict is EducationFitVerdict.IN_PROGRESS:
            parts.append(
                f"İlan {required_label} derecesi istiyor; CV'de devam eden "
                f"{detected_label} eğitimi tespit edildi."
            )
            if requirement.accepts_students or requirement.accepts_new_graduates:
                parts.append("İlan öğrenci veya yeni mezun adayları kabul ediyor.")
            else:
                parts.append("İlan tamamlanmış bir derece istiyor.")
        elif decisive.degree_level.rank >= required_level.rank:
            parts.append(
                f"İlan {required_label} derecesi istiyor; CV'de tamamlanmış "
                f"{detected_label} derecesi tespit edildi."
            )
        else:
            gap = required_level.rank - decisive.degree_level.rank
            gap_text = "bir kademe" if gap <= 1 else f"{gap} kademe"
            parts.append(
                f"İlan {required_label} derecesi istiyor; CV'de tespit edilen en yüksek "
                f"derece {detected_label} ({gap_text} altında)."
            )

        if field_match is True:
            parts.append(
                f"İlanın belirttiği alanlardan {_join_tr(matched_fields)} ile eşleşme bulundu."
            )
        elif field_match is False:
            parts.append(
                f"İlanın belirttiği alanlarla ({_join_tr(job_fields)}) eşleşme bulunamadı."
            )
        else:
            parts.append("İlan belirli bir çalışma alanı belirtmiyor.")

        parts.append(f"Eğitim uyum puanı {_tr_decimal(score)}/100.")
        return " ".join(parts)
