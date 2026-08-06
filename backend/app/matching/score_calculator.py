"""Weighted aggregation of the seven sub-scores into one reproducible result.

Two pieces of arithmetic live here because the rest of the engine depends on
them being applied in exactly one place: the skill-coverage formula of
``docs/scoring.md`` sections 2.1/2.2 and the missing-data weight
redistribution of section 3. Redistribution exists so that a posting which
simply never mentions education is not punished for it -- the unusable weight
is handed to the components that *do* have data instead of being silently
counted as zero points.
"""

# The user facing strings are Turkish; RUF001 flags every dotless i (U+0131)
# as a confusable. Suppressed for the whole file instead of once per line.

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import (
    EducationFitVerdict,
    ExperienceFitVerdict,
    MatchLevel,
    ScoreComponent,
    SkillMatchStatus,
)
from app.schemas.matching import (
    EducationMatchResult,
    ExperienceMatchResult,
    KeywordCoverageResult,
    MatchScoreBreakdown,
    ProjectRelevanceResult,
    SemanticMatchResult,
    SkillMatch,
    SkillMatchReport,
    SubScore,
)

_logger = get_logger(__name__)

#: Turkish/English UI labels for every weighted component.
COMPONENT_LABELS: Final[dict[ScoreComponent, tuple[str, str]]] = {
    ScoreComponent.SEMANTIC_SIMILARITY: ("Semantik uyum", "Semantic fit"),
    ScoreComponent.REQUIRED_SKILLS: ("Zorunlu yetkinlik uyumu", "Required skills"),
    ScoreComponent.PREFERRED_SKILLS: ("Tercih edilen yetkinlikler", "Preferred skills"),
    ScoreComponent.EXPERIENCE: ("Deneyim uyumu", "Experience"),
    ScoreComponent.EDUCATION: ("Eğitim uyumu", "Education"),
    ScoreComponent.KEYWORD_COVERAGE: ("Anahtar kelime kapsamı", "Keyword coverage"),
    ScoreComponent.PROJECT_RELEVANCE: ("Proje uygunluğu", "Project relevance"),
}

#: docs/scoring.md 2.1 -- how much of a requirement each match status satisfies.
STATUS_FACTOR: Final[dict[SkillMatchStatus, float]] = {
    SkillMatchStatus.MATCHED: 1.0,
    SkillMatchStatus.PARTIAL: 0.5,
    SkillMatchStatus.MISSING: 0.0,
}

#: docs/scoring.md 2.6 -- below this many job terms keyword coverage is noise.
MIN_KEYWORD_TERMS: Final[int] = 3

#: Requirement count at which the skill component's measurement is fully trusted.
RELIABLE_REQUIREMENT_COUNT: Final[int] = 5

#: How certain we are that a requirement we could not find is genuinely absent.
#: Not 1.0: a CV can carry a skill implicitly, without a matchable surface form.
MISSING_ITEM_CERTAINTY: Final[float] = 0.8

#: A partial hit is ambiguous by construction, so it caps measurement certainty.
PARTIAL_ITEM_CERTAINTY: Final[float] = 0.6

#: Decimals kept when reporting effective weights.
WEIGHT_PRECISION: Final[int] = 6

#: Tolerance used when asserting that the effective weights sum to 1.0.
WEIGHT_SUM_TOLERANCE: Final[float] = 1e-6

#: Experience verdicts that carry no usable measurement (docs/scoring.md 2.4).
_EXPERIENCE_WITHOUT_DATA: Final[frozenset[ExperienceFitVerdict]] = frozenset(
    {ExperienceFitVerdict.NOT_REQUIRED, ExperienceFitVerdict.UNDETERMINED}
)

#: Education verdicts that carry no usable measurement (docs/scoring.md 2.5).
_EDUCATION_WITHOUT_DATA: Final[frozenset[EducationFitVerdict]] = frozenset(
    {EducationFitVerdict.NOT_REQUIRED, EducationFitVerdict.UNDETERMINED}
)

