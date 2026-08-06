"""Regenerate ``app/data/demo_scenarios.json`` from its reviewable sources.

The demo scenarios are prose. Keeping that prose inside one large JSON file
makes it awkward to review a wording change and easy to break the file with a
stray quote, so the *source of truth* is split:

``scripts/demo_source/scenarios.json``
    the metadata of every scenario — ids, titles, bands, highlights
``scripts/demo_source/<id>.cv.txt`` / ``<id>.job.txt``
    the two synthetic documents, as plain text a reviewer can read and diff

This script joins them back together, validates the result against the
:class:`~app.schemas.demo.DemoScenario` schema and the same PII filter that
redacts real uploads, and writes ``app/data/demo_scenarios.json``. It then
loads the file it just wrote through :func:`load_demo_scenarios`, so a run that
exits ``0`` proves the application can start with this data.

Usage::

    python scripts/create_demo_data.py            # regenerate the JSON
    python scripts/create_demo_data.py --check    # fail if it is out of date

Exit codes: ``0`` success, ``2`` the sources are invalid, ``3`` ``--check``
found the committed file out of date.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SOURCE_DIR: Final[Path] = Path(__file__).resolve().parent / "demo_source"
SOURCE_INDEX: Final[Path] = SOURCE_DIR / "scenarios.json"

#: Field order of a generated scenario entry. Fixed so the output is stable
#: and a regeneration produces an empty diff when nothing changed.
FIELD_ORDER: Final[tuple[str, ...]] = (
    "id",
    "title_tr",
    "title_en",
    "role",
    "expected_band",
    "description_tr",
    "description_en",
    "cv_language",
    "job_language",
    "highlights",
    "cv_text",
    "job_text",
)

#: The bands a scenario may declare. They state the *design intent* of the
#: pair, never a result: the demo runs the real pipeline and the score it
#: produces is whatever the engine says today.
ALLOWED_BANDS: Final[frozenset[str]] = frozenset({"strong", "moderate", "weak"})

EXIT_OK: Final[int] = 0
EXIT_BAD_SOURCE: Final[int] = 2
EXIT_OUT_OF_DATE: Final[int] = 3


class SourceError(Exception):
    """Raised when the demo sources cannot produce a valid scenario file."""


def _read_document(scenario_id: str, kind: str) -> str:
    """Read one synthetic document, dropping the file's trailing newline."""
    path = SOURCE_DIR / f"{scenario_id}.{kind}.txt"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise SourceError(
            f"{scenario_id}: cannot read {path.name} ({type(error).__name__})"
        ) from error
    body = text.rstrip("\n")
    if not body.strip():
        raise SourceError(f"{scenario_id}: {path.name} is empty")
    return body


