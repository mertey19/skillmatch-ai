"""Skill extraction: overlap suppression, ambiguity guards and confidence."""

from __future__ import annotations

import pytest

from app.domain.enums import CVSectionType, EvidenceKind, RequirementLevel, SkillCategory
from app.nlp.skill_extractor import SkillExtractor
from app.nlp.taxonomy import SkillTaxonomy
from app.schemas.cv import CVSection, Skill

#: A CV that talks about running a restaurant and nothing else.
RESTAURANT_CV = """Restoran Müdürü olarak 40 kişilik salon ve mutfak ekibini yönettim.
Menü planlaması, maliyet kontrolü ve stok takibi süreçlerini yürüttüm.
Tedarikçi sözleşmelerini müzakere ettim ve haftalık ciro raporları hazırladım.
Müşteri memnuniyeti anketlerini değerlendirip servis akışını yeniden kurguladım.
Hijyen denetimlerine hazırlık yaptım ve personel eğitim programını oluşturdum."""


@pytest.fixture
def extractor(taxonomy: SkillTaxonomy) -> SkillExtractor:
    return SkillExtractor(taxonomy)


def section(section_type: CVSectionType, content: str, heading: str = "Başlık") -> CVSection:
    return CVSection(
        section_type=section_type,
        heading=heading,
        content=content,
        start_line=0,
        end_line=content.count("\n"),
        confidence=0.9,
    )


def names(skills: list[Skill]) -> list[str]:
    return [skill.canonical_name for skill in skills]


