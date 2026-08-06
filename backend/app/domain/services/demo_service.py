"""The built-in, fully synthetic demo scenarios.

A reviewer who does not want to upload their own CV still needs to see what the
engine does, and a screenshot of a pre-computed result would prove nothing. So
the demo ships *inputs*, never outputs: three invented CV/posting pairs that are
pushed through exactly the same pipeline as a real upload. If the scoring code
changes, the demo numbers change with it — that is the point.

The texts live in ``app/data/demo_scenarios.json`` rather than in Python so the
prose can be reviewed and translated without touching code. They describe a
candidate called "Aday A" and carry no e-mail, phone, address or link; a
load-time guard re-checks that with the same filter that redacts real uploads,
so the guarantee cannot rot as the file is edited.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.core.config import DATA_DIR
from app.core.exceptions import DemoScenarioNotFoundError, ServiceUnavailableError
from app.core.logging import get_logger
from app.domain.enums import DocumentFormat
from app.privacy.file_validator import ValidatedUpload
from app.privacy.pii_filter import PiiFilter
from app.schemas.demo import DemoScenario

logger = get_logger(__name__)

__all__ = [
    "DEMO_SCENARIOS_FILE",
    "DemoScenarioData",
    "DemoService",
    "get_demo_scenarios",
    "load_demo_scenarios",
]

#: Where the shipped scenario texts live.
DEMO_SCENARIOS_FILE: Path = DATA_DIR / "demo_scenarios.json"

#: Keys of a scenario entry that hold document text rather than metadata. They
#: are stripped before the rest is validated into :class:`DemoScenario`, which
#: forbids unknown fields.
_TEXT_FIELDS: frozenset[str] = frozenset({"cv_text", "job_text"})

#: Suffix of the synthetic file name attached to a demo upload. The demo text is
#: plain text, and the name is only ever used for display and logging.
_DEMO_CV_SUFFIX = "-demo-cv.txt"


@dataclass(frozen=True, slots=True)
class DemoScenarioData:
    """One scenario: its public metadata plus the two documents it feeds in."""

    scenario: DemoScenario
    cv_text: str
    job_text: str


def _as_mapping(value: object, context: str) -> Mapping[str, object]:
    """Narrow a decoded JSON node to a string-keyed mapping or fail loudly."""
    if not isinstance(value, dict):
        raise ServiceUnavailableError(
            "Demo senaryoları yüklenemedi.",
            details={"reason": "unexpected_node_type", "context": context},
        )
    return {str(key): item for key, item in value.items()}


def _required_text(entry: Mapping[str, object], key: str, context: str) -> str:
    """Read a non-empty string field out of one scenario entry."""
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ServiceUnavailableError(
            "Demo senaryoları yüklenemedi.",
            details={"reason": "missing_text_field", "field": key, "context": context},
        )
    return value


def _assert_demo_text_is_clean(scenario_id: str, cv_text: str, job_text: str) -> None:
    """Fail startup if a shipped demo document would trip the PII redactor.

    The demo data is committed to the repository and rendered in screenshots, so
    "it contains no personal data" has to be an enforced property rather than a
    promise in a comment.
    """
    pii_filter = PiiFilter()
    offending = [
        label
        for label, text in (("cv_text", cv_text), ("job_text", job_text))
        if pii_filter.contains_pii(text)
    ]
    if offending:
        raise ServiceUnavailableError(
            "Demo senaryoları yüklenemedi.",
            details={
                "reason": "demo_text_contains_pii_pattern",
                "scenario_id": scenario_id,
                "fields": offending,
            },
        )


def load_demo_scenarios(path: Path = DEMO_SCENARIOS_FILE) -> tuple[DemoScenarioData, ...]:
    """Read and validate the scenario file, preserving its declaration order.

    Every failure mode here is a packaging bug rather than a user error, so they
    all collapse into one 503 that names the reason in ``details`` without
    quoting the file's contents.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ServiceUnavailableError(
            "Demo senaryoları yüklenemedi.",
            details={"reason": "file_unreadable", "error_type": type(error).__name__},
        ) from error

    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ServiceUnavailableError(
            "Demo senaryoları yüklenemedi.",
            details={"reason": "invalid_json", "line": error.lineno},
        ) from error

    payload = _as_mapping(decoded, "root")
    entries = payload.get("scenarios")
    if not isinstance(entries, list) or not entries:
        raise ServiceUnavailableError(
            "Demo senaryoları yüklenemedi.",
            details={"reason": "no_scenarios"},
        )

    scenarios: list[DemoScenarioData] = []
    seen: set[str] = set()
    for index, node in enumerate(entries):
        entry = _as_mapping(node, f"scenarios[{index}]")
        context = f"scenarios[{index}]"
        cv_text = _required_text(entry, "cv_text", context)
        job_text = _required_text(entry, "job_text", context)
        metadata = {key: value for key, value in entry.items() if key not in _TEXT_FIELDS}
        scenario = DemoScenario.model_validate(metadata)
        if scenario.id in seen:
            raise ServiceUnavailableError(
                "Demo senaryoları yüklenemedi.",
                details={"reason": "duplicate_scenario_id", "scenario_id": scenario.id},
            )
        seen.add(scenario.id)
        _assert_demo_text_is_clean(scenario.id, cv_text, job_text)
        scenarios.append(DemoScenarioData(scenario=scenario, cv_text=cv_text, job_text=job_text))

    logger.info(
        "demo_scenarios_loaded",
        extra={
            "scenario_count": len(scenarios),
            "scenario_ids": [item.scenario.id for item in scenarios],
        },
    )
    return tuple(scenarios)


