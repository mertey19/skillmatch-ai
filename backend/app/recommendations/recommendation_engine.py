"""Turns a finished match analysis into concrete, honest CV improvements.

The engine only proposes actions a candidate can carry out truthfully. A
missing required skill therefore yields a *learn it, then evidence it in a real
project* recommendation — never an instruction to list a skill the CV cannot
support. That ethical constraint is enforced mechanically at the end of
:meth:`RecommendationEngine.generate` (a filter plus an invariant assertion),
not merely in the wording of the templates.

Every identifier is a deterministic slug (``skill-gap-kubernetes``,
``project-evidence-2``) so that a client can store, dismiss or re-render a
recommendation across two runs of the same analysis.
"""

# The user facing strings in this module are Turkish, so ``ı``, ``İ`` and ``ş``
# are correct spellings rather than confusable look-alikes. Ruff's ambiguous
# unicode rules would fire on almost every sentence here; they are disabled for
# this file only, and no other rule is suppressed.

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import (
    CVSectionType,
    EducationFitVerdict,
    EducationLevel,
    ExperienceFitVerdict,
    MatchType,
    RecommendationCategory,
    RecommendationPriority,
    ScoreComponent,
)
from app.nlp.text_preprocessor import content_tokens, fold, squash
from app.schemas.cv import ExperienceEntry, ParsedCV, ProjectEntry
from app.schemas.job import ParsedJobDescription
from app.schemas.matching import (
    EducationMatchResult,
    ExperienceMatchResult,
    KeywordCoverageResult,
    MatchScoreBreakdown,
    ProjectRelevanceItem,
    ProjectRelevanceResult,
    SkillMatch,
    SkillMatchReport,
    SubScore,
)
from app.schemas.recommendations import Recommendation, RecommendationBundle

_LOGGER = get_logger(__name__)

# --------------------------------------------------------------------- caps
#: How many recommendations each rule may contribute. The caps keep the bundle
#: actionable: a list of thirty items is a wall of text, not advice.
MAX_MISSING_REQUIRED_ITEMS = 6
MAX_PARTIAL_REQUIRED_ITEMS = 5
MAX_TERM_ALIGNMENT_ITEMS = 4
MAX_KEYWORD_ITEMS = 4
MAX_PROJECT_EVIDENCE_ITEMS = 3
MAX_UNDATED_EXPERIENCE_ITEMS = 3
MAX_MISSING_PREFERRED_ITEMS = 4

#: A summary shorter than this is treated as missing: it cannot carry the three
#: facts the structure recommendation asks for.
MIN_SUMMARY_CHARS = 40
#: Tokens below this length are too generic to prove "related work" exists.
MIN_KEYWORD_TOKEN_LENGTH = 3

# ------------------------------------------------------------------ wording
#: Phrasings that would tell the candidate to *claim* an absent skill. A
#: ``SKILL_GAP`` recommendation containing any of them is a bug; the assertion
#: in :func:`_assert_ethical_wording` makes that bug loud instead of silent.
FORBIDDEN_SKILL_GAP_PHRASES: tuple[str, ...] = (
    "cvye ekle",
    "cvne ekle",
    "cvnize ekle",
    "cvde belirt",
    "beceri listesine ekle",
    "becerilerine ekle",
    "becerilerinize ekle",
    "yetkinliklerine ekle",
    "yetkinliklerinize ekle",
    "yetenek listesine ekle",
    "add it to your cv",
)

_SLUG_SYMBOLS: tuple[tuple[str, str], ...] = (
    ("+", " plus "),
    ("#", " sharp "),
    ("&", " and "),
)
_NON_SLUG_RE = re.compile(r"[^a-z0-9]+")
#: Splits a job keyword into its printable words, keeping the original casing.
_SURFACE_TOKEN_RE = re.compile(r"[^\s,;/()]+")

_EDUCATION_LEVEL_TR: dict[str, str] = {
    EducationLevel.HIGH_SCHOOL.value: "lise",
    EducationLevel.ASSOCIATE.value: "ön lisans",
    EducationLevel.BACHELOR.value: "lisans",
    EducationLevel.MASTER.value: "yüksek lisans",
    EducationLevel.PHD.value: "doktora",
    EducationLevel.UNKNOWN.value: "belirsiz",
}

_EXPERIENCE_VERDICT_TR: dict[ExperienceFitVerdict, str] = {
    ExperienceFitVerdict.EXCEEDS: "beklenenin üzerinde",
    ExperienceFitVerdict.MEETS: "yeterli",
    ExperienceFitVerdict.PARTIAL: "kısmen yeterli",
    ExperienceFitVerdict.INSUFFICIENT: "yetersiz",
    ExperienceFitVerdict.NOT_REQUIRED: "ilanda belirtilmemiş",
    ExperienceFitVerdict.UNDETERMINED: "belirlenemedi",
}

