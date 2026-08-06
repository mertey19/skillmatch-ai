"""Number-backed Turkish narrative for a computed match score.

Nothing here invents an adjective. Every sentence is assembled from values the
score calculator and the matchers already produced, so the prose can never
claim a better -- or worse -- fit than the arithmetic supports. The qualitative
wording comes from exactly one source: the score band of docs/scoring.md 5.
"""

# The user facing strings are Turkish; RUF001 flags every dotless i (U+0131)
# as a confusable. Suppressed for the whole file instead of once per line.

from __future__ import annotations

from typing import Final

from app.core.logging import get_logger
from app.domain.enums import (
    EducationFitVerdict,
    EmbeddingBackendKind,
    ExperienceFitVerdict,
    MatchLevel,
    ScoreComponent,
)
from app.matching.score_calculator import COMPONENT_LABELS, STATUS_FACTOR
from app.schemas.cv import ParsedCV
from app.schemas.job import ParsedJobDescription
from app.schemas.matching import (
    EducationMatchResult,
    ExperienceMatchResult,
    ExplanationItem,
    KeywordCoverageResult,
    MatchExplanation,
    MatchScoreBreakdown,
    ProjectRelevanceResult,
    SemanticMatchResult,
    SkillMatchReport,
    SubScore,
)

_logger = get_logger(__name__)

#: docs/scoring.md 5 -- the only place a qualitative judgement may come from.
MATCH_LEVEL_LABELS_TR: Final[dict[MatchLevel, str]] = {
    MatchLevel.LOW: "Düşük uyum",
    MatchLevel.IMPROVABLE: "Geliştirilebilir",
    MatchLevel.MODERATE: "Orta uyum",
    MatchLevel.STRONG: "Güçlü uyum",
    MatchLevel.EXCELLENT: "Çok güçlü uyum",
}

#: A sub-score at or above this value is reported as a strength.
STRONG_SUB_SCORE: Final[float] = 75.0

#: A sub-score below this value is reported as a gap.
WEAK_SUB_SCORE: Final[float] = 60.0

#: Sub-scores below this confidence end up in ``low_confidence_areas``.
LOW_CONFIDENCE_THRESHOLD: Final[float] = 0.5

#: Contract S: at most three contributors and three detractors.
TOP_ITEM_LIMIT: Final[int] = 3

#: Upper bound for the strengths / gaps lists shown in the UI.
MAX_STRENGTHS: Final[int] = 5
MAX_GAPS: Final[int] = 6

#: How many individual skills a single bullet may enumerate.
MAX_LISTED_SKILLS: Final[int] = 6

#: How many per-skill gap bullets are emitted per bucket.
MAX_SKILL_GAP_ITEMS: Final[int] = 4


def _impact_of(item: ExplanationItem) -> float:
    """Impact as a plain number, treating "not quantifiable" as zero."""
    return item.impact if item.impact is not None else 0.0


def _loss_of(sub: SubScore) -> float:
    """Overall-score points lost because this component is not a perfect 100."""
    return (100.0 - sub.score) * sub.weight


def _join_names(names: list[str], limit: int) -> str:
    """Enumerate up to ``limit`` names, stating how many were left out."""
    shown = ", ".join(names[:limit])
    remaining = len(names) - limit
    return f"{shown} (+{remaining} tane daha)" if remaining > 0 else shown


