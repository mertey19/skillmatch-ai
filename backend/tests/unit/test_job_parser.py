"""Job posting parsing: requirement levels, seniority, demands and warnings."""

from __future__ import annotations

import re
from collections.abc import Sequence

import pytest

from app.core.exceptions import EmptyJobDescriptionError
from app.domain.enums import (
    EducationLevel,
    Language,
    LanguagePreference,
    RequirementLevel,
    SeniorityLevel,
    SkillCategory,
)
from app.parsers.job_parser import (
    NO_HEADING_WARNING,
    NO_REQUIRED_BLOCK_WARNING,
    NO_TITLE_WARNING,
    RESPONSIBILITIES_FALLBACK_WARNING,
    JobParser,
)
from app.schemas.job import ParsedJobDescription, SkillRequirement

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

TURKISH_POSTING = """Kıdemli Python Backend Geliştirici (m/f/d) - Remote

Şirket Hakkında
Yenilikçi bir fintek şirketiyiz ve ödeme altyapısı geliştiriyoruz.

Sorumluluklar
- REST API tasarlamak ve geliştirmek
- Mikroservis mimarisinde çalışmak
- Kod incelemesi yapmak ve genç geliştiricilere mentorluk etmek

Aranan Nitelikler
- En az 5 yıl Python ile backend geliştirme deneyimi
- PostgreSQL ve Redis konusunda hakimiyet
- Docker ve Kubernetes zorunludur
- Bilgisayar Mühendisliği veya ilgili bölümlerden lisans mezunu olmak
- İngilizce B2 seviyesinde

Tercih Sebebi
- Kafka deneyimi
- Terraform bilgisi artıdır

Yan Haklar
- Özel sağlık sigortası
"""

ENGLISH_POSTING = """Senior Data Engineer

Responsibilities:
- Build and maintain ETL pipelines
- Own data quality monitoring and alerting

Requirements:
- 3+ years of experience with Python and SQL
- Strong knowledge of Apache Airflow; Docker is mandatory
- Bachelor's degree in Computer Science or a related field

Nice to have:
- Experience with dbt
- Snowflake exposure is a plus
"""

#: A posting with no block headings at all: every level comes from the wording.
INLINE_POSTING = """Backend Developer

Python ve Django ile geliştirme yapılması zorunludur.
Kubernetes bilgisi tercihen aranmaktadır.
GraphQL deneyimi artıdır.
Adayların en az 3 yıl deneyimi olmalıdır ve lisans mezunu olmaları gerekmektedir.
Takım çalışmasına yatkın olmak önemlidir.
"""

#: Five opening lines that are all too long to be a role name.
POSTING_WITHOUT_TITLE = (
    "Bu ilan metni oldukça uzun bir açılış cümlesiyle başlıyor ve başlık olarak "
    "değerlendirilemeyecek kadar fazla kelime içeriyor.\n"
    "İkinci satır da aynı şekilde uzun bir cümledir ve rolün adını hiçbir biçimde "
    "içermemektedir, bu yüzden başlık sayılmaz.\n"
    "Üçüncü satır yine uzun bir açıklama cümlesidir ve pozisyonun adını hiçbir "
    "biçimde belirtmemektedir, sadece bağlam verir.\n"
    "Dördüncü satır da uzundur ve yalnızca şirketin kültüründen bahsetmektedir, "
    "dolayısıyla başlık olarak kullanılamaz.\n"
    "Beşinci satır da uzun olduğu için başlık taraması sonuçsuz kalır ve ilan "
    "başlıksız olarak kabul edilmek zorundadır.\n"
    "\n"
    "Aranan Nitelikler\n"
    "- Python bilgisi zorunludur\n"
    "- Git kullanımı gereklidir\n"
)

REQUIREMENT_TAIL = "\n- Git kullanımı zorunludur\n- Docker bilgisi gereklidir\n"
REQUIREMENT_HEAD = (
    "Backend Developer\n\nSorumluluklar\n- Servis geliştirmek\n\nAranan Nitelikler\n- "
)