_MATCH_TYPE_TR: dict[MatchType, str] = {
    MatchType.EXACT: "birebir yazım",
    MatchType.NORMALIZED: "normalize edilmiş yazım",
    MatchType.ALIAS: "eş ad",
    MatchType.TOKEN: "kelime kapsaması",
    MatchType.FUZZY: "bulanık metin benzerliği",
    MatchType.SEMANTIC: "anlamsal benzerlik",
}

#: Match techniques that indicate the CV wording differs from the posting's.
_WEAK_WORDING_MATCH_TYPES: frozenset[MatchType] = frozenset({MatchType.FUZZY, MatchType.SEMANTIC})

_EDUCATION_GAP_VERDICTS: frozenset[EducationFitVerdict] = frozenset(
    {EducationFitVerdict.PARTIAL, EducationFitVerdict.INSUFFICIENT}
)


# --------------------------------------------------------------- formatting
def _slugify(value: str, fallback: str) -> str:
    """Return a stable, ASCII, lowercase slug fragment for an identifier."""
    text = fold(value)
    for symbol, replacement in _SLUG_SYMBOLS:
        text = text.replace(symbol, replacement)
    slug = _NON_SLUG_RE.sub("-", text).strip("-")
    return slug or fallback


def _skill_key(value: str) -> str:
    """Comparison key that unites ``Node.js``, ``node js`` and ``NodeJS``."""
    return squash(value)


def _decimal(value: float, digits: int = 2) -> str:
    """Format a number with a Turkish decimal comma."""
    return f"{value:.{digits}f}".replace(".", ",")


def _percent(ratio: float) -> str:
    """Format a 0..1 ratio as a Turkish percentage literal."""
    return f"%{ratio * 100:.0f}"


def _years(value: float) -> str:
    """Format a year count without a pointless trailing ``,0``."""
    if abs(value - round(value)) < 1e-9:
        return str(round(value))
    return _decimal(value, 1)


def _months_text(total_months: int) -> str:
    """Render a month count as ``2 yıl 4 ay`` / ``7 ay``."""
    years, months = divmod(max(total_months, 0), 12)
    if years and months:
        return f"{years} yıl {months} ay"
    if years:
        return f"{years} yıl"
    return f"{months} ay"


def _guard_key(value: str) -> str:
    """Apostrophe-insensitive folded key used by the wording guard."""
    return fold(value).replace("'", "").replace("’", "")


def _education_level_tr(value: str | None) -> str:
    if value is None:
        return "belirtilmemiş"
    return _EDUCATION_LEVEL_TR.get(value, value)


