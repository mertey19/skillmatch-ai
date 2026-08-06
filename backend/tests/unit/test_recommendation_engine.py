"""Recommendations must stay consistent with the match and ethically worded."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.domain.enums import (
    CVSectionType,
    EducationFitVerdict,
    EducationLevel,
    ExperienceFitVerdict,
    MatchType,
    RecommendationCategory,
    RecommendationPriority,
    SkillCategory,
    SkillMatchStatus,
)
from app.matching.score_calculator import ScoreCalculator
from app.recommendations.recommendation_engine import (
    FORBIDDEN_SKILL_GAP_PHRASES,
    MAX_MISSING_REQUIRED_ITEMS,
    MIN_SUMMARY_CHARS,
    RecommendationEngine,
    _guard_key,
)
from app.schemas.cv import DateRange, ExperienceEntry, ProjectEntry
from app.schemas.job import EducationRequirement
from app.schemas.matching import EducationMatchResult
from app.schemas.recommendations import RecommendationBundle
from tests.fixtures.scoring_factories import (
    job_skill,
    make_cv,
    make_education_result,
    make_experience_entry,
    make_experience_result,
    make_job,
    make_keyword_result,
    make_project_result,
    make_semantic_result,
    make_skill_match,
    make_skill_report,
)


def _generate(settings: Settings, **overrides: object) -> RecommendationBundle:
    parts: dict[str, object] = {
        "semantic": make_semantic_result(),
        "skills": make_skill_report(
            matched_required=[make_skill_match("Python")],
            missing_required=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
        ),
        "experience": make_experience_result(),
        "education": make_education_result(),
        "keywords": make_keyword_result(),
        "projects": make_project_result(),
    }
    parts.update({key: value for key, value in overrides.items() if key in parts})
    breakdown = ScoreCalculator(settings).calculate(**parts)  # type: ignore[arg-type]

    scoring = {key: value for key, value in parts.items() if key != "semantic"}
    return RecommendationEngine(settings).generate(
        breakdown=breakdown,
        cv=overrides.get("cv") or make_cv(summary="Python ile backend servisleri geliştiriyorum."),
        job=overrides.get("job") or make_job(required=[job_skill("Python")]),
        **scoring,  # type: ignore[arg-type]
    )


def _ids(bundle: RecommendationBundle) -> list[str]:
    return [item.id for item in bundle.items]


# --------------------------------------------------------------- invariants
def test_a_matched_skill_never_produces_a_skill_gap(settings: Settings) -> None:
    report = make_skill_report(
        matched_required=[
            make_skill_match("Python"),
            make_skill_match("Docker", category=SkillCategory.DEVOPS),
        ],
        missing_required=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
        matched_preferred=[make_skill_match("Go")],
    )

    bundle = _generate(settings, skills=report)

    matched_names = {"Python", "Docker", "Go"}
    for item in bundle.items:
        if item.category is RecommendationCategory.SKILL_GAP:
            assert not matched_names.intersection(item.related_skills)
    assert "skill-gap-kafka" in _ids(bundle)


def test_bundle_counts_equal_the_real_per_priority_counts(settings: Settings) -> None:
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        missing_required=[
            make_skill_match(name, status=SkillMatchStatus.MISSING) for name in ("Kafka", "Redis")
        ],
        partial_required=[
            make_skill_match("Docker", status=SkillMatchStatus.PARTIAL, confidence=0.6)
        ],
        missing_preferred=[make_skill_match("Rust", status=SkillMatchStatus.MISSING)],
    )

    bundle = _generate(settings, skills=report)

    for priority, reported in (
        (RecommendationPriority.CRITICAL, bundle.critical_count),
        (RecommendationPriority.IMPORTANT, bundle.important_count),
        (RecommendationPriority.OPTIONAL, bundle.optional_count),
    ):
        assert reported == sum(1 for item in bundle.items if item.priority is priority)
    assert bundle.critical_count + bundle.important_count + bundle.optional_count == len(
        bundle.items
    )
    assert bundle.critical_count >= 2  # the two missing required skills


def test_identifiers_are_unique_and_deterministic(settings: Settings) -> None:
    first = _generate(settings)
    second = _generate(settings)

    assert _ids(first) == _ids(second)
    assert len(_ids(first)) == len(set(_ids(first)))
    assert first.model_dump() == second.model_dump()


def test_items_are_ordered_by_priority(settings: Settings) -> None:
    report = make_skill_report(
        matched_required=[make_skill_match("Python")],
        missing_required=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
        partial_required=[
            make_skill_match("Docker", status=SkillMatchStatus.PARTIAL, confidence=0.6)
        ],
        missing_preferred=[make_skill_match("Rust", status=SkillMatchStatus.MISSING)],
    )

    bundle = _generate(settings, skills=report)

    ranks = [item.priority.rank for item in bundle.items]
    assert ranks == sorted(ranks)


def test_skill_gap_wording_never_tells_the_candidate_to_claim_a_skill(
    settings: Settings,
) -> None:
    report = make_skill_report(
        missing_required=[
            make_skill_match(name, status=SkillMatchStatus.MISSING)
            for name in ("Kafka", "Redis", "Terraform")
        ]
    )

    bundle = _generate(settings, skills=report)

    gaps = [item for item in bundle.items if item.category is RecommendationCategory.SKILL_GAP]
    assert gaps
    for item in gaps:
        haystack = _guard_key(f"{item.title} {item.detail} {item.reason}")
        assert not [phrase for phrase in FORBIDDEN_SKILL_GAP_PHRASES if phrase in haystack]
        # The advice is always "acquire it first", never "list it".
        assert "öğren" in f"{item.title} {item.detail}"
        assert "Kanıtlayamadığın bir beceriyi beyan etme" in item.detail


def test_missing_required_items_are_capped(settings: Settings) -> None:
    report = make_skill_report(
        missing_required=[
            make_skill_match(f"Beceri{index:02d}", status=SkillMatchStatus.MISSING)
            for index in range(MAX_MISSING_REQUIRED_ITEMS + 4)
        ]
    )

    bundle = _generate(settings, skills=report)

    critical = [
        item
        for item in bundle.items
        if item.category is RecommendationCategory.SKILL_GAP
        and item.priority is RecommendationPriority.CRITICAL
    ]
    assert len(critical) == MAX_MISSING_REQUIRED_ITEMS


def test_a_preferred_gap_is_not_repeated_for_an_already_required_gap(
    settings: Settings,
) -> None:
    report = make_skill_report(
        missing_required=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
        missing_preferred=[make_skill_match("Kafka", status=SkillMatchStatus.MISSING)],
    )

    bundle = _generate(settings, skills=report)

    kafka_items = [item for item in bundle.items if "kafka" in item.id]
    assert len(kafka_items) == 1
    assert kafka_items[0].priority is RecommendationPriority.CRITICAL


# ------------------------------------------------------------------- rules
def test_a_partial_match_asks_for_a_concrete_usage_sentence(
    settings: Settings,
) -> None:
    report = make_skill_report(
        partial_required=[
            make_skill_match(
                "Docker",
                status=SkillMatchStatus.PARTIAL,
                confidence=0.6,
                cv_skill_name="docker-compose",
                category=SkillCategory.DEVOPS,
            )
        ]
    )

    bundle = _generate(settings, skills=report)

    item = next(entry for entry in bundle.items if entry.id == "skill-visibility-docker")
    assert item.category is RecommendationCategory.SKILL_VISIBILITY
    assert item.priority is RecommendationPriority.IMPORTANT
    assert "docker-compose" in item.detail
    assert "0,60" in item.detail
    assert item.related_cv_section is CVSectionType.SKILLS


def test_a_weakly_worded_match_suggests_the_postings_own_term(
    settings: Settings,
) -> None:
    report = make_skill_report(
        matched_required=[
            make_skill_match(
                "Kubernetes",
                confidence=0.88,
                match_type=MatchType.FUZZY,
                cv_skill_name="Kubernets",
                job_skill_name="Kubernetes",
                category=SkillCategory.DEVOPS,
            )
        ]
    )

    bundle = _generate(settings, skills=report)

    item = next(entry for entry in bundle.items if entry.id == "skill-wording-kubernetes")
    assert "bulanık metin benzerliği" in item.detail
    assert "Kubernets" in item.detail
    assert item.related_job_requirement == "Kubernetes"


def test_a_project_without_a_measured_outcome_is_flagged(settings: Settings) -> None:
    cv = make_cv(
        summary="Python ile backend servisleri geliştiriyorum ve test yazıyorum.",
        projects=[
            ProjectEntry(
                name="Sipariş servisi",
                description="FastAPI ile sipariş yönetimi servisi geliştirdim.",
                technologies=["Python"],
                has_quantified_outcome=False,
                confidence=0.8,
            )
        ],
    )

    bundle = _generate(settings, cv=cv)

    item = next(entry for entry in bundle.items if entry.id == "project-evidence-1")
    assert item.category is RecommendationCategory.PROJECT_EVIDENCE
    assert "'Sipariş servisi'" in item.title
    assert "tahmin" in item.detail  # never invent a number you did not measure


def test_a_project_with_a_measured_outcome_is_left_alone(settings: Settings) -> None:
    cv = make_cv(
        summary="Python ile backend servisleri geliştiriyorum ve test yazıyorum.",
        projects=[
            ProjectEntry(
                name="Sipariş servisi",
                description="Gecikmeyi %30 düşürdüm.",
                technologies=["Python"],
                has_quantified_outcome=True,
                confidence=0.8,
            )
        ],
    )

    bundle = _generate(settings, cv=cv)

    assert not any(item.id.startswith("project-evidence") for item in bundle.items)


def test_an_undated_experience_entry_asks_for_real_dates(settings: Settings) -> None:
    cv = make_cv(
        summary="Python ile backend servisleri geliştiriyorum ve test yazıyorum.",
        experiences=[
            ExperienceEntry(
                title="Yazılım Geliştirici",
                organization="Kurgu Yazılım",
                period=None,
                description="Python ile servis geliştirdim.",
                confidence=0.6,
            ),
            make_experience_entry(),
        ],
    )

    bundle = _generate(settings, cv=cv)

    item = next(entry for entry in bundle.items if entry.id == "experience-dates-1")
    assert "Yazılım Geliştirici" in item.title
    assert "1 deneyim kaydı var" in item.reason


def test_an_unusable_period_counts_as_undated(settings: Settings) -> None:
    cv = make_cv(
        summary="Python ile backend servisleri geliştiriyorum ve test yazıyorum.",
        experiences=[
            ExperienceEntry(
                title="Stajyer",
                period=DateRange(
                    start=None, end=None, is_current=False, raw_text="geçen yaz", confidence=0.2
                ),
                description="Staj yaptım.",
                confidence=0.4,
            )
        ],
    )

    bundle = _generate(settings, cv=cv)

    assert any(item.id == "experience-dates-1" for item in bundle.items)


def test_an_experience_gap_is_reframed_never_inflated(settings: Settings) -> None:
    bundle = _generate(
        settings,
        experience=make_experience_result(
            verdict=ExperienceFitVerdict.INSUFFICIENT,
            score=27.5,
            detected_months=9,
            required_years=3.0,
        ),
    )

    item = next(entry for entry in bundle.items if entry.id == "experience-gap")
    assert "Süreyi olduğundan uzun gösterme" in item.detail
    assert "en az 3 yıl" in item.detail
    assert "9 ay" in item.detail


def test_no_experience_recommendation_when_the_requirement_is_met(
    settings: Settings,
) -> None:
    bundle = _generate(settings, experience=make_experience_result())

    assert not any(item.id == "experience-gap" for item in bundle.items)


def _master_degree_job() -> object:
    return make_job(
        required=[job_skill("Python")],
        education_requirement=EducationRequirement(
            minimum_level=EducationLevel.MASTER,
            fields_of_study=["Bilgisayar Mühendisliği"],
            raw_text="Yüksek lisans mezunu",
            confidence=0.8,
            is_specified=True,
        ),
    )


def test_a_level_gap_asks_for_evidence_not_for_a_degree_the_cv_lacks(
    settings: Settings,
) -> None:
    bundle = _generate(
        settings,
        job=_master_degree_job(),
        education=EducationMatchResult(
            verdict=EducationFitVerdict.PARTIAL,
            required_level=EducationLevel.MASTER.value,
            detected_level=EducationLevel.BACHELOR.value,
            field_match=True,
            matched_fields=["Bilgisayar Mühendisliği"],
            is_ongoing=False,
            score=45.0,
            confidence=0.7,
            explanation="İlan yüksek lisans derecesi istiyor; CV'de lisans tespit edildi.",
        ),
    )

    item = next(entry for entry in bundle.items if entry.id == "education-gap")
    assert item.priority is RecommendationPriority.OPTIONAL
    assert "İlan yüksek lisans seviyesinde eğitim bekliyor" in item.detail
    assert "CV'de lisans tespit edildi" in item.detail
    assert "dersler, bitirme projesi ve sertifikalarla destekle" in item.detail
    assert "yüksek lisans yaptığını yaz" not in item.detail
    assert item.related_job_requirement == "Yüksek lisans mezunu"


def test_a_field_gap_says_the_diploma_cannot_be_changed(settings: Settings) -> None:
    bundle = _generate(
        settings,
        job=_master_degree_job(),
        education=EducationMatchResult(
            verdict=EducationFitVerdict.MEETS,
            required_level=EducationLevel.MASTER.value,
            detected_level=EducationLevel.MASTER.value,
            field_match=False,
            matched_fields=[],
            is_ongoing=False,
            score=75.0,
            confidence=0.7,
            explanation="Alan eşleşmesi bulunamadı.",
        ),
    )

    item = next(entry for entry in bundle.items if entry.id == "education-gap")
    assert "Diplomanın alanını değiştiremezsin" in item.detail
    assert "bitirme projeni ve sertifikalarını" in item.detail


def test_no_education_recommendation_when_the_requirement_is_met(
    settings: Settings,
) -> None:
    bundle = _generate(settings, education=make_education_result())

    assert not any(item.id == "education-gap" for item in bundle.items)


def test_a_short_summary_triggers_the_structure_recommendation(
    settings: Settings,
) -> None:
    short = make_cv(summary="Merhaba.")
    absent = make_cv()

    with_short = _generate(settings, cv=short)
    with_none = _generate(settings, cv=absent)

    short_item = next(item for item in with_short.items if item.id == "structure-summary")
    none_item = next(item for item in with_none.items if item.id == "structure-summary")
    assert len("Merhaba.") < MIN_SUMMARY_CHARS
    assert "8 karakter" in short_item.detail
    assert "özet bölümü tespit edilemedi" in none_item.detail
    assert "Python Backend Developer" in short_item.detail


def test_a_long_enough_summary_produces_no_structure_recommendation(
    settings: Settings,
) -> None:
    cv = make_cv(
        summary=(
            "Python ve FastAPI ile mikroservis geliştiren bir backend geliştiricisiyim; "
            "ölçeklenebilir servisler kuruyorum."
        )
    )

    bundle = _generate(settings, cv=cv)

    assert not any(item.id == "structure-summary" for item in bundle.items)


def test_a_keyword_recommendation_only_fires_on_related_cv_content(
    settings: Settings,
) -> None:
    cv = make_cv(
        summary="Python ile ödeme servisleri geliştiriyorum ve test yazıyorum.",
        keywords=["ödeme", "servis"],
    )
    keywords = make_keyword_result(
        covered=["mikroservis"],
        missing=["ödeme altyapısı", "kuantum bilişim"],
    )

    bundle = _generate(settings, cv=cv, keywords=keywords)

    ids = _ids(bundle)
    assert any(item.startswith("keyword-coverage-odeme") for item in ids)
    assert not any("kuantum" in item for item in ids)


def test_no_keyword_recommendations_when_the_component_is_unavailable(
    settings: Settings,
) -> None:
    bundle = _generate(
        settings, keywords=make_keyword_result(covered=[], missing=[], confidence=0.0)
    )

    assert not any(item.id.startswith("keyword-coverage") for item in bundle.items)


# ------------------------------------------------------------------ impact
def test_expected_impact_quotes_the_components_real_numbers(
    settings: Settings,
) -> None:
    bundle = _generate(settings)

    kafka = next(item for item in bundle.items if item.id == "skill-gap-kafka")
    assert kafka.expected_impact is not None
    assert "Zorunlu yetkinlik uyumu" in kafka.expected_impact
    assert "/100" in kafka.expected_impact
    assert "%" in kafka.expected_impact


def test_expected_impact_says_when_a_component_was_dropped(settings: Settings) -> None:
    bundle = _generate(
        settings,
        projects=make_project_result(score=0.0, confidence=0.0, has_projects=False),
        cv=make_cv(
            summary="Python ile backend servisleri geliştiriyorum ve test yazıyorum.",
            projects=[],
        ),
    )

    kafka = next(item for item in bundle.items if item.id == "skill-gap-kafka")
    assert kafka.expected_impact is not None


def test_slugs_survive_punctuation_heavy_skill_names(settings: Settings) -> None:
    report = make_skill_report(
        missing_required=[
            make_skill_match("C++", status=SkillMatchStatus.MISSING),
            make_skill_match("C#", status=SkillMatchStatus.MISSING),
            make_skill_match("Node.js", status=SkillMatchStatus.MISSING),
        ]
    )

    bundle = _generate(settings, skills=report)

    ids = _ids(bundle)
    assert "skill-gap-c-plus-plus" in ids
    assert "skill-gap-c-sharp" in ids
    assert "skill-gap-node-js" in ids
    assert all(item.replace("-", "").isalnum() for item in ids)


def test_an_empty_analysis_produces_no_contradictory_advice(
    settings: Settings,
) -> None:
    bundle = _generate(
        settings,
        skills=make_skill_report(),
        experience=make_experience_result(
            verdict=ExperienceFitVerdict.NOT_REQUIRED,
            score=0.0,
            confidence=0.0,
            required_years=None,
            detected_months=None,
        ),
        education=make_education_result(
            verdict=EducationFitVerdict.NOT_REQUIRED, score=0.0, confidence=0.0
        ),
        keywords=make_keyword_result(covered=[], missing=[], confidence=0.0),
        projects=make_project_result(score=0.0, confidence=0.0, has_projects=False),
    )

    assert not any(item.category is RecommendationCategory.SKILL_GAP for item in bundle.items)
    assert bundle.critical_count == 0
    assert len(bundle.items) == bundle.optional_count + bundle.important_count


@pytest.mark.parametrize("phrase", FORBIDDEN_SKILL_GAP_PHRASES)
def test_every_forbidden_phrase_is_a_normalised_guard_key(phrase: str) -> None:
    assert _guard_key(phrase) == phrase
