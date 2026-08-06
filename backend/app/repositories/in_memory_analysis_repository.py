"""Process-local storage for in-flight and recently finished analyses.

The platform deliberately never persists an uploaded CV, so an analysis lives
only inside this TTL-bounded, capacity-capped, thread-safe store. Hiding it
behind :class:`AnalysisRepository` keeps the API layer free to swap in a
different backing store later without touching the service code.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Protocol

from app.core.config import Settings, get_settings
from app.core.exceptions import AnalysisNotFoundError
from app.core.logging import get_logger
from app.domain.enums import AnalysisStage
from app.schemas.analysis import AnalysisOptions, AnalysisResult
from app.schemas.common import ErrorDetail

logger = get_logger(__name__)


@dataclass
class AnalysisRecord:
    """Everything the API knows about one analysis run.

    The record holds no document bytes and no raw text: ``result`` carries the
    already redacted, structured outcome and nothing else.
    """

    analysis_id: str
    stage: AnalysisStage
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    options: AnalysisOptions
    result: AnalysisResult | None = None
    error: ErrorDetail | None = None
    demo_scenario_id: str | None = None

    def is_expired(self, now: datetime) -> bool:
        """True when the record's retention window has elapsed."""
        return now >= self.expires_at


class AnalysisRepository(Protocol):
    """Storage contract consumed by the analysis service and the API layer."""

    def create(
        self,
        *,
        options: AnalysisOptions,
        analysis_id: str | None = None,
        demo_scenario_id: str | None = None,
    ) -> AnalysisRecord:
        """Register a new analysis in the ``QUEUED`` stage and return it."""
        ...

    def set_stage(self, analysis_id: str, stage: AnalysisStage) -> None:
        """Record that the pipeline entered ``stage``."""
        ...

    def set_result(self, analysis_id: str, result: AnalysisResult) -> None:
        """Attach the finished result and mark the run completed."""
        ...

    def set_error(self, analysis_id: str, error: ErrorDetail) -> None:
        """Attach a user-safe error detail and mark the run failed."""
        ...

    def get(self, analysis_id: str) -> AnalysisRecord:
        """Return a live record, raising ``AnalysisNotFoundError`` if it is gone."""
        ...

    def delete(self, analysis_id: str) -> None:
        """Forget an analysis immediately, honouring the user's delete request."""
        ...

    def purge_expired(self) -> int:
        """Drop every record past its TTL and return how many were dropped."""
        ...

    def active_count(self) -> int:
        """Return how many non-expired records are currently held."""
        ...


