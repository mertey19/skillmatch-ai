"""TTL, capacity eviction and thread safety of the in-memory analysis store."""

from __future__ import annotations

import concurrent.futures
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import Settings
from app.core.exceptions import AnalysisNotFoundError
from app.domain.enums import AnalysisStage
from app.matching.score_calculator import ScoreCalculator
from app.repositories.in_memory_analysis_repository import (
    AnalysisRecord,
    InMemoryAnalysisRepository,
)
from app.schemas.analysis import AnalysisOptions
from app.schemas.common import ErrorDetail
from tests.fixtures.scoring_factories import (
    make_analysis_result,
    make_education_result,
    make_experience_result,
    make_keyword_result,
    make_project_result,
    make_semantic_result,
    make_skill_match,
    make_skill_report,
)


def _result(analysis_id: str) -> object:
    breakdown = ScoreCalculator().calculate(
        semantic=make_semantic_result(),
        skills=make_skill_report(matched_required=[make_skill_match("Python")]),
        experience=make_experience_result(),
        education=make_education_result(),
        keywords=make_keyword_result(),
        projects=make_project_result(),
    )
    return make_analysis_result(analysis_id=analysis_id, breakdown=breakdown)


def _expire(record: AnalysisRecord) -> None:
    """Rewind a record's retention window so it is already past its TTL."""
    record.expires_at = datetime.now(UTC) - timedelta(seconds=1)


# ----------------------------------------------------------------- lifecycle
def test_create_registers_a_queued_record_with_a_retention_window(
    settings: Settings,
) -> None:
    repository = InMemoryAnalysisRepository(settings)

    record = repository.create(options=AnalysisOptions())

    assert record.stage is AnalysisStage.QUEUED
    assert record.result is None and record.error is None
    assert len(record.analysis_id) == 32
    assert record.analysis_id.isalnum()
    expected_ttl = timedelta(minutes=settings.analysis_ttl_minutes)
    assert record.expires_at - record.created_at == expected_ttl
    assert repository.active_count() == 1


def test_identifiers_may_be_supplied_but_never_reused(settings: Settings) -> None:
    repository = InMemoryAnalysisRepository(settings)
    repository.create(options=AnalysisOptions(), analysis_id="demo-run-0001")

    with pytest.raises(ValueError, match="already in use"):
        repository.create(options=AnalysisOptions(), analysis_id="demo-run-0001")

    assert repository.active_count() == 1


def test_stage_transitions_are_recorded_with_a_fresh_timestamp(
    settings: Settings,
) -> None:
    repository = InMemoryAnalysisRepository(settings)
    record = repository.create(options=AnalysisOptions())
    before = record.updated_at

    repository.set_stage(record.analysis_id, AnalysisStage.MATCHING)

    stored = repository.get(record.analysis_id)
    assert stored.stage is AnalysisStage.MATCHING
    assert stored.updated_at >= before
    assert stored.created_at == record.created_at


def test_storing_a_result_completes_the_record_and_clears_a_previous_error(
    settings: Settings,
) -> None:
    repository = InMemoryAnalysisRepository(settings)
    record = repository.create(options=AnalysisOptions())
    repository.set_error(
        record.analysis_id,
        ErrorDetail(code="ANALYSIS_FAILED", message="deneme", request_id="req-1"),
    )
    assert repository.get(record.analysis_id).stage is AnalysisStage.FAILED

    repository.set_result(record.analysis_id, _result(record.analysis_id))  # type: ignore[arg-type]

    stored = repository.get(record.analysis_id)
    assert stored.stage is AnalysisStage.COMPLETED
    assert stored.error is None
    assert stored.result is not None
    assert stored.result.analysis_id == record.analysis_id


def test_storing_an_error_marks_the_record_failed(settings: Settings) -> None:
    repository = InMemoryAnalysisRepository(settings)
    record = repository.create(options=AnalysisOptions())

    repository.set_error(
        record.analysis_id,
        ErrorDetail(code="CORRUPT_PDF", message="PDF okunamadı.", request_id="req-2"),
    )

    stored = repository.get(record.analysis_id)
    assert stored.stage is AnalysisStage.FAILED
    assert stored.stage.is_terminal is True
    assert stored.error is not None
    assert stored.error.code == "CORRUPT_PDF"


def test_delete_forgets_the_record_immediately(settings: Settings) -> None:
    repository = InMemoryAnalysisRepository(settings)
    record = repository.create(options=AnalysisOptions())

    repository.delete(record.analysis_id)

    with pytest.raises(AnalysisNotFoundError):
        repository.get(record.analysis_id)
    with pytest.raises(AnalysisNotFoundError):
        repository.delete(record.analysis_id)
    assert repository.active_count() == 0


def test_unknown_identifiers_raise_analysis_not_found(settings: Settings) -> None:
    repository = InMemoryAnalysisRepository(settings)

    with pytest.raises(AnalysisNotFoundError):
        repository.get("does-not-exist")
    with pytest.raises(AnalysisNotFoundError):
        repository.set_stage("does-not-exist", AnalysisStage.MATCHING)
    with pytest.raises(AnalysisNotFoundError):
        repository.set_result("does-not-exist", _result("does-not-exist"))  # type: ignore[arg-type]