#: Deliberately does not promise redistribution: when *no* component has data
#: there is nothing left to redistribute to.
_EXCLUSION_NOTE: Final[str] = (
    "Bu bileşen veri yetersizliği nedeniyle puanlamaya dahil edilmedi; "
    "etkin ağırlığı 0 olarak alındı."
)


@dataclass(frozen=True, slots=True)
class ComponentInput:
    """One matcher's verdict, before any weighting is applied.

    Keeping the calculator's input in a tiny value object makes the
    redistribution logic testable without constructing six matcher results.
    """

    component: ScoreComponent
    score: float
    confidence: float
    data_available: bool
    explanation: str


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _clamp_score(value: float) -> float:
    return max(0.0, min(100.0, value))


def _percent(ratio: float) -> str:
    """Format a 0..1 ratio the Turkish way (percent sign first)."""
    return f"%{_clamp01(ratio) * 100:.0f}"


def _item_certainty(item: SkillMatch) -> float:
    """How reliable the *measurement* of a single requirement is.

    This is deliberately different from the match confidence: being sure that
    a skill is missing is itself a form of certainty, even though it scores
    zero points.
    """
    if item.status is SkillMatchStatus.MATCHED:
        return _clamp01(item.confidence)
    if item.status is SkillMatchStatus.PARTIAL:
        return PARTIAL_ITEM_CERTAINTY
    return MISSING_ITEM_CERTAINTY


def _skill_component(items: Sequence[SkillMatch]) -> tuple[float, float, bool]:
    """Return ``(score, confidence, data_available)`` for one requirement bucket."""
    if not items:
        return 0.0, 0.0, False
    total = float(len(items))
    achieved = sum(item.confidence * STATUS_FACTOR[item.status] for item in items)
    score = _clamp_score(100.0 * achieved / total)
    certainty = sum(_item_certainty(item) for item in items) / total
    count_factor = min(1.0, total / RELIABLE_REQUIREMENT_COUNT)
    return round(score, 2), round(_clamp01(certainty * count_factor), 4), True


def _with_exclusion_note(base: str) -> str:
    """Append the redistribution note to a matcher-provided explanation."""
    text = base.strip()
    return f"{text} {_EXCLUSION_NOTE}" if text else _EXCLUSION_NOTE


def _skill_bucket_explanation(
    *,
    matched: int,
    partial: int,
    missing: int,
    is_required: bool,
) -> str:
    total = matched + partial + missing
    kind = "zorunlu" if is_required else "tercih edilen"
    if total == 0:
        return _with_exclusion_note(f"İlan metninde {kind} yetkinlik tespit edilemedi.")
    return (
        f"İlandaki {total} {kind} yetkinlikten {matched} tanesi tam, "
        f"{partial} tanesi kısmi eşleşti; {missing} tanesi CV'de bulunamadı."
    )