class RecommendationEngine:
    """Derives an ordered, de-duplicated recommendation bundle from a match.

    Nothing here invents facts: every sentence quotes a number that the
    matching stage produced, and every rule is gated on a condition that the
    parsed CV or posting actually satisfies.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    # ------------------------------------------------------------- public
    def generate(
        self,
        *,
        skills: SkillMatchReport,
        breakdown: MatchScoreBreakdown,
        experience: ExperienceMatchResult,
        education: EducationMatchResult,
        keywords: KeywordCoverageResult,
        projects: ProjectRelevanceResult,
        cv: ParsedCV,
        job: ParsedJobDescription,
    ) -> RecommendationBundle:
        """Build every applicable recommendation and enforce the invariants."""
        claimed = self._claimed_skill_keys(skills)

        required_gaps = self._missing_required_items(skills, breakdown)
        already_addressed = {
            _skill_key(name) for item in required_gaps for name in item.related_skills
        }

        candidates: list[Recommendation] = [
            *required_gaps,
            *self._partial_required_items(skills, breakdown),
            *self._term_alignment_items(skills, breakdown),
            *self._keyword_items(keywords, cv, breakdown),
            *self._project_evidence_items(cv, projects, breakdown),
            *self._undated_experience_items(cv, breakdown),
            *self._experience_gap_items(experience, breakdown),
            *self._education_gap_items(education, job, breakdown),
            *self._missing_preferred_items(skills, breakdown, already_addressed),
            *self._structure_items(cv, job, breakdown),
        ]

        consistent = self._enforce_skill_gap_invariant(candidates, claimed)
        _assert_ethical_wording(consistent)
        items = sorted(_deduplicate_ids(consistent), key=_sort_key)

        bundle = RecommendationBundle(
            items=items,
            critical_count=_count(items, RecommendationPriority.CRITICAL),
            important_count=_count(items, RecommendationPriority.IMPORTANT),
            optional_count=_count(items, RecommendationPriority.OPTIONAL),
        )
        assert bundle.critical_count + bundle.important_count + bundle.optional_count == len(
            bundle.items
        ), "Recommendation counts must equal the number of emitted items."
        _LOGGER.info(
            "Recommendation bundle built",
            extra={
                "recommendation_count": len(bundle.items),
                "critical_count": bundle.critical_count,
                "important_count": bundle.important_count,
                "optional_count": bundle.optional_count,
            },
        )
        return bundle

    # ------------------------------------------------------- skill rules
    def _missing_required_items(
        self, skills: SkillMatchReport, breakdown: MatchScoreBreakdown
    ) -> list[Recommendation]:
        """Learn-and-evidence advice for required skills the CV cannot back."""
        impact = self._impact_text(breakdown, ScoreComponent.REQUIRED_SKILLS)
        items: list[Recommendation] = []
        for match in _by_category_then_name(skills.missing_required)[:MAX_MISSING_REQUIRED_ITEMS]:
            canonical = match.canonical_skill
            items.append(
                Recommendation(
                    id=f"skill-gap-{_slugify(canonical, fallback='beceri')}",
                    title=f"{canonical}: önce öğren, sonra bir projeyle kanıtla",
                    detail=(
                        f"İlan {canonical} becerisini zorunlu tutuyor, CV'de ise bu beceriyi "
                        "destekleyen bir kanıt bulunamadı. Doğru adım beceriyi sahip olunuyormuş "
                        "gibi göstermek değil, gerçekten edinmektir: temel kaynaklarla çalış ve "
                        "ardından küçük ama çalışan bir projede kullan. Proje bittiğinde hangi "
                        "problemi çözdüğünü, hangi teknik kararları verdiğini ve ölçtüğün sonucu "
                        "yaz. Kanıtlayamadığın bir beceriyi beyan etme."
                    ),
                    reason=(
                        f"İlanın zorunlu beceri listesinde '{match.job_skill}' geçiyor; CV "
                        "taramasında bu beceri için kanıt bulunamadı."
                    ),
                    priority=RecommendationPriority.CRITICAL,
                    category=RecommendationCategory.SKILL_GAP,
                    related_cv_section=CVSectionType.PROJECTS,
                    related_job_requirement=match.job_skill,
                    related_skills=[canonical],
                    expected_impact=impact,
                )
            )
        return items

    def _missing_preferred_items(
        self,
        skills: SkillMatchReport,
        breakdown: MatchScoreBreakdown,
        already_addressed: set[str],
    ) -> list[Recommendation]:
        """Same learn-first advice for nice-to-have skills, at low priority."""
        impact = self._impact_text(breakdown, ScoreComponent.PREFERRED_SKILLS)
        remaining = [
            match
            for match in _by_category_then_name(skills.missing_preferred)
            if _skill_key(match.canonical_skill) not in already_addressed
        ]
        items: list[Recommendation] = []
        for match in remaining[:MAX_MISSING_PREFERRED_ITEMS]:
            canonical = match.canonical_skill
            items.append(
                Recommendation(
                    id=f"skill-gap-{_slugify(canonical, fallback='tercih-edilen-beceri')}",
                    title=f"{canonical}: tercih edilen beceri, öğrenme planına al",
                    detail=(
                        f"İlan {canonical} becerisini tercih sebebi olarak listeliyor; zorunlu "
                        "değil. Zorunlu açıkları kapattıktan sonra bu beceriyi öğrenip mevcut bir "
                        "projene entegre etmeyi planla. Beceri, ancak gerçekten kullandığın bir "
                        "çalışmayla birlikte savunulabilir hale gelir."
                    ),
                    reason=(
                        f"İlanın tercih edilen beceri listesinde '{match.job_skill}' geçiyor; "
                        "CV'de bu beceriye dair kanıt bulunamadı."
                    ),
                    priority=RecommendationPriority.OPTIONAL,
                    category=RecommendationCategory.SKILL_GAP,
                    related_cv_section=CVSectionType.PROJECTS,
                    related_job_requirement=match.job_skill,
                    related_skills=[canonical],
                    expected_impact=impact,
                )
            )
        return items

    def _partial_required_items(
        self, skills: SkillMatchReport, breakdown: MatchScoreBreakdown
    ) -> list[Recommendation]:
        """Ask for a concrete usage sentence where the evidence is thin."""
        impact = self._impact_text(breakdown, ScoreComponent.REQUIRED_SKILLS)
        threshold = self._settings.skill_match_threshold
        items: list[Recommendation] = []
        for match in _by_category_then_name(skills.partial_required)[:MAX_PARTIAL_REQUIRED_ITEMS]:
            canonical = match.canonical_skill
            mention = (
                f"CV'de bu beceriyle ilişkilendirilen ifade: '{match.cv_skill}'. "
                if match.cv_skill
                else "CV'de bu beceriye dair yalnızca zayıf bir iz bulundu. "
            )
            items.append(
                Recommendation(
                    id=f"skill-visibility-{_slugify(canonical, fallback='beceri')}",
                    title=f"{canonical} kullanımını somut bir işle görünür kıl",
                    detail=(
                        f"{mention}Eşleşme güveni {_decimal(match.confidence)} ile "
                        f"{_decimal(threshold)} eşiğinin altında kaldı. Beceriyi hangi işte, hangi "
                        "görev kapsamında ve ne kadar süreyle kullandığını tek cümleyle netleştir; "
                        "böylece kısmi iz, doğrulanabilir bir kanıta dönüşür. Gerçekte "
                        "kullanmadığın bir aracı listeleme."
                    ),
                    reason=(
                        f"'{match.job_skill}' zorunlu bir gereksinim ve yalnızca kısmi eşleşme "
                        f"elde edildi (güven {_decimal(match.confidence)})."
                    ),
                    priority=RecommendationPriority.IMPORTANT,
                    category=RecommendationCategory.SKILL_VISIBILITY,
                    related_cv_section=CVSectionType.SKILLS,
                    related_job_requirement=match.job_skill,
                    related_skills=[canonical],
                    expected_impact=impact,
                )
            )
        return items

    def _term_alignment_items(
        self, skills: SkillMatchReport, breakdown: MatchScoreBreakdown
    ) -> list[Recommendation]:
        """Suggest the posting's exact term where only a weak match was found."""
        impact = self._impact_text(breakdown, ScoreComponent.REQUIRED_SKILLS)
        weak = [
            match
            for match in skills.matched_required
            if match.match_type is not None and match.match_type in _WEAK_WORDING_MATCH_TYPES
        ]
        items: list[Recommendation] = []
        for match in _by_category_then_name(weak)[:MAX_TERM_ALIGNMENT_ITEMS]:
            canonical = match.canonical_skill
            technique = _MATCH_TYPE_TR[match.match_type] if match.match_type else "dolaylı eşleşme"
            wording = (
                f"Bu beceri CV'de '{match.cv_skill}' biçiminde geçiyor"
                if match.cv_skill
                else "Bu beceri CV'de farklı bir ifadeyle geçiyor"
            )
            items.append(
                Recommendation(
                    id=f"skill-wording-{_slugify(canonical, fallback='terim')}",
                    title=f"{canonical} için ilandaki terimi kullan",
                    detail=(
                        f"{wording} ve eşleşme yalnızca {technique} yöntemiyle kurulabildi "
                        f"(güven {_decimal(match.confidence)}). İlan '{match.job_skill}' terimini "
                        "kullanıyor; aynı teknolojiyi kastediyorsan CV'de de bu yazımı tercih et "
                        "veya parantez içinde birlikte yaz. Farklı bir teknolojiden söz "
                        "ediyorsan ifadeyi olduğu gibi bırak."
                    ),
                    reason=(
                        f"'{match.job_skill}' gereksinimi ile CV ifadesi arasındaki bağ "
                        f"{technique} üzerinden kuruldu; birebir terim eşleşmesi yok."
                    ),
                    priority=RecommendationPriority.IMPORTANT,
                    category=RecommendationCategory.SKILL_VISIBILITY,
                    related_cv_section=CVSectionType.SKILLS,
                    related_job_requirement=match.job_skill,
                    related_skills=[canonical],
                    expected_impact=impact,
                )
            )
        return items

    # ----------------------------------------------------- keyword rules
    def _keyword_items(
        self,
        keywords: KeywordCoverageResult,
        cv: ParsedCV,
        breakdown: MatchScoreBreakdown,
    ) -> list[Recommendation]:
        """Flag posting terms the CV nearly covers but never names."""
        if not keywords.missing_keywords or keywords.confidence <= 0.0:
            return []
        vocabulary = _cv_vocabulary(cv)
        if not vocabulary:
            return []

        related: list[tuple[int, str, tuple[str, ...]]] = []
        for keyword in keywords.missing_keywords:
            overlap = tuple(
                sorted(
                    token
                    for token in content_tokens(keyword)
                    if len(token) >= MIN_KEYWORD_TOKEN_LENGTH and token in vocabulary
                )
            )
            if overlap:
                related.append((len(overlap), keyword, _surface_tokens(keyword, overlap)))
        related.sort(key=lambda entry: (-entry[0], entry[1]))

        impact = self._impact_text(breakdown, ScoreComponent.KEYWORD_COVERAGE)
        items: list[Recommendation] = []
        for _, keyword, overlap in related[:MAX_KEYWORD_ITEMS]:
            items.append(
                Recommendation(
                    id=f"keyword-coverage-{_slugify(keyword, fallback='terim')}",
                    title=f"'{keyword}' terimini ilgili maddede kullan",
                    detail=(
                        f"İlan '{keyword}' terimini kullanıyor ve bu terim CV'de doğrudan "
                        f"geçmiyor; buna karşılık CV'de ilgili içerik var (ortak terimler: "
                        f"{', '.join(overlap)}). Yaptığın işi değiştirmeden, ilgili deneyim veya "
                        "proje maddesini ilandaki terimle adlandır. Terim yaptığın işi "
                        "karşılamıyorsa olduğu gibi bırak."
                    ),
                    reason=(
                        f"Anahtar kelime kapsamı {_percent(keywords.coverage_ratio)} seviyesinde; "
                        f"ilandaki {len(keywords.missing_keywords)} terim CV'de bulunamadı."
                    ),
                    priority=RecommendationPriority.IMPORTANT,
                    category=RecommendationCategory.KEYWORD_COVERAGE,
                    related_cv_section=CVSectionType.EXPERIENCE,
                    related_job_requirement=keyword,
                    related_skills=[],
                    expected_impact=impact,
                )
            )
        return items

    # ----------------------------------------------------- project rules
    def _project_evidence_items(
        self,
        cv: ParsedCV,
        projects: ProjectRelevanceResult,
        breakdown: MatchScoreBreakdown,
    ) -> list[Recommendation]:
        """Ask for a measured outcome on projects that report none."""
        impact = self._impact_text(breakdown, ScoreComponent.PROJECT_RELEVANCE)
        items: list[Recommendation] = []
        for index, project in enumerate(cv.projects, start=1):
            if project.has_quantified_outcome:
                continue
            if len(items) >= MAX_PROJECT_EVIDENCE_ITEMS:
                break
            label = f"'{project.name}'" if project.name else f"{index}. proje"
            relevance = _relevance_item(projects, cv.projects, index - 1, project)
            shared = tuple(relevance.shared_technologies) if relevance else ()
            overlap_note = (
                f" Bu proje ilanla {len(shared)} teknolojide örtüşüyor ({', '.join(shared)}); "
                "ölçülebilir bir sonuç eklemek eşleşmeyi doğrulanabilir kılar."
                if shared
                else ""
            )
            items.append(
                Recommendation(
                    id=f"project-evidence-{index}",
                    title=f"{label} açıklamasına ölçülebilir sonuç ekle",
                    detail=(
                        "Proje açıklamasında ölçülebilir bir sonuç geçmiyor. Gerçekten ölçtüğün "
                        "bir değeri yaz: süre kazancı, işlenen kayıt sayısı, hata oranındaki "
                        "düşüş, kullanıcı sayısı veya test kapsamı. Ölçmediğin bir sonucu tahmin "
                        "ederek yazma; ölçmediysen ne yaptığını somutlaştırmakla yetin."
                        f"{overlap_note}"
                    ),
                    reason=(
                        "Sayısal çıktı içeren proje açıklamaları, ilan sorumluluklarıyla "
                        "eşleşmeyi kanıta bağlar."
                    ),
                    priority=RecommendationPriority.IMPORTANT,
                    category=RecommendationCategory.PROJECT_EVIDENCE,
                    related_cv_section=CVSectionType.PROJECTS,
                    related_job_requirement=None,
                    related_skills=list(shared),
                    expected_impact=impact,
                )
            )
        return items

    # -------------------------------------------------- experience rules
    def _undated_experience_items(
        self, cv: ParsedCV, breakdown: MatchScoreBreakdown
    ) -> list[Recommendation]:
        """Report entries whose period could not be turned into a duration."""
        undated = [
            (index, entry)
            for index, entry in enumerate(cv.experiences, start=1)
            if _has_no_usable_period(entry)
        ]
        if not undated:
            return []
        impact = self._impact_text(breakdown, ScoreComponent.EXPERIENCE)
        items: list[Recommendation] = []
        for index, entry in undated[:MAX_UNDATED_EXPERIENCE_ITEMS]:
            label = entry.title or entry.organization or f"{index}. deneyim"
            items.append(
                Recommendation(
                    id=f"experience-dates-{index}",
                    title=f"'{label}' kaydına başlangıç ve bitiş tarihi yaz",
                    detail=(
                        "Bu deneyim kaydında okunabilir bir tarih aralığı bulunamadı. Ay ve yıl "
                        "içeren bir aralık yaz (örneğin 'Haziran 2023 – Eylül 2024' veya "
                        "'Ocak 2024 – Halen'). Tarihi olmayan kayıtlar toplam deneyim süresine "
                        "katılamıyor; gerçek tarihleri yazman tek başına puanı yukarı çeker."
                    ),
                    reason=(
                        f"CV'de tarihi okunamayan {len(undated)} deneyim kaydı var; süre hesabı "
                        "bu kayıtları dışarıda bırakıyor."
                    ),
                    priority=RecommendationPriority.IMPORTANT,
                    category=RecommendationCategory.EXPERIENCE_FRAMING,
                    related_cv_section=CVSectionType.EXPERIENCE,
                    related_job_requirement=None,
                    related_skills=[],
                    expected_impact=impact,
                )
            )
        return items

    def _experience_gap_items(
        self, experience: ExperienceMatchResult, breakdown: MatchScoreBreakdown
    ) -> list[Recommendation]:
        """Reframe (never inflate) experience that falls short of the posting."""
        if experience.verdict not in (
            ExperienceFitVerdict.PARTIAL,
            ExperienceFitVerdict.INSUFFICIENT,
        ):
            return []

        required = (
            f"en az {_years(experience.required_years)} yıl"
            if experience.required_years is not None
            else "belirli bir süre"
        )
        if experience.detected_months is not None:
            detected = _months_text(experience.detected_months)
        elif experience.detected_years is not None:
            detected = f"{_years(experience.detected_years)} yıl"
        else:
            detected = "kesinleştirilemeyen bir süre"
        internship_note = (
            f" Bunun {_months_text(experience.internship_months)} kadarı staj olarak ayrıldı."
            if experience.internship_months
            else ""
        )
        verdict_tr = _EXPERIENCE_VERDICT_TR[experience.verdict]

        return [
            Recommendation(
                id="experience-gap",
                title="Deneyim açığını gerçek işlerle çerçevele",
                detail=(
                    f"İlan {required} deneyim istiyor; CV'den {detected} tespit edildi."
                    f"{internship_note} Süreyi olduğundan uzun gösterme. Bunun yerine staj, yarı "
                    "zamanlı ve serbest çalışmalarını ayrı kalemler halinde, üstlendiğin "
                    "sorumluluk ve teslim ettiğin çıktıyla birlikte yaz; ders ve bitirme "
                    "projelerini de kullandığın teknolojilerle listele. Eksik süreyi kapatmanın "
                    "yolu, sahip olduğun deneyimi eksiksiz göstermektir."
                ),
                reason=(
                    f"Deneyim uyumu alt skoru {experience.score:.0f}/100 ve karar '{verdict_tr}'."
                ),
                priority=RecommendationPriority.IMPORTANT,
                category=RecommendationCategory.EXPERIENCE_FRAMING,
                related_cv_section=CVSectionType.EXPERIENCE,
                related_job_requirement=None,
                related_skills=[],
                expected_impact=self._impact_text(breakdown, ScoreComponent.EXPERIENCE),
            )
        ]

    # --------------------------------------------------- education rules
    def _education_gap_items(
        self,
        education: EducationMatchResult,
        job: ParsedJobDescription,
        breakdown: MatchScoreBreakdown,
    ) -> list[Recommendation]:
        """Suggest evidencing relevance; never suggest a degree the CV lacks."""
        requirement = job.education_requirement
        tolerant = requirement.accepts_students or requirement.accepts_new_graduates
        is_gap = education.verdict in _EDUCATION_GAP_VERDICTS
        is_ongoing_gap = education.verdict is EducationFitVerdict.IN_PROGRESS and not tolerant
        is_field_gap = (
            education.verdict is EducationFitVerdict.MEETS and education.field_match is False
        )
        if not (is_gap or is_ongoing_gap or is_field_gap):
            return []

        required_level = education.required_level or (
            requirement.minimum_level.value if requirement.is_specified else None
        )
        levels = (
            f"İlan {_education_level_tr(required_level)} seviyesinde eğitim bekliyor; CV'de "
            f"{_education_level_tr(education.detected_level)} tespit edildi."
        )
        if is_ongoing_gap:
            advice = (
                " Eğitimin devam ediyor ve ilan tamamlanmış bir derece istiyor. Beklenen "
                "mezuniyet tarihini açıkça yaz; tamamlanmamış bir programı bitmiş gibi gösterme."
            )
        elif education.field_match is False:
            advice = (
                " Alan eşleşmesi kurulamadı. Diplomanın alanını değiştiremezsin; bunun yerine "
                "ilanın istediği alanla ilgili aldığın dersleri, bitirme projeni ve "
                "sertifikalarını Eğitim bölümünün altında listele."
            )
        else:
            advice = (
                " Eğitim bölümünü ilanla ilgili dersler, bitirme projesi ve sertifikalarla "
                "destekle; böylece seviye farkını gerçek çalışmalarla dengelersin."
            )
        matched_note = (
            f" İlanın aradığı alanlardan eşleşenler: {', '.join(education.matched_fields)}."
            if education.matched_fields
            else ""
        )

        return [
            Recommendation(
                id="education-gap",
                title="Eğitim bölümünü ilanın beklentisiyle ilişkilendir",
                detail=f"{levels}{advice}{matched_note}",
                reason=(
                    f"Eğitim uyumu alt skoru {education.score:.0f}/100; {education.explanation}"
                ),
                priority=RecommendationPriority.OPTIONAL,
                category=RecommendationCategory.EDUCATION,
                related_cv_section=CVSectionType.EDUCATION,
                related_job_requirement=requirement.raw_text,
                related_skills=[],
                expected_impact=self._impact_text(breakdown, ScoreComponent.EDUCATION),
            )
        ]

    # --------------------------------------------------- structure rules
    def _structure_items(
        self, cv: ParsedCV, job: ParsedJobDescription, breakdown: MatchScoreBreakdown
    ) -> list[Recommendation]:
        """Ask for a short summary, which the semantic comparison relies on."""
        section = cv.section(CVSectionType.SUMMARY)
        content_length = len(section.content.strip()) if section else 0
        if section is not None and content_length >= MIN_SUMMARY_CHARS:
            return []

        state = (
            "CV'de özet bölümü tespit edilemedi."
            if section is None
            else f"CV'deki özet bölümü yalnızca {content_length} karakter uzunluğunda."
        )
        role_note = (
            f" Hedeflediğin rolü ilandaki adlandırmayla yaz: {job.title}." if job.title else ""
        )
        return [
            Recommendation(
                id="structure-summary",
                title="CV'nin başına kısa bir özet bölümü ekle",
                detail=(
                    f"{state} İki üç cümlelik bir özet yaz: hangi alanda çalıştığın, en güçlü üç "
                    f"becerin ve aradığın rol.{role_note} Özette yalnızca CV'nin devamında "
                    "kanıtladığın bilgilere yer ver."
                ),
                reason=(
                    "Özet bölümü, ilanın görev tanımıyla yapılan semantik karşılaştırmada "
                    "doğrudan kullanılıyor; bölüm yoksa bu karşılaştırma devre dışı kalıyor."
                ),
                priority=RecommendationPriority.OPTIONAL,
                category=RecommendationCategory.STRUCTURE,
                related_cv_section=CVSectionType.SUMMARY,
                related_job_requirement=None,
                related_skills=[],
                expected_impact=self._impact_text(breakdown, ScoreComponent.SEMANTIC_SIMILARITY),
            )
        ]

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _claimed_skill_keys(skills: SkillMatchReport) -> frozenset[str]:
        """Skills the CV demonstrably supports; they can never be a skill gap."""
        claimed: set[str] = set()
        for match in (*skills.matched_required, *skills.matched_preferred):
            claimed.add(_skill_key(match.canonical_skill))
            if match.cv_skill:
                claimed.add(_skill_key(match.cv_skill))
        return frozenset(claimed)

    @staticmethod
    def _enforce_skill_gap_invariant(
        items: Sequence[Recommendation], claimed: frozenset[str]
    ) -> list[Recommendation]:
        """Drop any skill-gap advice about a skill the candidate already has."""
        violations = set(_violating_skill_gap_ids(items, claimed))
        if not violations:
            return list(items)
        _LOGGER.warning(
            "Dropped skill-gap recommendations for already matched skills",
            extra={"dropped_recommendations": len(violations)},
        )
        kept = [item for item in items if item.id not in violations]
        assert not _violating_skill_gap_ids(kept, claimed), (
            "A skill-gap recommendation survived for an already matched skill."
        )
        return kept

    @staticmethod
    def _sub_score(breakdown: MatchScoreBreakdown, component: ScoreComponent) -> SubScore | None:
        for item in breakdown.sub_scores:
            if item.component is component:
                return item
        return None

    def _impact_text(self, breakdown: MatchScoreBreakdown, component: ScoreComponent) -> str | None:
        """Describe the affected sub-score using its real current numbers."""
        sub = self._sub_score(breakdown, component)
        if sub is None:
            return None
        if not sub.data_available:
            return f"{sub.label_tr} (bu analizde veri dışı kaldı)"
        return f"{sub.label_tr}: şu an {sub.score:.0f}/100, ağırlık {_percent(sub.weight)}"