@pytest.fixture
def job_parser() -> JobParser:
    return JobParser()


def with_requirement(job_parser: JobParser, requirement: str) -> ParsedJobDescription:
    """Parse a minimal posting whose requirements block holds ``requirement``."""
    return job_parser.parse(REQUIREMENT_HEAD + requirement + REQUIREMENT_TAIL)


def names(requirements: Sequence[SkillRequirement]) -> list[str]:
    return [item.canonical_name for item in requirements]


# ---------------------------------------------------------------- empty input
def test_a_posting_below_the_minimum_length_is_rejected(job_parser: JobParser) -> None:
    with pytest.raises(EmptyJobDescriptionError) as error:
        job_parser.parse("Python geliştirici aranıyor.")
    assert error.value.code == "EMPTY_JOB_DESCRIPTION"
    assert error.value.status_code == 400


def test_a_posting_without_content_tokens_is_rejected(job_parser: JobParser) -> None:
    with pytest.raises(EmptyJobDescriptionError):
        job_parser.parse("- " * 200)


# --------------------------------------------------------- required/preferred
def test_headings_assign_the_requirement_level(job_parser: JobParser) -> None:
    job = job_parser.parse(TURKISH_POSTING)
    assert sorted(names(list(job.required_skills))) == [
        "Docker",
        "Kubernetes",
        "PostgreSQL",
        "Python",
        "Redis",
    ]
    assert sorted(names(list(job.preferred_skills))) == ["Apache Kafka", "Terraform"]
    assert all(item.is_required for item in job.required_skills)
    assert all(not item.is_required for item in job.preferred_skills)
    assert job.required_skill_count == 5
    assert job.preferred_skill_count == 2

    levels = {section.heading: section.requirement_level for section in job.sections}
    assert levels["Aranan Nitelikler"] is RequirementLevel.REQUIRED
    assert levels["Tercih Sebebi"] is RequirementLevel.PREFERRED
    assert levels["Sorumluluklar"] is RequirementLevel.UNSPECIFIED


def test_english_headings_assign_the_requirement_level(job_parser: JobParser) -> None:
    job = job_parser.parse(ENGLISH_POSTING)
    assert sorted(names(list(job.required_skills))) == [
        "Apache Airflow",
        "Docker",
        "Python",
        "SQL",
    ]
    assert sorted(names(list(job.preferred_skills))) == ["Snowflake", "dbt"]
    assert job.language is Language.EN