class ScoreCalculator:
    """Turns six matcher outputs into the final weighted breakdown.

    The class holds no state beyond the settings object so that a single
    instance can be reused across requests.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    # ------------------------------------------------------------ sub-scores
    def required_skill_score(self, report: SkillMatchReport) -> tuple[float, float, bool]:
        """Score the mandatory requirements (docs/scoring.md 2.1).

        Returns ``(score, confidence, data_available)``; the component is
        unavailable when the posting listed no mandatory skill at all.
        """
        return _skill_component(
            (
                *report.matched_required,
                *report.partial_required,
                *report.missing_required,
            )
        )

    def preferred_skill_score(self, report: SkillMatchReport) -> tuple[float, float, bool]:
        """Score the nice-to-have requirements with the same formula (2.2)."""
        return _skill_component(
            (
                *report.matched_preferred,
                *report.partial_preferred,
                *report.missing_preferred,
            )
        )

    # --------------------------------------------------------------- public
    def calculate(
        self,
        *,
        semantic: SemanticMatchResult,
        skills: SkillMatchReport,
        experience: ExperienceMatchResult,
        education: EducationMatchResult,
        keywords: KeywordCoverageResult,
        projects: ProjectRelevanceResult,
    ) -> MatchScoreBreakdown:
        """Combine every component into the overall score and its decomposition.

        Components without data keep their measured value in ``sub_scores`` for
        transparency but receive an effective weight of 0.0, so they can never
        move the overall score in either direction.
        """
        inputs = self._component_inputs(
            semantic=semantic,
            skills=skills,
            experience=experience,
            education=education,
            keywords=keywords,
            projects=projects,
        )
        effective = self._effective_weights(inputs)

        sub_scores = [
            SubScore(
                component=item.component,
                label_tr=COMPONENT_LABELS[item.component][0],
                label_en=COMPONENT_LABELS[item.component][1],
                score=_clamp_score(item.score),
                weight=effective[item.component],
                confidence=_clamp01(item.confidence),
                explanation=item.explanation,
                data_available=item.data_available,
            )
            for item in inputs
        ]
        without_data = [item.component for item in inputs if not item.data_available]

        overall = sum(
            _clamp_score(item.score) * effective[item.component]
            for item in inputs
            if item.data_available
        )
        confidence = sum(
            _clamp01(item.confidence) * effective[item.component]
            for item in inputs
            if item.data_available
        )
        overall_score = round(_clamp_score(overall), 2)

        return MatchScoreBreakdown(
            overall_score=overall_score,
            match_level=MatchLevel.from_score(overall_score),
            sub_scores=sub_scores,
            overall_confidence=round(_clamp01(confidence), 4),
            weights_used={component.value: weight for component, weight in effective.items()},
            components_without_data=without_data,
        )

    # -------------------------------------------------------------- internals
    def _component_inputs(
        self,
        *,
        semantic: SemanticMatchResult,
        skills: SkillMatchReport,
        experience: ExperienceMatchResult,
        education: EducationMatchResult,
        keywords: KeywordCoverageResult,
        projects: ProjectRelevanceResult,
    ) -> tuple[ComponentInput, ...]:
        """Normalise every matcher result into the calculator's input shape."""
        required_score, required_confidence, required_available = self.required_skill_score(skills)
        preferred_score, preferred_confidence, preferred_available = self.preferred_skill_score(
            skills
        )
        return (
            _semantic_input(semantic),
            ComponentInput(
                component=ScoreComponent.REQUIRED_SKILLS,
                score=required_score,
                confidence=required_confidence,
                data_available=required_available,
                explanation=_skill_bucket_explanation(
                    matched=len(skills.matched_required),
                    partial=len(skills.partial_required),
                    missing=len(skills.missing_required),
                    is_required=True,
                ),
            ),
            ComponentInput(
                component=ScoreComponent.PREFERRED_SKILLS,
                score=preferred_score,
                confidence=preferred_confidence,
                data_available=preferred_available,
                explanation=_skill_bucket_explanation(
                    matched=len(skills.matched_preferred),
                    partial=len(skills.partial_preferred),
                    missing=len(skills.missing_preferred),
                    is_required=False,
                ),
            ),
            _experience_input(experience),
            _education_input(education),
            _keyword_input(keywords),
            _project_input(projects),
        )

    def _effective_weights(self, inputs: Sequence[ComponentInput]) -> dict[ScoreComponent, float]:
        """Redistribute the weight of unusable components (docs/scoring.md 3).

        ``effective_weight_i = weight_i / sum(weight_j for available j)``. When
        nothing is available every weight is 0.0 and the caller reports a zero
        score instead of dividing by zero.
        """
        nominal = {item.component: self._settings.weight_of(item.component) for item in inputs}
        available = [item.component for item in inputs if item.data_available]
        if not available:
            _logger.warning(
                "No scoring component had usable data; overall score is not computable",
                extra={"component_count": len(inputs)},
            )
            return dict.fromkeys(nominal, 0.0)

        available_set = set(available)
        available_weight = sum(nominal[component] for component in available)
        if available_weight <= 0.0:
            # Every component that has data was configured with a zero weight.
            # A uniform split keeps the score defined and auditable instead of
            # producing a division by zero or a silent 0.0.
            _logger.warning(
                "Components with data carry zero configured weight; using a uniform split",
                extra={"available_components": len(available)},
            )
            share = 1.0 / len(available)
            effective = {
                component: (share if component in available_set else 0.0) for component in nominal
            }
        else:
            effective = {
                component: (
                    nominal[component] / available_weight if component in available_set else 0.0
                )
                for component in nominal
            }

        weights = {
            component: round(weight, WEIGHT_PRECISION) for component, weight in effective.items()
        }
        # Give the rounding residual to the heaviest available component so the
        # reported weights still add up to exactly 1.0.
        anchor = max(available, key=lambda component: (weights[component], component.value))
        weights[anchor] = _clamp01(weights[anchor] + (1.0 - sum(weights.values())))

        total = sum(weights.values())
        assert abs(total - 1.0) <= WEIGHT_SUM_TOLERANCE, (
            f"effective weights must sum to 1.0, got {total!r}"
        )
        return weights