# ------------------------------------------------------------ module utils
def _by_category_then_name(matches: Iterable[SkillMatch]) -> list[SkillMatch]:
    """Deterministic ordering used to pick which skills make the cut."""
    return sorted(matches, key=lambda match: (match.category.value, match.canonical_skill))


def _has_no_usable_period(entry: ExperienceEntry) -> bool:
    """True when the entry cannot contribute a duration to the total."""
    period = entry.period
    if period is None:
        return True
    return period.months is None and not period.is_current


def _relevance_item(
    projects: ProjectRelevanceResult,
    cv_projects: Sequence[ProjectEntry],
    index: int,
    project: ProjectEntry,
) -> ProjectRelevanceItem | None:
    """Locate the relevance record belonging to ``project``, if there is one."""
    if len(projects.items) == len(cv_projects) and 0 <= index < len(projects.items):
        return projects.items[index]
    if project.name:
        key = fold(project.name)
        for item in projects.items:
            if item.project_name and fold(item.project_name) == key:
                return item
    return None


def _surface_tokens(text: str, folded_tokens: Sequence[str]) -> tuple[str, ...]:
    """Map folded overlap tokens back onto the spelling used in ``text``.

    The shared terms are quoted back to the user, so ``ödeme`` must not be
    shown as the internal comparison form ``odeme``. ``text`` is always a job
    posting keyword, never CV content.
    """
    wanted = set(folded_tokens)
    surfaces: list[str] = []
    for raw in _SURFACE_TOKEN_RE.findall(text):
        cleaned = raw.strip(".,;:()[]")
        if cleaned and fold(cleaned) in wanted and cleaned not in surfaces:
            surfaces.append(cleaned)
    return tuple(surfaces) if surfaces else tuple(folded_tokens)