# ---------------------------------------------------------- overlap suppression
def test_rest_api_is_not_reported_as_a_bare_rest(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_text(
        "REST API tasarımı ve dokümantasyonu yaptım.", EvidenceKind.SKILLS
    )
    assert names(found) == ["REST API"]
    assert found[0].surface_form == "REST API"
    assert found[0].occurrences == 1


def test_c_plus_plus_is_never_harvested_as_c(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_text(
        "C++ ve C# ile masaüstü yazılım geliştirdim.", EvidenceKind.SKILLS
    )
    assert sorted(names(found)) == ["C#", "C++"]
    assert "C" not in names(found)


def test_c_plus_plus_wins_the_span_even_when_c_context_is_present(
    extractor: SkillExtractor,
) -> None:
    """``gömülü``/``pointer`` satisfy the ``C`` rule, but the span is claimed."""
    found = extractor.extract_from_text(
        "C++ ile gömülü sistemlerde pointer yönetimi yaptım.", EvidenceKind.EXPERIENCE
    )
    assert names(found) == ["C++"]


def test_bare_c_is_extracted_when_its_context_is_present(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_text(
        "Gömülü sistemlerde C ve pointer kullanımı üzerine çalıştım.", EvidenceKind.SKILLS
    )
    assert names(found) == ["C"]


def test_version_suffixed_symbol_names_are_still_matched(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_text("C++11 standardını kullandım.", EvidenceKind.SKILLS)
    assert names(found) == ["C++"]


def test_a_surface_form_glued_into_a_longer_word_is_not_matched(
    extractor: SkillExtractor,
) -> None:
    found = extractor.extract_from_text(
        "Pythonic yaklaşımlar ve javascripty söylemler ilgimi çekiyor.", EvidenceKind.SKILLS
    )
    assert names(found) == []


# --------------------------------------------------------------- ambiguity guard
def test_cv_alone_must_not_become_computer_vision(
    extractor: SkillExtractor, taxonomy: SkillTaxonomy
) -> None:
    """The single most important false positive this project must not make."""
    sentence = "CV'mi ekte gönderiyorum, ilginiz için teşekkür ederim."
    rule = taxonomy.ambiguity_rule("cv")
    assert rule is not None
    assert rule.is_satisfied(sentence) is False

    found = extractor.extract_from_text(sentence, EvidenceKind.SUMMARY)
    assert "Computer Vision" not in names(found)

    from_cv = extractor.extract_from_cv(
        [
            section(CVSectionType.SUMMARY, sentence),
            section(CVSectionType.SKILLS, "Python, SQL, Excel"),
        ]
    )
    assert "Computer Vision" not in names(from_cv)
    assert "Python" in names(from_cv)


def test_computer_vision_is_extracted_from_an_unambiguous_wording(
    extractor: SkillExtractor,
) -> None:
    found = extractor.extract_from_cv(
        [
            section(CVSectionType.SKILLS, "OpenCV, PyTorch"),
            section(CVSectionType.PROJECTS, "Görüntü işleme tabanlı nesne tespiti projesi."),
        ]
    )
    assert "Computer Vision" in names(found)
    assert "OpenCV" in names(found)


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("RStudio ve ggplot ile R üzerinde analiz yaptım.", "R"),
        ("Golang ile servis yazdım, Go tercih ediyorum.", "Go"),
        ("Makine öğrenmesi projelerinde ML modelleri eğittim.", "Machine Learning"),
    ],
)
def test_short_tokens_are_accepted_when_their_context_is_present(
    extractor: SkillExtractor, sentence: str, expected: str
) -> None:
    assert expected in names(extractor.extract_from_text(sentence, EvidenceKind.SKILLS))


@pytest.mark.parametrize(
    ("sentence", "forbidden"),
    [
        ("Bugün ML toplantısı vardı ve tutanağı yazdım.", "Machine Learning"),
        ("Let's go to the meeting room together.", "Go"),
    ],
)
def test_short_tokens_are_dropped_without_their_context(
    extractor: SkillExtractor, sentence: str, forbidden: str
) -> None:
    assert forbidden not in names(extractor.extract_from_text(sentence, EvidenceKind.OTHER))


def test_the_ambiguity_context_is_read_from_the_whole_cv_not_one_section(
    extractor: SkillExtractor,
) -> None:
    """``golang`` lives in the projects block, ``Go`` in the skills block."""
    sections = [
        section(CVSectionType.SKILLS, "Go, Docker"),
        section(CVSectionType.PROJECTS, "Golang ile yazılmış bir mesaj kuyruğu."),
    ]
    assert "Go" in names(extractor.extract_from_cv(sections))
    assert "Go" not in names(extractor.extract_from_cv([sections[0]]))


# ------------------------------------------------------------ negative contexts
def test_a_negated_requirement_is_not_created(extractor: SkillExtractor) -> None:
    found = extractor.find_requirements(
        "Kubernetes bilgisi aranmamaktadır.", RequirementLevel.REQUIRED
    )
    assert found == []


def test_negation_only_suppresses_its_own_sentence(extractor: SkillExtractor) -> None:
    found = extractor.find_requirements(
        "Python bilgisi zorunludur.\nKubernetes bilgisi aranmamaktadır.",
        RequirementLevel.REQUIRED,
    )
    assert [item.canonical_name for item in found] == ["Python"]


# ------------------------------------------------------ false positive prevention
def test_a_restaurant_cv_yields_no_programming_skills(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_cv([section(CVSectionType.EXPERIENCE, RESTAURANT_CV)])
    assert names(found) == []


# -------------------------------------------------------------------- confidence
@pytest.mark.parametrize(
    ("evidence_kind", "expected"),
    [
        (EvidenceKind.SKILLS, 0.95),
        (EvidenceKind.EXPERIENCE, 0.85),
        (EvidenceKind.PROJECT, 0.85),
        (EvidenceKind.EDUCATION, 0.70),
        (EvidenceKind.SUMMARY, 0.70),
        (EvidenceKind.CERTIFICATION, 0.70),
        (EvidenceKind.OTHER, 0.70),
    ],
)
def test_base_confidence_depends_on_where_the_skill_was_found(
    extractor: SkillExtractor, evidence_kind: EvidenceKind, expected: float
) -> None:
    found = extractor.extract_from_text("Python kullandım.", evidence_kind)
    assert found[0].confidence == pytest.approx(expected)
    assert found[0].evidence_kind is evidence_kind


def test_repeated_mentions_add_a_bounded_bonus(extractor: SkillExtractor) -> None:
    twice = extractor.extract_from_text("Python öğrendim. Python yazdım.", EvidenceKind.EDUCATION)
    assert twice[0].occurrences == 2
    assert twice[0].confidence == pytest.approx(0.73)

    many = extractor.extract_from_text(
        "Python. Python. Python. Python. Python.", EvidenceKind.SKILLS
    )
    assert many[0].occurrences == 5
    assert many[0].confidence == pytest.approx(0.98)


def test_soft_skills_stay_below_their_ceiling(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_text(
        "İletişim becerileri güçlü. İletişim becerileri önemli. İletişim becerileri şart.",
        EvidenceKind.SKILLS,
    )
    assert found[0].canonical_name == "Communication"
    assert found[0].category is SkillCategory.SOFT_SKILLS
    assert found[0].occurrences == 3
    assert found[0].confidence == pytest.approx(0.80)


def test_mentions_are_merged_across_sections_keeping_the_strongest_evidence(
    extractor: SkillExtractor,
) -> None:
    found = extractor.extract_from_cv(
        [
            section(CVSectionType.EXPERIENCE, "Python ile servis geliştirdim."),
            section(CVSectionType.SKILLS, "Python, Docker"),
        ]
    )
    python = next(skill for skill in found if skill.canonical_name == "Python")
    assert python.evidence_kind is EvidenceKind.SKILLS
    assert python.occurrences == 2
    assert python.confidence == pytest.approx(0.98)


def test_results_are_ordered_by_confidence_then_name(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_cv(
        [
            section(CVSectionType.SKILLS, "Docker, Python, Ansible"),
            section(CVSectionType.EXPERIENCE, "Terraform ile altyapı yazdım."),
        ]
    )
    keys = [(-skill.confidence, skill.canonical_name) for skill in found]
    assert keys == sorted(keys)
    assert names(found)[-1] == "Terraform"


# ---------------------------------------------------------------------- evidence
def test_evidence_is_the_pii_redacted_sentence(extractor: SkillExtractor) -> None:
    found = extractor.extract_from_text(
        "Docker ile dağıtım yaptım, iletisim aday@example.com uzerinden.", EvidenceKind.SKILLS
    )
    docker = next(skill for skill in found if skill.canonical_name == "Docker")
    assert docker.evidence is not None
    assert "aday@example.com" not in docker.evidence
    assert "[e-posta]" in docker.evidence
    assert docker.evidence.startswith("Docker ile dağıtım yaptım")


def test_evidence_is_truncated(extractor: SkillExtractor) -> None:
    sentence = "Python " + "ve ölçeklenebilir servisler " * 30
    found = extractor.extract_from_text(sentence, EvidenceKind.SKILLS)
    evidence = found[0].evidence
    assert evidence is not None
    # 200 characters of quote plus the ellipsis that marks the cut.
    assert len(evidence) <= 201
    assert evidence.endswith("…")
    assert len(sentence) > 400


# ------------------------------------------------------------------ requirements
def test_find_requirements_stamps_the_level_and_the_category(
    extractor: SkillExtractor,
) -> None:
    found = extractor.find_requirements(
        "Docker ve PostgreSQL deneyimi tercih sebebidir.", RequirementLevel.PREFERRED
    )
    by_name = {item.canonical_name: item for item in found}
    assert set(by_name) == {"Docker", "PostgreSQL"}
    assert by_name["Docker"].requirement_level is RequirementLevel.PREFERRED
    assert by_name["Docker"].is_required is False
    assert by_name["PostgreSQL"].category is SkillCategory.DATABASES
    assert by_name["PostgreSQL"].surface_form == "PostgreSQL"


def test_find_requirements_uses_the_neutral_base_confidence(extractor: SkillExtractor) -> None:
    found = extractor.find_requirements("Redis bilgisi gereklidir.", RequirementLevel.REQUIRED)
    assert found[0].confidence == pytest.approx(0.70)
    assert found[0].is_required is True


# ----------------------------------------------------------------------- empties
@pytest.mark.parametrize("text", ["", "   ", "\n\n \t"])
def test_blank_input_yields_nothing(extractor: SkillExtractor, text: str) -> None:
    assert extractor.extract_from_text(text, EvidenceKind.SKILLS) == []
    assert extractor.find_requirements(text, RequirementLevel.REQUIRED) == []


def test_extract_from_cv_without_sections_yields_nothing(extractor: SkillExtractor) -> None:
    assert extractor.extract_from_cv([]) == []