# ------------------------------------------------------------------- expiry
def test_an_expired_record_is_indistinguishable_from_an_unknown_one(
    settings: Settings,
) -> None:
    repository = InMemoryAnalysisRepository(settings)
    record = repository.create(options=AnalysisOptions())
    _expire(record)

    with pytest.raises(AnalysisNotFoundError):
        repository.get(record.analysis_id)
    assert repository.active_count() == 0


def test_purge_expired_reports_how_many_records_it_dropped(
    settings: Settings,
) -> None:
    repository = InMemoryAnalysisRepository(settings)
    stale = [repository.create(options=AnalysisOptions()) for _ in range(3)]
    fresh = repository.create(options=AnalysisOptions())
    for record in stale:
        _expire(record)

    purged = repository.purge_expired()

    assert purged == 3
    assert repository.purge_expired() == 0
    assert repository.active_count() == 1
    assert repository.get(fresh.analysis_id).analysis_id == fresh.analysis_id


def test_expiry_is_evaluated_on_every_read_not_only_on_sweep(
    settings: Settings,
) -> None:
    repository = InMemoryAnalysisRepository(settings)
    record = repository.create(options=AnalysisOptions())
    assert repository.active_count() == 1

    _expire(record)

    # No explicit purge call: the read itself must drop it.
    assert repository.active_count() == 0


# ----------------------------------------------------------------- capacity
def test_capacity_eviction_sacrifices_finished_records_first() -> None:
    settings = Settings(max_stored_analyses=3)
    repository = InMemoryAnalysisRepository(settings)

    running = repository.create(options=AnalysisOptions())
    repository.set_stage(running.analysis_id, AnalysisStage.MATCHING)
    finished_first = repository.create(options=AnalysisOptions())
    repository.set_result(finished_first.analysis_id, _result(finished_first.analysis_id))  # type: ignore[arg-type]
    finished_second = repository.create(options=AnalysisOptions())
    repository.set_result(finished_second.analysis_id, _result(finished_second.analysis_id))  # type: ignore[arg-type]

    newcomer = repository.create(options=AnalysisOptions())

    assert repository.active_count() == 3
    # The oldest terminal record went, the in-flight one survived.
    with pytest.raises(AnalysisNotFoundError):
        repository.get(finished_first.analysis_id)
    assert repository.get(running.analysis_id).stage is AnalysisStage.MATCHING
    assert repository.get(finished_second.analysis_id).analysis_id == finished_second.analysis_id
    assert repository.get(newcomer.analysis_id).analysis_id == newcomer.analysis_id


def test_capacity_eviction_drops_the_oldest_when_everything_is_in_flight() -> None:
    settings = Settings(max_stored_analyses=2)
    repository = InMemoryAnalysisRepository(settings)

    oldest = repository.create(options=AnalysisOptions())
    middle = repository.create(options=AnalysisOptions())
    repository.set_stage(oldest.analysis_id, AnalysisStage.MATCHING)
    repository.set_stage(middle.analysis_id, AnalysisStage.MATCHING)

    newest = repository.create(options=AnalysisOptions())

    assert repository.active_count() == 2
    with pytest.raises(AnalysisNotFoundError):
        repository.get(oldest.analysis_id)
    assert repository.get(middle.analysis_id).analysis_id == middle.analysis_id
    assert repository.get(newest.analysis_id).analysis_id == newest.analysis_id


# ------------------------------------------------------------ thread safety
def test_concurrent_creates_lose_no_records(settings: Settings) -> None:
    repository = InMemoryAnalysisRepository(settings)
    total = 120

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        records = list(
            pool.map(lambda _: repository.create(options=AnalysisOptions()), range(total))
        )

    identifiers = {record.analysis_id for record in records}
    assert len(identifiers) == total
    assert repository.active_count() == total
    for identifier in identifiers:
        assert repository.get(identifier).analysis_id == identifier


def test_concurrent_writers_and_readers_never_lose_an_update(
    settings: Settings,
) -> None:
    repository = InMemoryAnalysisRepository(settings)
    records = [repository.create(options=AnalysisOptions()) for _ in range(40)]

    def finish(index: int) -> str:
        identifier = records[index].analysis_id
        repository.set_stage(identifier, AnalysisStage.MATCHING)
        repository.set_stage(identifier, AnalysisStage.GENERATING_REPORT)
        repository.set_result(identifier, _result(identifier))  # type: ignore[arg-type]
        return repository.get(identifier).stage.value

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        stages = list(pool.map(finish, range(len(records))))

    assert set(stages) == {AnalysisStage.COMPLETED.value}
    assert repository.active_count() == len(records)
    for record in records:
        stored = repository.get(record.analysis_id)
        assert stored.stage is AnalysisStage.COMPLETED
        assert stored.result is not None


def test_concurrent_deletes_are_reported_exactly_once(settings: Settings) -> None:
    repository = InMemoryAnalysisRepository(settings)
    record = repository.create(options=AnalysisOptions())

    def attempt(_: int) -> bool:
        try:
            repository.delete(record.analysis_id)
        except AnalysisNotFoundError:
            return False
        return True

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt, range(8)))

    assert outcomes.count(True) == 1
    assert repository.active_count() == 0