def _cv_vocabulary(cv: ParsedCV) -> frozenset[str]:
    """Content tokens the CV actually contains, used as a relatedness proxy."""
    tokens: set[str] = set()
    for keyword in cv.keywords:
        tokens.update(content_tokens(keyword))
    for skill in cv.skills:
        tokens.update(content_tokens(skill.canonical_name))
        tokens.update(content_tokens(skill.surface_form))
    for project in cv.projects:
        tokens.update(content_tokens(project.name or ""))
        tokens.update(content_tokens(project.description))
        for technology in project.technologies:
            tokens.update(content_tokens(technology))
    for entry in cv.experiences:
        tokens.update(content_tokens(entry.title or ""))
        tokens.update(content_tokens(entry.description))
        for technology in entry.technologies:
            tokens.update(content_tokens(technology))
    return frozenset(token for token in tokens if len(token) >= MIN_KEYWORD_TOKEN_LENGTH)


def _violating_skill_gap_ids(items: Iterable[Recommendation], claimed: frozenset[str]) -> list[str]:
    """Ids of skill-gap items that contradict an already matched skill."""
    return [
        item.id
        for item in items
        if item.category is RecommendationCategory.SKILL_GAP
        and any(_skill_key(name) in claimed for name in item.related_skills)
    ]


