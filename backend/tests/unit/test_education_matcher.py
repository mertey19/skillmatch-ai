"""The education scoring table, its fairness invariant and its missing-data flag."""

from __future__ import annotations

import pytest

from app.domain.enums import EducationFitVerdict, EducationLevel
from app.matching.education_matcher import (
    DETECTION_CONFIDENCE_WEIGHT,
    MIN_AVAILABLE_CONFIDENCE,
    REQUIREMENT_CONFIDENCE_WEIGHT,
    SCORE_LEVEL_MET_FIELD_MATCH,
    SCORE_LEVEL_MET_FIELD_MISMATCH,
    SCORE_ONE_LEVEL_BELOW,
    SCORE_ONGOING_ACCEPTED,
    SCORE_ONGOING_REJECTED,
    SCORE_TWO_OR_MORE_LEVELS_BELOW,
    UNVERIFIABLE_FIELD_PENALTY,
    EducationMatcher,
)
from app.nlp.embedding_service import EmbeddingService
from app.schemas.cv import EducationEntry
from app.schemas.job import EducationRequirement
from app.schemas.matching import EducationMatchResult
from tests.fixtures.scoring_factories import make_cv, make_education_entry, make_job


def _run(
    embedding_service: EmbeddingService,
    *,
    education: list[EducationEntry] | None = None,
    minimum_level: EducationLevel = EducationLevel.BACHELOR,
    preferred_level: EducationLevel = EducationLevel.UNKNOWN,
    fields: list[str] | None = None,
    accepts_students: bool = False,
    accepts_new_graduates: bool = False,
    is_specified: bool = True,
    requirement_confidence: float = 0.9,
) -> EducationMatchResult:
    cv = make_cv(education=education if education is not None else [make_education_entry()])
    job = make_job(
        education_requirement=EducationRequirement(
            minimum_level=minimum_level,
            preferred_level=preferred_level,
            fields_of_study=fields or [],
            accepts_students=accepts_students,
            accepts_new_graduates=accepts_new_graduates,
            raw_text="Bilgisayar Mühendisliği lisans mezunu",
            confidence=requirement_confidence,
            is_specified=is_specified,
        )
    )
    return EducationMatcher(embedding_service=embedding_service).match(cv, job)


# ---------------------------------------------------------- fairness invariant
def test_the_institution_name_has_no_influence_on_the_result(
    embedding_service: EmbeddingService,
) -> None:
    prestigious = _run(
        embedding_service,
        education=[make_education_entry(institution="Dünyaca Ünlü Teknik Üniversite")],
        fields=["Bilgisayar Mühendisliği"],
    )
    unknown_school = _run(
        embedding_service,
        education=[make_education_entry(institution="İsimsiz Yerel Yüksekokul")],
        fields=["Bilgisayar Mühendisliği"],
    )
    no_school_at_all = _run(
        embedding_service,
        education=[make_education_entry(institution=None)],
        fields=["Bilgisayar Mühendisliği"],
    )

    assert prestigious.model_dump() == unknown_school.model_dump()
    assert prestigious.model_dump() == no_school_at_all.model_dump()
    for result in (prestigious, unknown_school, no_school_at_all):
        assert "Üniversite" not in result.explanation
        assert "Yüksekokul" not in result.explanation


def test_the_scoring_table_only_reads_level_field_and_ongoing(
    embedding_service: EmbeddingService,
) -> None:
    baseline = _run(embedding_service, fields=["Bilgisayar Mühendisliği"])
    with_different_gpa_and_school = _run(
        embedding_service,
        education=[
            EducationEntry(
                institution="Başka Bir Okul",
                field_of_study="Bilgisayar Mühendisliği",
                degree_level=EducationLevel.BACHELOR,
                degree_text="Lisans",
                is_ongoing=False,
                gpa=2.1,
                relevant_courses=["Veri Yapıları"],
                confidence=0.9,
            )
        ],
        fields=["Bilgisayar Mühendisliği"],
    )

    assert baseline.score == with_different_gpa_and_school.score
    assert baseline.verdict is with_different_gpa_and_school.verdict