def test_inline_markers_assign_the_level_without_any_heading(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(INLINE_POSTING)
    assert sorted(names(list(job.required_skills))) == ["Django", "Python"]
    assert sorted(names(list(job.preferred_skills))) == ["GraphQL", "Kubernetes"]
    assert NO_HEADING_WARNING in job.parse_warnings
    assert NO_REQUIRED_BLOCK_WARNING in job.parse_warnings


def test_a_preferred_marker_downgrades_one_bullet_of_a_required_block(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(
        "Backend Developer\n\n"
        "Aranan Nitelikler\n"
        "- Python bilgisi zorunludur\n"
        "- Docker deneyimi gereklidir\n"
        "- Tercihen Kubernetes bilgisi\n\n"
        "Sorumluluklar\n- Servis geliştirmek ve bakımını yapmak\n"
    )
    assert sorted(names(list(job.required_skills))) == ["Docker", "Python"]
    assert names(list(job.preferred_skills)) == ["Kubernetes"]


def test_unlabelled_skills_stay_out_of_both_lists_when_a_required_block_exists(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(
        "Backend Developer\n\n"
        "Şirket Hakkında\n"
        "Redis tabanlı bir altyapımız var ve Grafana ile izliyoruz.\n\n"
        "Sorumluluklar\n"
        "- Ansible ile otomasyon yazmak\n"
        "- Servisleri izlemek\n\n"
        "Aranan Nitelikler\n"
        "- Python bilgisi zorunludur\n"
        "- Docker deneyimi gereklidir\n"
    )
    assert sorted(names(list(job.required_skills))) == ["Docker", "Python"]
    assert job.preferred_skills == []
    assert {"Ansible", "Grafana", "Redis"} <= set(job.domain_keywords)
    assert any("anahtar kelime olarak" in warning for warning in job.parse_warnings)


def test_unlabelled_skills_are_promoted_when_there_is_no_required_block(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(
        "Frontend Developer\n\n"
        "Sorumluluklar\n"
        "- React ile arayüz geliştirmek ve testlerini yazmak\n"
        "- TypeScript kullanarak bileşen kütüphanesi kurmak\n"
        "- Tasarım ekibiyle birlikte çalışmak ve geri bildirim vermek\n"
    )
    assert sorted(names(list(job.required_skills))) == ["React", "TypeScript"]
    assert all(item.requirement_level is RequirementLevel.REQUIRED for item in job.required_skills)
    assert NO_REQUIRED_BLOCK_WARNING in job.parse_warnings


def test_a_negated_technology_never_becomes_a_requirement(job_parser: JobParser) -> None:
    job = with_requirement(job_parser, "Kubernetes bilgisi aranmamaktadır")
    assert "Kubernetes" not in names(list(job.required_skills))
    assert "Kubernetes" not in names(list(job.preferred_skills))
    assert "Git" in names(list(job.required_skills))


def test_soft_skills_are_reported_separately_from_hard_requirements(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(
        "Backend Developer\n\n"
        "Aranan Nitelikler\n"
        "- Python bilgisi zorunludur\n"
        "- Güçlü iletişim becerileri gereklidir\n"
        "- Docker deneyimi gereklidir\n\n"
        "Sorumluluklar\n- Servis geliştirmek ve bakımını yapmak\n"
    )
    assert job.soft_skill_expectations == ["Communication"]
    assert sorted(names(list(job.required_skills))) == ["Docker", "Python"]
    assert all(
        item.category is not SkillCategory.SOFT_SKILLS
        for item in (*job.required_skills, *job.preferred_skills)
    )


# ------------------------------------------------------------ title/seniority
@pytest.mark.parametrize(
    ("title_line", "seniority"),
    [
        ("Stajyer Yazılım Geliştirici", SeniorityLevel.INTERN),
        ("Junior Frontend Developer", SeniorityLevel.JUNIOR),
        ("Mid-level Backend Engineer", SeniorityLevel.MID),
        ("Kıdemli Veri Bilimci", SeniorityLevel.SENIOR),
        ("Takım Lideri - Platform Ekibi", SeniorityLevel.LEAD),
        ("Yazılım Geliştirici", SeniorityLevel.UNKNOWN),
    ],
)
def test_seniority_is_read_from_the_title(
    job_parser: JobParser, title_line: str, seniority: SeniorityLevel
) -> None:
    job = job_parser.parse(
        f"{title_line}\n\n"
        "Sorumluluklar\n- Uygulama geliştirmek ve test etmek\n\n"
        "Aranan Nitelikler\n- Python bilgisi zorunludur\n- Git kullanımı gereklidir\n"
    )
    assert job.seniority is seniority
    assert job.title == title_line


def test_the_title_loses_its_decoration_but_keeps_the_role(job_parser: JobParser) -> None:
    job = job_parser.parse(TURKISH_POSTING)
    assert job.title == "Kıdemli Python Backend Geliştirici"
    assert job.seniority is SeniorityLevel.SENIOR


def test_a_posting_whose_opening_lines_are_prose_has_no_title(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(POSTING_WITHOUT_TITLE)
    assert job.title is None
    assert NO_TITLE_WARNING in job.parse_warnings
    assert "Python" in names(list(job.required_skills))


# ------------------------------------------------------------------ experience
@pytest.mark.parametrize(
    ("wording", "min_years", "max_years", "confidence"),
    [
        ("En az 3 yıl Python deneyimi", 3.0, None, 0.95),
        ("Minimum 4 years of experience with Java", 4.0, None, 0.95),
        ("At least 2 years of professional experience", 2.0, None, 0.95),
        ("3-5 yıl arası deneyim", 3.0, 5.0, 0.90),
        ("3 to 5 years of experience in data engineering", 3.0, 5.0, 0.90),
        ("2 yıl ve üzeri deneyim", 2.0, None, 0.90),
        ("3+ yıl backend deneyimi", 3.0, None, 0.85),
        ("5 years of experience building APIs", 5.0, None, 0.80),
    ],
)
def test_years_of_experience_wordings(
    job_parser: JobParser,
    wording: str,
    min_years: float,
    max_years: float | None,
    confidence: float,
) -> None:
    requirement = with_requirement(job_parser, wording).experience_requirement
    assert requirement.is_specified is True
    assert requirement.min_years == pytest.approx(min_years)
    if max_years is None:
        assert requirement.max_years is None
    else:
        assert requirement.max_years == pytest.approx(max_years)
    assert requirement.confidence == pytest.approx(confidence)
    assert requirement.raw_text


def test_an_unstated_experience_demand_is_not_invented(job_parser: JobParser) -> None:
    requirement = with_requirement(job_parser, "Python bilgisi").experience_requirement
    assert requirement.is_specified is False
    assert requirement.min_years is None
    assert requirement.max_years is None
    assert requirement.confidence == pytest.approx(0.0)


# ------------------------------------------------------------------- education
def test_a_turkish_education_demand_is_read(job_parser: JobParser) -> None:
    requirement = job_parser.parse(TURKISH_POSTING).education_requirement
    assert requirement.is_specified is True
    assert requirement.minimum_level is EducationLevel.BACHELOR
    assert "Bilgisayar Mühendisliği" in requirement.fields_of_study
    assert requirement.confidence == pytest.approx(0.9)
    assert requirement.raw_text is not None


def test_an_english_education_demand_is_read(job_parser: JobParser) -> None:
    requirement = job_parser.parse(ENGLISH_POSTING).education_requirement
    assert requirement.minimum_level is EducationLevel.BACHELOR
    assert "Computer Science" in requirement.fields_of_study


def test_students_and_new_graduates_are_detected(job_parser: JobParser) -> None:
    students = with_requirement(job_parser, "Son sınıf öğrencisi olmak").education_requirement
    graduates = with_requirement(
        job_parser, "Yeni mezunlar da değerlendirilecektir"
    ).education_requirement
    assert students.accepts_students is True
    assert graduates.accepts_new_graduates is True
    assert graduates.accepts_students is False


def test_a_preferred_degree_above_the_minimum_is_kept(job_parser: JobParser) -> None:
    job = job_parser.parse(
        "Data Scientist\n\n"
        "Aranan Nitelikler\n- Lisans mezunu olmak zorunludur\n"
        "- Python bilgisi gereklidir\n\n"
        "Tercih Sebebi\n- Yüksek lisans derecesi\n"
    )
    requirement = job.education_requirement
    assert requirement.minimum_level is EducationLevel.BACHELOR
    assert requirement.preferred_level is EducationLevel.MASTER


def test_an_unstated_education_demand_is_not_invented(job_parser: JobParser) -> None:
    requirement = with_requirement(job_parser, "Python bilgisi").education_requirement
    assert requirement.is_specified is False
    assert requirement.minimum_level is EducationLevel.UNKNOWN
    assert requirement.preferred_level is EducationLevel.UNKNOWN
    assert requirement.fields_of_study == []
    assert requirement.raw_text is None


def test_the_company_blurb_is_not_read_as_an_education_demand(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(
        "Backend Developer\n\n"
        "Şirket Hakkında\n"
        "Üniversite iş birlikleriyle büyüyen bir teknoloji şirketiyiz.\n\n"
        "Sorumluluklar\n- Servis geliştirmek ve bakımını yapmak\n\n"
        "Aranan Nitelikler\n- Python bilgisi zorunludur\n- Git kullanımı gereklidir\n"
    )
    assert job.education_requirement.is_specified is False


# ------------------------------------------------------------ responsibilities
def test_responsibilities_come_from_their_own_block(job_parser: JobParser) -> None:
    job = job_parser.parse(TURKISH_POSTING)
    assert job.responsibilities == [
        "REST API tasarlamak ve geliştirmek",
        "Mikroservis mimarisinde çalışmak",
        "Kod incelemesi yapmak ve genç geliştiricilere mentorluk etmek",
    ]
    assert RESPONSIBILITIES_FALLBACK_WARNING not in job.parse_warnings


def test_responsibilities_fall_back_to_the_body_and_say_so(job_parser: JobParser) -> None:
    job = job_parser.parse(
        "Data Analyst\n\n"
        "- Raporları hazırlamak ve dağıtmak\n"
        "- Veri kalitesini izlemek ve iyileştirmek\n"
        "- Python bilgisi zorunludur\n"
        "- SQL deneyimi gereklidir\n"
    )
    assert "Raporları hazırlamak ve dağıtmak" in job.responsibilities
    assert job.title not in job.responsibilities
    assert RESPONSIBILITIES_FALLBACK_WARNING in job.parse_warnings


# ------------------------------------------------------------------- languages
def test_spoken_language_expectations_carry_their_level(job_parser: JobParser) -> None:
    assert job_parser.parse(TURKISH_POSTING).language_requirements == ["İngilizce (B2)"]


def test_a_posting_without_a_language_demand_reports_none(job_parser: JobParser) -> None:
    assert with_requirement(job_parser, "Python bilgisi").language_requirements == []


# -------------------------------------------------------------------- keywords
def test_domain_keywords_exclude_scored_skills_and_leaked_contacts(
    job_parser: JobParser,
) -> None:
    job = job_parser.parse(
        "Backend Developer\n\n"
        "Sorumluluklar\n"
        "- Servis geliştirmek ve test etmek\n"
        "- Kod incelemesi yapmak\n\n"
        "Aranan Nitelikler\n"
        "- Python bilgisi zorunludur\n"
        "- Docker deneyimi gereklidir\n"
        "- Başvurular ik@ornekfirma.com adresine gönderilmelidir\n"
    )
    assert "python" not in job.domain_keywords
    assert "docker" not in job.domain_keywords
    assert EMAIL_RE.search(job.model_dump_json()) is None
    for term in job.domain_keywords:
        assert all(len(word) >= 2 for word in term.split(" "))


def test_evidence_is_the_requirement_bullet_it_came_from(job_parser: JobParser) -> None:
    job = with_requirement(job_parser, "Python bilgisi zorunludur")
    python = next(item for item in job.required_skills if item.canonical_name == "Python")
    assert python.evidence == "Python bilgisi zorunludur"


# ------------------------------------------------------------ shared fixtures
def test_the_shared_turkish_job_fixture_parses(
    job_parser: JobParser, turkish_job_text: str
) -> None:
    job = job_parser.parse(turkish_job_text)
    assert job.language is Language.TR
    assert job.word_count >= 200
    assert job.required_skills or job.preferred_skills
    assert EMAIL_RE.search(job.model_dump_json()) is None


def test_the_shared_english_job_fixture_parses(
    job_parser: JobParser, english_job_text: str
) -> None:
    job = job_parser.parse(english_job_text)
    assert job.language is Language.EN
    assert job.word_count >= 200
    assert job.required_skills or job.preferred_skills


def test_the_language_preference_overrides_detection(
    job_parser: JobParser, turkish_job_text: str
) -> None:
    job = job_parser.parse(turkish_job_text, preference=LanguagePreference.EN)
    assert job.language is Language.EN
    assert job.language_confidence == pytest.approx(1.0)