def _assert_ethical_wording(items: Iterable[Recommendation]) -> None:
    """Fail loudly if a skill-gap template ever tells the user to claim a skill."""
    for item in items:
        if item.category is not RecommendationCategory.SKILL_GAP:
            continue
        haystack = _guard_key(f"{item.title} {item.detail} {item.reason}")
        offending = [phrase for phrase in FORBIDDEN_SKILL_GAP_PHRASES if phrase in haystack]
        assert not offending, (
            f"Skill-gap recommendation '{item.id}' uses forbidden wording: {offending}"
        )


def _deduplicate_ids(items: Sequence[Recommendation]) -> list[Recommendation]:
    """Make ids unique without losing determinism (``-2``, ``-3`` suffixes)."""
    seen: dict[str, int] = {}
    unique: list[Recommendation] = []
    for item in items:
        occurrence = seen.get(item.id, 0) + 1
        seen[item.id] = occurrence
        if occurrence == 1:
            unique.append(item)
        else:
            unique.append(item.model_copy(update={"id": f"{item.id}-{occurrence}"}))
    return unique


def _sort_key(item: Recommendation) -> tuple[int, str, str, str]:
    return (item.priority.rank, item.category.value, item.title, item.id)


def _count(items: Iterable[Recommendation], priority: RecommendationPriority) -> int:
    return sum(1 for item in items if item.priority is priority)