# ------------------------------------------------------------- scoring table
def test_completed_degree_at_level_with_matching_field_scores_full(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(embedding_service, fields=["Bilgisayar Mühendisliği"])

    assert result.score == SCORE_LEVEL_MET_FIELD_MATCH
    assert result.verdict is EducationFitVerdict.MEETS
    assert result.field_match is True
    assert result.matched_fields == ["Bilgisayar Mühendisliği"]
    assert result.detected_level == EducationLevel.BACHELOR.value


def test_completed_degree_with_a_different_field_is_only_partial(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(field_of_study="Tarih")],
        fields=["Bilgisayar Mühendisliği"],
    )

    assert result.score == SCORE_LEVEL_MET_FIELD_MISMATCH
    assert result.verdict is EducationFitVerdict.PARTIAL
    assert result.field_match is False
    assert result.matched_fields == []
    assert "eşleşme bulunamadı" in result.explanation


def test_a_posting_without_a_field_cannot_fail_the_field_check(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(field_of_study="Tarih")],
        fields=[],
    )

    assert result.score == SCORE_LEVEL_MET_FIELD_MATCH
    assert result.verdict is EducationFitVerdict.MEETS
    assert result.field_match is None
    assert "belirli bir çalışma alanı belirtmiyor" in result.explanation


def test_ongoing_degree_scores_higher_when_the_posting_accepts_students(
    embedding_service: EmbeddingService,
) -> None:
    accepted = _run(
        embedding_service,
        education=[make_education_entry(is_ongoing=True)],
        accepts_students=True,
    )
    rejected = _run(
        embedding_service,
        education=[make_education_entry(is_ongoing=True)],
        accepts_students=False,
    )

    assert accepted.score == SCORE_ONGOING_ACCEPTED
    assert rejected.score == SCORE_ONGOING_REJECTED
    assert accepted.verdict is rejected.verdict is EducationFitVerdict.IN_PROGRESS
    assert accepted.is_ongoing is True
    assert "öğrenci veya yeni mezun" in accepted.explanation
    assert "tamamlanmış bir derece" in rejected.explanation


def test_a_completed_degree_beats_an_ongoing_one_at_the_same_level(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[
            make_education_entry(is_ongoing=True, degree_level=EducationLevel.MASTER),
            make_education_entry(is_ongoing=False, degree_level=EducationLevel.BACHELOR),
        ],
    )

    assert result.verdict is EducationFitVerdict.MEETS
    assert result.detected_level == EducationLevel.BACHELOR.value
    assert result.is_ongoing is False


def test_one_level_below_the_requirement_is_partial(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(degree_level=EducationLevel.ASSOCIATE)],
    )

    assert result.score == SCORE_ONE_LEVEL_BELOW
    assert result.verdict is EducationFitVerdict.PARTIAL
    assert "bir kademe" in result.explanation


def test_two_levels_below_the_requirement_is_insufficient(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(degree_level=EducationLevel.HIGH_SCHOOL)],
        minimum_level=EducationLevel.MASTER,
    )

    assert result.score == SCORE_TWO_OR_MORE_LEVELS_BELOW
    assert result.verdict is EducationFitVerdict.INSUFFICIENT
    assert "3 kademe" in result.explanation


def test_a_higher_degree_than_demanded_still_meets_the_requirement(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(degree_level=EducationLevel.PHD)],
        minimum_level=EducationLevel.BACHELOR,
    )

    assert result.verdict is EducationFitVerdict.MEETS
    assert result.score == SCORE_LEVEL_MET_FIELD_MATCH
    assert result.detected_level == EducationLevel.PHD.value