class ExplanationGenerator:
    """Builds the explanation payload rendered next to the score.

    It reads only already-computed results, which keeps the narrative and the
    number in the header from ever drifting apart.
    """

    def generate(
        self,
        *,
        breakdown: MatchScoreBreakdown,
        skills: SkillMatchReport,
        semantic: SemanticMatchResult,
        experience: ExperienceMatchResult,
        education: EducationMatchResult,
        keywords: KeywordCoverageResult,
        projects: ProjectRelevanceResult,
        cv: ParsedCV,
        job: ParsedJobDescription,
    ) -> MatchExplanation:
        """Return the full explanation for one scored CV/posting pair."""
        contributors = self._top_contributors(breakdown)
        detractors = self._top_detractors(breakdown)
        explanation = MatchExplanation(
            summary=self._summary(breakdown, skills, job, contributors, detractors),
            strengths=self._strengths(breakdown, skills),
            gaps=self._gaps(breakdown, skills, keywords, projects),
            top_contributors=contributors,
            top_detractors=detractors,
            low_confidence_areas=self._low_confidence_areas(breakdown),
            data_quality_notes=self._data_quality_notes(
                breakdown, semantic, experience, education, cv, job
            ),
        )
        _logger.debug(
            "Explanation generated",
            extra={
                "strength_count": len(explanation.strengths),
                "gap_count": len(explanation.gaps),
                "note_count": len(explanation.data_quality_notes),
            },
        )
        return explanation

    # ---------------------------------------------------------------- summary
    def _summary(
        self,
        breakdown: MatchScoreBreakdown,
        skills: SkillMatchReport,
        job: ParsedJobDescription,
        contributors: list[ExplanationItem],
        detractors: list[ExplanationItem],
    ) -> str:
        """Two to four Turkish sentences, each one traceable to a number."""
        band = MATCH_LEVEL_LABELS_TR[breakdown.match_level]
        subject = f"{job.title} ilanı" if job.title else "Bu ilan"
        sentences = [
            f"{subject} için genel uyum puanı 100 üzerinden "
            f"{breakdown.overall_score:.1f} ve bant değerlendirmesi: {band}."
        ]

        if skills.required_total > 0:
            sentences.append(
                f"İlandaki {skills.required_total} zorunlu yetkinlikten "
                f"{len(skills.matched_required)} tanesi CV'de doğrulandı, "
                f"{len(skills.partial_required)} tanesi kısmen eşleşti ve "
                f"{len(skills.missing_required)} tanesi bulunamadı."
            )
        elif any(sub.data_available for sub in breakdown.sub_scores):
            sentences.append(
                "İlan metninde zorunlu yetkinlik tespit edilemediği için puan "
                "diğer bileşenler üzerinden hesaplandı."
            )
        else:
            sentences.append("İlan metninde zorunlu yetkinlik tespit edilemedi.")

        if contributors and detractors:
            sentences.append(
                f"En yüksek katkı {contributors[0].title} bileşeninden geldi "
                f"({_impact_of(contributors[0]):.1f} puan); en büyük kayıp "
                f"{detractors[0].title} bileşeninde oluştu "
                f"({abs(_impact_of(detractors[0])):.1f} puan)."
            )
        elif contributors:
            sentences.append(
                f"Puanın tamamına yakını {contributors[0].title} bileşeninden geldi "
                f"({_impact_of(contributors[0]):.1f} puan)."
            )
        elif detractors:
            sentences.append(
                f"En büyük kayıp {detractors[0].title} bileşeninde oluştu "
                f"({abs(_impact_of(detractors[0])):.1f} puan)."
            )

        without_data = breakdown.components_without_data
        if len(without_data) == len(breakdown.sub_scores):
            sentences.append(
                "Hiçbir bileşen için yeterli veri bulunamadı; genel puan 0.0 olarak "
                "raporlandı ve bir uyum ölçüsü olarak yorumlanmamalıdır."
            )
        elif without_data:
            labels = ", ".join(COMPONENT_LABELS[component][0] for component in without_data)
            sentences.append(
                f"{len(without_data)} bileşen ({labels}) yeterli veri bulunmadığı için "
                "puanlamaya dahil edilmedi."
            )
        return " ".join(sentences[:4])

    # ----------------------------------------------------- contributors / gaps
    def _top_contributors(self, breakdown: MatchScoreBreakdown) -> list[ExplanationItem]:
        """Sub-scores that actually put points on the board, strongest first."""
        usable = [
            sub for sub in breakdown.sub_scores if sub.data_available and sub.weighted_points > 0.0
        ]
        usable.sort(key=lambda sub: (-sub.weighted_points, sub.component.value))
        return [
            ExplanationItem(
                title=sub.label_tr,
                detail=(
                    f"{sub.explanation} Bileşen puanı {sub.score:.1f}/100 ve etkin ağırlığı "
                    f"{sub.weight:.2f}; genel puana {sub.weighted_points:.1f} puan kattı."
                ),
                impact=round(sub.weighted_points, 2),
                component=sub.component,
            )
            for sub in usable[:TOP_ITEM_LIMIT]
        ]

    def _top_detractors(self, breakdown: MatchScoreBreakdown) -> list[ExplanationItem]:
        """Components whose distance to 100 costs the most weighted points."""
        losing = [sub for sub in breakdown.sub_scores if _loss_of(sub) > 0.0]
        losing.sort(key=lambda sub: (-_loss_of(sub), sub.component.value))
        return [
            ExplanationItem(
                title=sub.label_tr,
                detail=(
                    f"{sub.explanation} Bileşen puanı {sub.score:.1f}/100 olduğu için "
                    f"{sub.weight:.2f} ağırlıkla genel puandan {_loss_of(sub):.1f} puan eksildi."
                ),
                impact=-round(_loss_of(sub), 2),
                component=sub.component,
            )
            for sub in losing[:TOP_ITEM_LIMIT]
        ]

    def _strengths(
        self, breakdown: MatchScoreBreakdown, skills: SkillMatchReport
    ) -> list[ExplanationItem]:
        """Evidence-backed positives, ordered by the points they earned."""
        by_component = {sub.component: sub for sub in breakdown.sub_scores}
        required = by_component[ScoreComponent.REQUIRED_SKILLS]
        items: list[ExplanationItem] = []

        if required.data_available and skills.matched_required:
            earned = (
                100.0
                * sum(match.confidence for match in skills.matched_required)
                / skills.required_total
                * required.weight
            )
            names = [match.canonical_skill for match in skills.matched_required]
            items.append(
                ExplanationItem(
                    title="Doğrulanan zorunlu yetkinlikler",
                    detail=(
                        f"{len(names)} zorunlu yetkinlik CV'de kanıtıyla bulundu: "
                        f"{_join_names(names, MAX_LISTED_SKILLS)}. Bu eşleşmeler genel puana "
                        f"{earned:.1f} puan kazandırdı."
                    ),
                    impact=round(earned, 2),
                    component=ScoreComponent.REQUIRED_SKILLS,
                )
            )

        for sub in breakdown.sub_scores:
            if sub.component is ScoreComponent.REQUIRED_SKILLS:
                continue
            if not sub.data_available or sub.score < STRONG_SUB_SCORE:
                continue
            items.append(
                ExplanationItem(
                    title=sub.label_tr,
                    detail=(
                        f"{sub.explanation} Bileşen puanı {sub.score:.1f}/100 ve genel puana "
                        f"katkısı {sub.weighted_points:.1f} puan."
                    ),
                    impact=round(sub.weighted_points, 2),
                    component=sub.component,
                )
            )

        if skills.additional_cv_skills:
            extra_names = [match.canonical_skill for match in skills.additional_cv_skills]
            items.append(
                ExplanationItem(
                    title="İlanda istenmeyen ek yetkinlikler",
                    detail=(
                        f"CV'de ilanın istemediği {len(extra_names)} teknik yetkinlik daha var: "
                        f"{_join_names(extra_names, MAX_LISTED_SKILLS)}. Bunlar puana katkı "
                        "vermez, ancak görüşmede farklılaştırıcı olabilir."
                    ),
                    impact=None,
                    component=None,
                )
            )

        items.sort(key=lambda item: (item.impact is None, -_impact_of(item), item.title))
        return items[:MAX_STRENGTHS]

    def _gaps(
        self,
        breakdown: MatchScoreBreakdown,
        skills: SkillMatchReport,
        keywords: KeywordCoverageResult,
        projects: ProjectRelevanceResult,
    ) -> list[ExplanationItem]:
        """Concrete losses, each priced in real overall-score points."""
        by_component = {sub.component: sub for sub in breakdown.sub_scores}
        required = by_component[ScoreComponent.REQUIRED_SKILLS]
        items: list[ExplanationItem] = []
        detailed_required = False

        if required.data_available and skills.required_total > 0:
            # Every requirement carries the same share of the component, so the
            # points a single gap costs are exact, not estimated.
            unit = 100.0 * required.weight / skills.required_total
            for match in skills.missing_required[:MAX_SKILL_GAP_ITEMS]:
                detailed_required = True
                items.append(
                    ExplanationItem(
                        title=f"Eksik zorunlu yetkinlik: {match.canonical_skill}",
                        detail=(
                            f"İlan bu yetkinliği zorunlu olarak istiyor, CV'de kanıt "
                            f"bulunamadı. Genel puandan {unit:.1f} puan kaybettiriyor."
                        ),
                        impact=-round(unit, 2),
                        component=ScoreComponent.REQUIRED_SKILLS,
                    )
                )
            for match in skills.partial_required[:MAX_SKILL_GAP_ITEMS]:
                detailed_required = True
                loss = unit * (1.0 - STATUS_FACTOR[match.status] * match.confidence)
                mention = match.cv_skill or match.canonical_skill
                items.append(
                    ExplanationItem(
                        title=f"Kısmi eşleşen zorunlu yetkinlik: {match.canonical_skill}",
                        detail=(
                            f"CV'deki '{mention}' ifadesi {match.confidence:.2f} güvenle "
                            f"eşleşti; tam eşleşme sayılmadığı için genel puandan "
                            f"{loss:.1f} puan eksildi."
                        ),
                        impact=-round(loss, 2),
                        component=ScoreComponent.REQUIRED_SKILLS,
                    )
                )

        for sub in breakdown.sub_scores:
            if not sub.data_available or sub.score >= WEAK_SUB_SCORE:
                continue
            if sub.component is ScoreComponent.REQUIRED_SKILLS and detailed_required:
                continue
            loss = _loss_of(sub)
            if loss <= 0.0:
                continue
            items.append(
                ExplanationItem(
                    title=sub.label_tr,
                    detail=(
                        f"{sub.explanation}{self._gap_addendum(sub.component, keywords, projects)}"
                        f" Genel puandan {loss:.1f} puan eksildi."
                    ),
                    impact=-round(loss, 2),
                    component=sub.component,
                )
            )

        items.sort(key=lambda item: (_impact_of(item), item.title))
        return items[:MAX_GAPS]

    def _gap_addendum(
        self,
        component: ScoreComponent,
        keywords: KeywordCoverageResult,
        projects: ProjectRelevanceResult,
    ) -> str:
        """Component specific extra facts appended to a gap bullet."""
        if component is ScoreComponent.KEYWORD_COVERAGE and keywords.missing_keywords:
            missing = _join_names(list(keywords.missing_keywords), MAX_LISTED_SKILLS)
            return f" CV'de geçmeyen terimler: {missing}."
        if component is ScoreComponent.PROJECT_RELEVANCE and projects.items:
            without_outcome = sum(1 for item in projects.items if not item.has_quantified_outcome)
            return (
                f" Değerlendirilen {len(projects.items)} projeden {without_outcome} tanesinde "
                "ölçülebilir bir sonuç belirtilmemiş."
            )
        return ""

    # ------------------------------------------------------------ data quality
    def _low_confidence_areas(self, breakdown: MatchScoreBreakdown) -> list[str]:
        """Sub-scores whose own confidence stayed under the 0.5 threshold."""
        areas: list[str] = []
        for sub in breakdown.sub_scores:
            if sub.confidence >= LOW_CONFIDENCE_THRESHOLD:
                continue
            if sub.data_available:
                areas.append(
                    f"{sub.label_tr}: ölçüm güveni {sub.confidence:.2f} "
                    f"({LOW_CONFIDENCE_THRESHOLD:.2f} eşiğinin altında)."
                )
            else:
                areas.append(
                    f"{sub.label_tr}: yeterli veri bulunamadı, bileşen puanlamaya dahil edilmedi."
                )
        return areas

    def _data_quality_notes(
        self,
        breakdown: MatchScoreBreakdown,
        semantic: SemanticMatchResult,
        experience: ExperienceMatchResult,
        education: EducationMatchResult,
        cv: ParsedCV,
        job: ParsedJobDescription,
    ) -> list[str]:
        """Everything that limits how far the numbers can be trusted."""
        notes: list[str] = []
        notes.extend(f"CV: {warning}" for warning in cv.parse_warnings)
        notes.extend(f"İş ilanı: {warning}" for warning in job.parse_warnings)

        if semantic.backend is EmbeddingBackendKind.LEXICAL_TFIDF:
            notes.append(
                "Anlamsal karşılaştırma yedek sözlüksel modelle yapıldı; semantik uyum "
                f"puanının güveni {semantic.confidence:.2f} ile sınırlıdır."
            )
        if experience.verdict is ExperienceFitVerdict.UNDETERMINED:
            notes.append(
                "CV'den güvenilir bir deneyim süresi tespit edilemedi; deneyim bileşeni "
                "puanlamaya dahil edilmedi."
            )
        if education.verdict is EducationFitVerdict.UNDETERMINED:
            notes.append(
                "CV'de eğitim bilgisi tespit edilemedi; eğitim bileşeni puanlamaya dahil edilmedi."
            )
        without_data = breakdown.components_without_data
        if len(without_data) == len(breakdown.sub_scores):
            notes.append(
                "Hiçbir bileşen için yeterli veri bulunamadı; dağıtılacak ağırlık "
                "kalmadığı için genel puan hesaplanamadı."
            )
        elif without_data:
            labels = ", ".join(COMPONENT_LABELS[component][0] for component in without_data)
            notes.append(
                f"Veri bulunmadığı için puanlamaya girmeyen bileşenler: {labels}. "
                "Ağırlıkları kalan bileşenlere oranlarıyla dağıtıldı."
            )
        if breakdown.overall_confidence < LOW_CONFIDENCE_THRESHOLD:
            notes.append(
                f"Genel güven {breakdown.overall_confidence:.2f}; sonuçlar sınırlı veriyle "
                "üretildi ve dikkatle yorumlanmalıdır."
            )
        # Preserve order while removing duplicates coming from several sources.
        return list(dict.fromkeys(notes))