class InMemoryAnalysisRepository:
    """Dictionary backed :class:`AnalysisRepository` guarded by an ``RLock``.

    Insertion order doubles as creation order, which is what the capacity
    eviction relies on; every mutating and reading method first drops expired
    records so a stale analysis can never be observed after its TTL.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._lock = threading.RLock()
        self._records: OrderedDict[str, AnalysisRecord] = OrderedDict()

    # ------------------------------------------------------------- writing
    def create(
        self,
        *,
        options: AnalysisOptions,
        analysis_id: str | None = None,
        demo_scenario_id: str | None = None,
    ) -> AnalysisRecord:
        """Register a new analysis in the ``QUEUED`` stage and return it.

        A caller may supply its own identifier (the demo flow does) but the
        default is an opaque uuid4 hex string that leaks nothing about the
        uploaded document.
        """
        now = _utc_now()
        identifier = analysis_id or uuid.uuid4().hex
        record = AnalysisRecord(
            analysis_id=identifier,
            stage=AnalysisStage.QUEUED,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(minutes=self._settings.analysis_ttl_minutes),
            options=options,
            demo_scenario_id=demo_scenario_id,
        )
        with self._lock:
            self._purge_expired_locked(now)
            if identifier in self._records:
                raise ValueError(f"Analysis identifier already in use: {identifier}")
            self._records[identifier] = record
            self._enforce_capacity_locked()
            stored = len(self._records)
        logger.info(
            "analysis_record_created",
            extra={
                "analysis_id": identifier,
                "is_demo": demo_scenario_id is not None,
                "stored_records": stored,
            },
        )
        return record

    def set_stage(self, analysis_id: str, stage: AnalysisStage) -> None:
        """Record that the pipeline entered ``stage``."""
        with self._lock:
            record = self._require_locked(analysis_id)
            record.stage = stage
            record.updated_at = _utc_now()
        logger.debug(
            "analysis_stage_changed",
            extra={"analysis_id": analysis_id, "stage": stage.value},
        )

    def set_result(self, analysis_id: str, result: AnalysisResult) -> None:
        """Attach the finished result and mark the run completed.

        Setting a result also clears any previously recorded error so a retry
        cannot leave the record in a contradictory completed-yet-failed state.
        """
        with self._lock:
            record = self._require_locked(analysis_id)
            record.result = result
            record.error = None
            record.stage = AnalysisStage.COMPLETED
            record.updated_at = _utc_now()
        logger.info(
            "analysis_result_stored",
            extra={
                "analysis_id": analysis_id,
                "recommendation_count": len(result.recommendations.items),
            },
        )

    def set_error(self, analysis_id: str, error: ErrorDetail) -> None:
        """Attach a user-safe error detail and mark the run failed."""
        with self._lock:
            record = self._require_locked(analysis_id)
            record.error = error
            record.stage = AnalysisStage.FAILED
            record.updated_at = _utc_now()
        logger.warning(
            "analysis_failed_recorded",
            extra={"analysis_id": analysis_id, "error_code": error.code},
        )

    # ------------------------------------------------------------- reading
    def get(self, analysis_id: str) -> AnalysisRecord:
        """Return a live record, raising ``AnalysisNotFoundError`` if it is gone.

        Expired records are indistinguishable from unknown ones on purpose:
        the error message already covers both cases.
        """
        with self._lock:
            return self._require_locked(analysis_id)

    def delete(self, analysis_id: str) -> None:
        """Forget an analysis immediately, honouring the user's delete request."""
        with self._lock:
            self._purge_expired_locked(_utc_now())
            if self._records.pop(analysis_id, None) is None:
                raise AnalysisNotFoundError
        logger.info("analysis_record_deleted", extra={"analysis_id": analysis_id})

    def purge_expired(self) -> int:
        """Drop every record past its TTL and return how many were dropped."""
        with self._lock:
            return self._purge_expired_locked(_utc_now())

    def active_count(self) -> int:
        """Return how many non-expired records are currently held.

        This counts completed analyses that are still inside their retention
        window too, because they still occupy one of the capped slots.
        """
        with self._lock:
            self._purge_expired_locked(_utc_now())
            return len(self._records)

    # -------------------------------------------------------------- internals
    def _require_locked(self, analysis_id: str) -> AnalysisRecord:
        """Return a non-expired record or raise; caller must hold the lock."""
        self._purge_expired_locked(_utc_now())
        record = self._records.get(analysis_id)
        if record is None:
            raise AnalysisNotFoundError
        return record

    def _purge_expired_locked(self, now: datetime) -> int:
        """Evict every record whose TTL elapsed; caller must hold the lock."""
        expired = [key for key, record in self._records.items() if record.is_expired(now)]
        for key in expired:
            del self._records[key]
        if expired:
            logger.info(
                "analysis_records_expired",
                extra={"purged": len(expired), "remaining": len(self._records)},
            )
        return len(expired)

    def _enforce_capacity_locked(self) -> None:
        """Shrink the store back to ``max_stored_analyses``; lock must be held.

        Finished records are sacrificed first, oldest to newest. Only when the
        store consists entirely of in-flight runs is a running analysis
        dropped, which is logged loudly because it aborts real work.
        """
        limit = self._settings.max_stored_analyses
        while len(self._records) > limit:
            victim = self._eviction_victim_locked()
            was_terminal = self._records[victim].stage.is_terminal
            del self._records[victim]
            logger.warning(
                "analysis_record_evicted",
                extra={
                    "analysis_id": victim,
                    "was_terminal": was_terminal,
                    "limit": limit,
                },
            )

    def _eviction_victim_locked(self) -> str:
        """Pick the record to drop; only called while the store is over limit."""
        for identifier, record in self._records.items():
            if record.stage.is_terminal:
                return identifier
        return next(iter(self._records))


def _utc_now() -> datetime:
    """Timezone-aware current time; every stored datetime uses this clock."""
    return datetime.now(UTC)


if TYPE_CHECKING:  # pragma: no cover - static conformance check only
    _PROTOCOL_IMPLEMENTATION: type[AnalysisRepository] = InMemoryAnalysisRepository