def test_a_preferred_level_is_scored_when_no_minimum_is_stated(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        minimum_level=EducationLevel.UNKNOWN,
        preferred_level=EducationLevel.MASTER,
    )

    assert result.required_level == EducationLevel.MASTER.value
    assert result.verdict is EducationFitVerdict.PARTIAL  # bachelor is one level below
    assert result.score == SCORE_ONE_LEVEL_BELOW


# ------------------------------------------------------------ missing data
def test_a_posting_without_an_education_demand_is_not_required(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        minimum_level=EducationLevel.UNKNOWN,
        preferred_level=EducationLevel.UNKNOWN,
        is_specified=False,
    )

    assert result.verdict is EducationFitVerdict.NOT_REQUIRED
    assert result.score == 0.0
    assert result.confidence == 0.0
    assert result.detected_level == EducationLevel.BACHELOR.value  # still reported
    assert "puanlamaya dahil edilmedi" in result.explanation


def test_a_cv_without_a_readable_degree_is_undetermined(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(degree_level=EducationLevel.UNKNOWN)],
    )

    assert result.verdict is EducationFitVerdict.UNDETERMINED
    assert result.score == 0.0
    assert result.confidence == 0.0
    assert result.detected_level is None
    assert "puanlamaya dahil edilmedi" in result.explanation


def test_an_empty_education_section_is_undetermined(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(embedding_service, education=[])

    assert result.verdict is EducationFitVerdict.UNDETERMINED
    assert result.confidence == 0.0


# --------------------------------------------------------------- confidence
def test_confidence_blends_both_sides_with_a_floor(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(confidence=0.8)],
        requirement_confidence=0.5,
    )

    expected = DETECTION_CONFIDENCE_WEIGHT * 0.8 + REQUIREMENT_CONFIDENCE_WEIGHT * 0.5
    assert result.confidence == pytest.approx(expected, abs=1e-4)

    weak = _run(
        embedding_service,
        education=[make_education_entry(confidence=0.0)],
        requirement_confidence=0.0,
    )
    assert weak.confidence == MIN_AVAILABLE_CONFIDENCE


def test_an_unverifiable_field_lowers_the_confidence(
    embedding_service: EmbeddingService,
) -> None:
    verifiable = _run(
        embedding_service,
        education=[make_education_entry(field_of_study="Bilgisayar Mühendisliği")],
        fields=["Bilgisayar Mühendisliği"],
    )
    unverifiable = _run(
        embedding_service,
        education=[make_education_entry(field_of_study=None)],
        fields=["Bilgisayar Mühendisliği"],
    )

    assert unverifiable.confidence == pytest.approx(
        round(verifiable.confidence * UNVERIFIABLE_FIELD_PENALTY, 4), abs=1e-4
    )
    assert unverifiable.confidence < verifiable.confidence


# ------------------------------------------------------------ field matching
def test_a_slightly_differently_worded_field_still_matches(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[make_education_entry(field_of_study="Bilgisayar Mühendisliği Bölümü")],
        fields=["Bilgisayar Mühendisliği"],
    )

    assert result.field_match is True
    assert result.matched_fields == ["Bilgisayar Mühendisliği"]


def test_matched_fields_keep_the_postings_declaration_order(
    embedding_service: EmbeddingService,
) -> None:
    result = _run(
        embedding_service,
        education=[
            make_education_entry(field_of_study="Yazılım Mühendisliği"),
            make_education_entry(field_of_study="Bilgisayar Mühendisliği"),
        ],
        fields=["Bilgisayar Mühendisliği", "Elektrik Elektronik", "Yazılım Mühendisliği"],
    )

    order = ["Bilgisayar Mühendisliği", "Elektrik Elektronik", "Yazılım Mühendisliği"]
    assert result.matched_fields == [field for field in order if field in result.matched_fields]
    assert "Bilgisayar Mühendisliği" in result.matched_fields
    assert "Yazılım Mühendisliği" in result.matched_fields