@functools.lru_cache(maxsize=1)
def get_demo_scenarios() -> tuple[DemoScenarioData, ...]:
    """Process-wide, parsed-once view of the shipped scenarios."""
    return load_demo_scenarios()


class DemoService:
    """Serves the demo catalogue and turns a scenario into pipeline input.

    The service holds no analysis state: it hands the caller the same
    :class:`ValidatedUpload` shape a real upload produces, and the analysis
    service then treats a demo run exactly like any other run.
    """

    def __init__(self, scenarios: Sequence[DemoScenarioData] | None = None) -> None:
        self._scenarios: tuple[DemoScenarioData, ...] = (
            tuple(scenarios) if scenarios is not None else get_demo_scenarios()
        )
        self._by_id: dict[str, DemoScenarioData] = {
            data.scenario.id: data for data in self._scenarios
        }

    def list_scenarios(self) -> list[DemoScenario]:
        """Public metadata of every scenario, in the order the file declares."""
        return [data.scenario for data in self._scenarios]

    def get_scenario(self, scenario_id: str) -> DemoScenarioData:
        """Return one scenario with its documents.

        Raises :class:`DemoScenarioNotFoundError` for an unknown identifier so
        the API can answer 404 without special-casing the demo route.
        """
        data = self._by_id.get(scenario_id.strip())
        if data is None:
            logger.info(
                "demo_scenario_not_found",
                extra={"known_scenario_count": len(self._by_id)},
            )
            raise DemoScenarioNotFoundError()
        return data

    def build_cv_upload(self, data: DemoScenarioData) -> ValidatedUpload:
        """Wrap a scenario's CV text in the upload shape the pipeline expects.

        :class:`~app.privacy.file_validator.FileValidator` deliberately refuses
        plain text for CVs, and this bypasses it — legitimately: these bytes are
        a constant of the build, not attacker-controlled input, so there is no
        name, extension or container to distrust.
        """
        content = data.cv_text.encode("utf-8")
        return ValidatedUpload(
            safe_name=f"{data.scenario.id}{_DEMO_CV_SUFFIX}",
            content=content,
            document_format=DocumentFormat.TXT,
            size_bytes=len(content),
        )