def _require_text(entry: Mapping[str, object], key: str, where: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SourceError(f"{where}: '{key}' must be a non-empty string")
    return value


def build_document() -> dict[str, Any]:
    """Assemble the full scenario document from the source files."""
    try:
        index = json.loads(SOURCE_INDEX.read_text(encoding="utf-8"))
    except OSError as error:
        raise SourceError(f"cannot read {SOURCE_INDEX} ({type(error).__name__})") from error
    except json.JSONDecodeError as error:
        raise SourceError(f"{SOURCE_INDEX.name} is not valid JSON: {error}") from error

    if not isinstance(index, dict):
        raise SourceError(f"{SOURCE_INDEX.name} root must be an object")
    entries = index.get("scenarios")
    if not isinstance(entries, list) or not entries:
        raise SourceError(f"{SOURCE_INDEX.name} needs a non-empty 'scenarios' array")

    scenarios: list[dict[str, Any]] = []
    seen: set[str] = set()
    for position, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise SourceError(f"scenarios[{position}] is not an object")
        identifier = _require_text(entry, "id", f"scenarios[{position}]")
        if identifier in seen:
            raise SourceError(f"duplicate scenario id: {identifier}")
        seen.add(identifier)

        band = _require_text(entry, "expected_band", identifier)
        if band not in ALLOWED_BANDS:
            raise SourceError(
                f"{identifier}: expected_band must be one of {sorted(ALLOWED_BANDS)}, got {band!r}"
            )
        unknown = sorted(set(entry) - set(FIELD_ORDER))
        if unknown:
            raise SourceError(f"{identifier}: unknown metadata fields {unknown}")

        merged: dict[str, Any] = dict(entry)
        merged["cv_text"] = _read_document(identifier, "cv")
        merged["job_text"] = _read_document(identifier, "job")
        scenarios.append({key: merged[key] for key in FIELD_ORDER if key in merged})

    missing = sorted(ALLOWED_BANDS - {item["expected_band"] for item in scenarios})
    if missing:
        raise SourceError(f"no scenario declares the band(s): {missing}")

    return {
        "version": _require_text(index, "version", SOURCE_INDEX.name),
        "description": _require_text(index, "description", SOURCE_INDEX.name),
        "scenarios": scenarios,
    }


def validate(document: Mapping[str, Any]) -> None:
    """Check the assembled document against the schema and the PII filter."""
    from app.privacy.pii_filter import PiiFilter
    from app.schemas.demo import DemoScenario

    pii = PiiFilter()
    for entry in document["scenarios"]:
        metadata = {
            key: value for key, value in entry.items() if key not in ("cv_text", "job_text")
        }
        try:
            scenario = DemoScenario.model_validate(metadata)
        except Exception as error:
            raise SourceError(f"{entry.get('id')}: schema validation failed: {error}") from error

        offending = [
            field for field in ("cv_text", "job_text") if pii.contains_pii(str(entry[field]))
        ]
        if offending:
            raise SourceError(
                f"{scenario.id}: demo text would trip the PII redactor in {offending}. "
                "Demo documents are committed and screenshotted; they must carry no "
                "e-mail, phone, link, identity number or birth date."
            )


def render(document: Mapping[str, Any]) -> str:
    """Serialise the document exactly the way the committed file is stored."""
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def _print_table(document: Mapping[str, Any]) -> None:
    scenarios: Sequence[Mapping[str, Any]] = document["scenarios"]
    print(f"{'id':<24}{'band':<10}{'cv lang':<9}{'job lang':<10}{'cv words':>9}{'job words':>11}")
    print("-" * 73)
    for entry in scenarios:
        print(
            f"{entry['id']:<24}{entry['expected_band']:<10}{entry['cv_language']:<9}"
            f"{entry['job_language']:<10}{len(str(entry['cv_text']).split()):>9}"
            f"{len(str(entry['job_text']).split()):>11}"
        )


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="Regenerate app/data/demo_scenarios.json from scripts/demo_source/.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; exit non-zero when the committed file is out of date",
    )
    arguments = parser.parse_args(argv)

    from app.domain.services.demo_service import DEMO_SCENARIOS_FILE, load_demo_scenarios

    try:
        document = build_document()
        validate(document)
    except SourceError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return EXIT_BAD_SOURCE

    rendered = render(document)
    target: Path = DEMO_SCENARIOS_FILE
    current = target.read_text(encoding="utf-8") if target.exists() else None

    if arguments.check:
        if current != rendered:
            print(
                f"ERROR: {target} is out of date with {SOURCE_DIR.name}/. "
                "Run 'python scripts/create_demo_data.py' and commit the result.",
                file=sys.stderr,
            )
            return EXIT_OUT_OF_DATE
        print(f"{target} is up to date with {SOURCE_DIR.name}/.")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8", newline="\n")
        state = "unchanged" if current == rendered else "updated"
        print(f"Wrote {target} ({state}, {len(rendered.encode('utf-8'))} bytes)")

    # Load through the application's own reader: if this raises, the file we
    # just produced would break startup, and that must not pass silently.
    try:
        loaded = load_demo_scenarios(target)
    except Exception as error:  # noqa: BLE001 - reported, not propagated
        print(f"ERROR: the application cannot load {target}: {error}", file=sys.stderr)
        return EXIT_BAD_SOURCE

    print(f"Loaded {len(loaded)} scenario(s) through load_demo_scenarios().")
    _print_table(document)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