def _semantic_input(semantic: SemanticMatchResult) -> ComponentInput:
    available = semantic.comparisons_made > 0 and semantic.confidence > 0.0
    if available:
        explanation = (
            f"{semantic.comparisons_made} bölüm karşılaştırmasının ağırlıklı ortalaması "
            f"{semantic.aggregate_similarity:.2f} kosinüs; kalibre edilmiş puan "
            f"{semantic.calibrated_score:.1f}/100."
        )
    else:
        explanation = _with_exclusion_note(
            "CV ile ilan arasında karşılaştırılabilir metin bölümü bulunamadı."
        )
    return ComponentInput(
        component=ScoreComponent.SEMANTIC_SIMILARITY,
        score=semantic.calibrated_score,
        confidence=semantic.confidence,
        data_available=available,
        explanation=explanation,
    )


def _experience_input(experience: ExperienceMatchResult) -> ComponentInput:
    available = experience.verdict not in _EXPERIENCE_WITHOUT_DATA
    explanation = (
        experience.explanation if available else _with_exclusion_note(experience.explanation)
    )
    return ComponentInput(
        component=ScoreComponent.EXPERIENCE,
        score=experience.score,
        confidence=experience.confidence,
        data_available=available,
        explanation=explanation,
    )


def _education_input(education: EducationMatchResult) -> ComponentInput:
    available = education.verdict not in _EDUCATION_WITHOUT_DATA
    explanation = (
        education.explanation if available else _with_exclusion_note(education.explanation)
    )
    return ComponentInput(
        component=ScoreComponent.EDUCATION,
        score=education.score,
        confidence=education.confidence,
        data_available=available,
        explanation=explanation,
    )


def _keyword_input(keywords: KeywordCoverageResult) -> ComponentInput:
    total_terms = len(keywords.covered_keywords) + len(keywords.missing_keywords)
    # The keyword matcher signals "too few terms to judge" with confidence 0.0.
    available = total_terms >= MIN_KEYWORD_TERMS and keywords.confidence > 0.0
    if available:
        explanation = (
            f"İlana özgü {total_terms} terimden {len(keywords.covered_keywords)} tanesi "
            f"CV'de geçiyor (kapsam {_percent(keywords.coverage_ratio)})."
        )
    else:
        explanation = _with_exclusion_note(
            f"İlandan role özgü en az {MIN_KEYWORD_TERMS} terim çıkarılamadı "
            f"({total_terms} terim bulundu)."
        )
    return ComponentInput(
        component=ScoreComponent.KEYWORD_COVERAGE,
        score=keywords.score,
        confidence=keywords.confidence,
        data_available=available,
        explanation=explanation,
    )


def _project_input(projects: ProjectRelevanceResult) -> ComponentInput:
    available = projects.has_projects and projects.confidence > 0.0
    if available:
        best = projects.best_similarity
        best_text = f"{best:.2f}" if best is not None else "hesaplanamadı"
        explanation = (
            f"{len(projects.items)} proje değerlendirildi; ilan sorumluluklarına en yakın "
            f"projenin benzerliği {best_text}, teknoloji örtüşmesi "
            f"{_percent(projects.technology_overlap_ratio)}."
        )
    else:
        explanation = _with_exclusion_note("CV'de değerlendirilebilir bir proje bulunamadı.")
    return ComponentInput(
        component=ScoreComponent.PROJECT_RELEVANCE,
        score=projects.score,
        confidence=projects.confidence,
        data_available=available,
        explanation=explanation,
    )
