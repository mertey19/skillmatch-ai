"""Measure the matching engine against the labelled synthetic dataset.

Every pair in ``evaluation/datasets/synthetic_pairs.json`` is pushed through the
*real* pipeline — the same :class:`~app.domain.services.analysis_service.AnalysisService`
an HTTP upload reaches — and the numbers this script prints are computed from
what came back. Nothing is stored, cached or hand-written: delete
``evaluation/results/`` and re-run, and the files come back identical for the
same code, dataset and backend.

Usage::

    python scripts/evaluate_matcher.py                 # lexical  -> results/lexical/
    python scripts/evaluate_matcher.py --transformer   # MiniLM   -> results/
    python scripts/evaluate_matcher.py --output-dir ../evaluation/results/x

Exit codes: ``0`` success, ``2`` malformed dataset, ``3`` a pair failed to
analyse, ``4`` ``--transformer`` was requested but the model did not load.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BACKEND_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
REPO_ROOT: Final[Path] = BACKEND_ROOT.parent
DEFAULT_DATASET: Final[Path] = REPO_ROOT / "evaluation" / "datasets" / "synthetic_pairs.json"
RESULTS_ROOT: Final[Path] = REPO_ROOT / "evaluation" / "results"
#: Each backend owns its own directory, chosen from the backend rather than
#: from an argument. The transformer is what the application ships with, so it
#: writes the published ``results/latest.json``; the lexical fallback measures a
#: different system and must never silently overwrite those numbers.
DEFAULT_OUTPUT_DIRS: Final[dict[str, Path]] = {
    "transformer": RESULTS_ROOT,
    "lexical": RESULTS_ROOT / "lexical",
}

#: The three-class labels the dataset uses, in increasing order of fit. The
#: index doubles as the rank fed to the Spearman correlation.
LABELS: Final[tuple[str, ...]] = ("low", "medium", "high")

#: Score → label mapping. Derived from the five bands of ``docs/scoring.md``
#: §5 by collapsing ``improvable``+``moderate`` into ``medium`` and
#: ``strong``+``excellent`` into ``high``. Lower bound inclusive.
LABEL_BOUNDS: Final[tuple[tuple[str, float, float], ...]] = (
    ("low", 0.0, 40.0),
    ("medium", 40.0, 75.0),
    ("high", 75.0, 100.01),
)

#: Minimum dataset size the contract requires.
MIN_PAIRS: Final[int] = 30
#: Word-count window every synthetic document must sit in.
MIN_DOC_WORDS: Final[int] = 150
MAX_DOC_WORDS: Final[int] = 350

EXIT_OK: Final[int] = 0
EXIT_BAD_DATASET: Final[int] = 2
EXIT_PIPELINE_FAILURE: Final[int] = 3
EXIT_BACKEND_MISMATCH: Final[int] = 4


class DatasetError(Exception):
    """Raised when the dataset cannot be trusted to produce honest metrics."""


# --------------------------------------------------------------------- model
@dataclass(frozen=True, slots=True)
class Pair:
    """One labelled CV / posting pair as it appears in the dataset."""

    id: str
    role: str
    domain: str
    language: str
    cv_language: str
    job_language: str
    expected_label: str
    expected_range: tuple[float, float]
    cv_text: str
    job_text: str
    required_skills_truth: tuple[str, ...]

    @property
    def expected_midpoint(self) -> float:
        return (self.expected_range[0] + self.expected_range[1]) / 2.0

    @property
    def expected_rank(self) -> int:
        return LABELS.index(self.expected_label)


@dataclass(frozen=True, slots=True)
class Prediction:
    """Everything the pipeline told us about one pair."""

    pair: Pair
    predicted_score: float
    predicted_label: str
    engine_match_level: str
    confidence: float
    sub_scores: dict[str, float]
    weights_used: dict[str, float]
    components_without_data: tuple[str, ...]
    extracted_required: tuple[str, ...]
    extracted_preferred: tuple[str, ...]
    duration_ms: int

    @property
    def absolute_error(self) -> float:
        return abs(self.predicted_score - self.pair.expected_midpoint)

    @property
    def in_expected_range(self) -> bool:
        low, high = self.pair.expected_range
        return low <= self.predicted_score <= high


@dataclass(slots=True)
class SkillCounts:
    """Pooled confusion counts for the required-skill extraction metric."""

    true_positive: int = 0
    false_positive: int = 0
    false_negative: int = 0

    def add(self, predicted: set[str], truth: set[str]) -> None:
        self.true_positive += len(predicted & truth)
        self.false_positive += len(predicted - truth)
        self.false_negative += len(truth - predicted)

    @property
    def precision(self) -> float:
        denominator = self.true_positive + self.false_positive
        return self.true_positive / denominator if denominator else 0.0

    @property
    def recall(self) -> float:
        denominator = self.true_positive + self.false_negative
        return self.true_positive / denominator if denominator else 0.0

    @property
    def f1(self) -> float:
        return _harmonic(self.precision, self.recall)

    def as_dict(self) -> dict[str, float | int]:
        return {
            "true_positive": self.true_positive,
            "false_positive": self.false_positive,
            "false_negative": self.false_negative,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
        }


@dataclass(slots=True)
class RunContext:
    """Which machinery produced a run, recorded beside every metric."""

    requested_backend: str
    actual_backend: str = "unknown"
    model_name: str = "unknown"
    embedding_dimension: int | None = None
    is_degraded: bool = True
    degradation_reason: str | None = None
    taxonomy_version: str = "unknown"
    scoring_version: str = "unknown"
    failures: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ dataset
def load_dataset(path: Path) -> tuple[dict[str, Any], list[Pair]]:
    """Read and validate the dataset, raising :class:`DatasetError` on any flaw."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as error:
        raise DatasetError(f"dataset unreadable: {path} ({type(error).__name__})") from error
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as error:
        raise DatasetError(f"dataset is not valid JSON: {error}") from error

    if not isinstance(decoded, dict):
        raise DatasetError("dataset root must be a JSON object")
    version = decoded.get("version")
    if not isinstance(version, str) or not version.strip():
        raise DatasetError("dataset is missing a non-empty 'version'")
    entries = decoded.get("pairs")
    if not isinstance(entries, list) or not entries:
        raise DatasetError("dataset is missing a non-empty 'pairs' array")
    if len(entries) < MIN_PAIRS:
        raise DatasetError(f"dataset holds {len(entries)} pairs, at least {MIN_PAIRS} required")

    pairs: list[Pair] = []
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        pair = _parse_pair(entry, index)
        if pair.id in seen:
            raise DatasetError(f"duplicate pair id: {pair.id}")
        seen.add(pair.id)
        pairs.append(pair)

    missing = sorted(set(LABELS) - {pair.expected_label for pair in pairs})
    if missing:
        raise DatasetError(f"dataset has no pair labelled: {missing}")
    return decoded, pairs


def _parse_pair(entry: object, index: int) -> Pair:
    """Validate one dataset entry and narrow it into a :class:`Pair`."""
    where = f"pairs[{index}]"
    if not isinstance(entry, dict):
        raise DatasetError(f"{where} is not an object")

    identifier = _require_text(entry, "id", where)
    where = f"{where} ({identifier})"
    label = _require_text(entry, "expected_label", where)
    if label not in LABELS:
        raise DatasetError(f"{where}: expected_label must be one of {list(LABELS)}, got {label!r}")

    bounds = entry.get("expected_score_range")
    if not isinstance(bounds, list) or len(bounds) != 2 or not all(_is_number(v) for v in bounds):
        raise DatasetError(f"{where}: expected_score_range must be a [low, high] number pair")
    low, high = float(bounds[0]), float(bounds[1])
    if not 0.0 <= low < high <= 100.0:
        raise DatasetError(f"{where}: expected_score_range must satisfy 0 <= low < high <= 100")
    midpoint = (low + high) / 2.0
    if label_of_score(midpoint) != label:
        raise DatasetError(
            f"{where}: expected_score_range midpoint {midpoint:.1f} falls in band "
            f"'{label_of_score(midpoint)}' but the pair is labelled '{label}'"
        )

    cv_text = _require_document(entry, "cv_text", where)
    job_text = _require_document(entry, "job_text", where)

    truth = entry.get("required_skills_truth")
    if not isinstance(truth, list) or not truth or not all(_is_text(v) for v in truth):
        raise DatasetError(f"{where}: required_skills_truth must be a non-empty list of strings")
    if len({value.casefold() for value in truth}) != len(truth):
        raise DatasetError(f"{where}: required_skills_truth contains duplicates")

    cv_language = _require_choice(entry, "cv_language", where, ("tr", "en"))
    job_language = _require_choice(entry, "job_language", where, ("tr", "en"))
    language = _require_choice(entry, "language", where, ("tr", "en", "mixed"))
    expected_language = "mixed" if cv_language != job_language else cv_language
    if language != expected_language:
        raise DatasetError(
            f"{where}: language is '{language}' but cv/job languages imply '{expected_language}'"
        )

    return Pair(
        id=identifier,
        role=_require_text(entry, "role", where),
        domain=_require_text(entry, "domain", where),
        language=language,
        cv_language=cv_language,
        job_language=job_language,
        expected_label=label,
        expected_range=(low, high),
        cv_text=cv_text,
        job_text=job_text,
        required_skills_truth=tuple(truth),
    )


def _is_number(value: object) -> bool:
    """True for a real JSON number; ``bool`` is an ``int`` and must not pass."""
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _require_text(entry: Mapping[str, object], key: str, where: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise DatasetError(f"{where}: '{key}' must be a non-empty string")
    return value


def _require_choice(
    entry: Mapping[str, object], key: str, where: str, allowed: Sequence[str]
) -> str:
    value = _require_text(entry, key, where)
    if value not in allowed:
        raise DatasetError(f"{where}: '{key}' must be one of {list(allowed)}, got {value!r}")
    return value


def _require_document(entry: Mapping[str, object], key: str, where: str) -> str:
    text = _require_text(entry, key, where)
    words = len(text.split())
    if not MIN_DOC_WORDS <= words <= MAX_DOC_WORDS:
        raise DatasetError(
            f"{where}: '{key}' has {words} words, expected {MIN_DOC_WORDS}-{MAX_DOC_WORDS}"
        )
    return text


def label_of_score(score: float) -> str:
    """Map a 0..100 score onto the dataset's three-class label."""
    for label, low, high in LABEL_BOUNDS:
        if low <= score < high:
            return label
    return LABELS[-1]


# ------------------------------------------------------------------ running
def configure_backend(*, use_transformer: bool) -> None:
    """Pin the embedding backend *before* the settings singleton is built."""
    from app.core.config import reset_settings_cache
    from app.nlp.model_manager import reset_model_manager

    os.environ["ENABLE_TRANSFORMER_EMBEDDINGS"] = "true" if use_transformer else "false"
    reset_settings_cache()
    reset_model_manager()


def run_pairs(pairs: Sequence[Pair], context: RunContext) -> list[Prediction]:
    """Push every pair through the real pipeline and collect its output."""
    from app.core.config import get_settings
    from app.domain.enums import DocumentFormat
    from app.domain.services.analysis_service import SCORING_VERSION, AnalysisService
    from app.nlp.model_manager import get_model_manager
    from app.nlp.taxonomy import get_taxonomy
    from app.privacy.file_validator import ValidatedUpload
    from app.repositories.in_memory_analysis_repository import InMemoryAnalysisRepository
    from app.schemas.analysis import AnalysisOptions

    settings = get_settings()
    manager = get_model_manager()
    manager.warmup()
    backend = manager.get_backend()

    context.actual_backend = backend.kind.value
    context.model_name = backend.model_name
    context.embedding_dimension = backend.dimension
    context.is_degraded = manager.is_degraded
    context.degradation_reason = manager.degradation_reason
    context.taxonomy_version = get_taxonomy().version
    context.scoring_version = SCORING_VERSION

    repository = InMemoryAnalysisRepository(settings)
    service = AnalysisService(repository=repository, settings=settings)
    options = AnalysisOptions()

    predictions: list[Prediction] = []
    for position, pair in enumerate(pairs, start=1):
        content = pair.cv_text.encode("utf-8")
        upload = ValidatedUpload(
            safe_name=f"{pair.id}-cv.txt",
            content=content,
            document_format=DocumentFormat.TXT,
            size_bytes=len(content),
        )
        record = repository.create(options=options)
        service.run_pipeline_sync(
            record.analysis_id,
            cv_upload=upload,
            job_upload=None,
            job_text=pair.job_text,
            options=options,
        )
        stored = repository.get(record.analysis_id)
        result = stored.result
        if result is None:
            reason = stored.error.code if stored.error is not None else "no_result"
            context.failures.append(f"{pair.id}: {reason}")
            print(f"  [{position:>2}/{len(pairs)}] {pair.id:<9} FAILED ({reason})")
            continue

        prediction = _to_prediction(pair, result)
        predictions.append(prediction)
        print(
            f"  [{position:>2}/{len(pairs)}] {pair.id:<9} "
            f"score={prediction.predicted_score:6.2f} "
            f"predicted={prediction.predicted_label:<6} expected={pair.expected_label}"
        )
        repository.delete(record.analysis_id)
    return predictions


def _to_prediction(pair: Pair, result: Any) -> Prediction:
    """Narrow the pipeline's ``AnalysisResult`` into the fields we measure."""
    score = float(result.score.overall_score)
    return Prediction(
        pair=pair,
        predicted_score=score,
        predicted_label=label_of_score(score),
        engine_match_level=str(result.score.match_level.value),
        confidence=float(result.score.overall_confidence),
        sub_scores={item.component.value: float(item.score) for item in result.score.sub_scores},
        weights_used={key: float(value) for key, value in result.score.weights_used.items()},
        components_without_data=tuple(
            component.value for component in result.score.components_without_data
        ),
        extracted_required=tuple(item.canonical_name for item in result.job.required_skills),
        extracted_preferred=tuple(item.canonical_name for item in result.job.preferred_skills),
        duration_ms=int(result.metadata.duration_ms or 0),
    )


# ------------------------------------------------------------------ metrics
def compute_metrics(
    predictions: Sequence[Prediction], vocabulary: frozenset[str]
) -> dict[str, Any]:
    """Derive every published number from the collected predictions."""
    # scipy ships no type stubs; scikit-learn, which pulls it in, is already
    # listed as untyped in the project's mypy overrides.
    from scipy.stats import spearmanr  # type: ignore[import-untyped]
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        f1_score,
        precision_recall_fscore_support,
    )

    expected = [prediction.pair.expected_label for prediction in predictions]
    predicted = [prediction.predicted_label for prediction in predictions]
    scores = [prediction.predicted_score for prediction in predictions]
    errors = [prediction.absolute_error for prediction in predictions]

    correlation = spearmanr([prediction.pair.expected_rank for prediction in predictions], scores)
    matrix = confusion_matrix(expected, predicted, labels=list(LABELS))
    macro_f1 = f1_score(expected, predicted, labels=list(LABELS), average="macro", zero_division=0)
    precision, recall, per_class_f1, support = precision_recall_fscore_support(
        expected, predicted, labels=list(LABELS), zero_division=0
    )

    return {
        "pair_count": len(predictions),
        "score_agreement": {
            "mae": round(statistics.fmean(errors), 4),
            "rmse": round((statistics.fmean([value**2 for value in errors])) ** 0.5, 4),
            "median_absolute_error": round(statistics.median(errors), 4),
            "max_absolute_error": round(max(errors), 4),
            "within_expected_range": sum(1 for item in predictions if item.in_expected_range),
            "within_expected_range_rate": round(
                sum(1 for item in predictions if item.in_expected_range) / len(predictions), 4
            ),
            "mae_by_expected_label": {
                label: round(
                    statistics.fmean(
                        [
                            item.absolute_error
                            for item in predictions
                            if item.pair.expected_label == label
                        ]
                    ),
                    4,
                )
                for label in LABELS
                if any(item.pair.expected_label == label for item in predictions)
            },
        },
        "rank_correlation": {
            "spearman_rho": round(float(correlation.statistic), 4),
            "p_value": float(f"{float(correlation.pvalue):.6g}"),
            "note": "predicted score vs expected-label rank (low=0, medium=1, high=2)",
        },
        "classification": {
            "accuracy": round(float(accuracy_score(expected, predicted)), 4),
            "macro_f1": round(float(macro_f1), 4),
            "per_class": {
                label: {
                    "precision": round(float(precision[index]), 4),
                    "recall": round(float(recall[index]), 4),
                    "f1": round(float(per_class_f1[index]), 4),
                    "support": int(support[index]),
                }
                for index, label in enumerate(LABELS)
            },
            "confusion_matrix": {
                "labels": list(LABELS),
                "rows_are": "expected_label",
                "columns_are": "predicted_label",
                "counts": [[int(cell) for cell in row] for row in matrix],
            },
        },
        "score_distribution": _distribution(scores, predictions),
        "skill_extraction": _skill_metrics(predictions, vocabulary),
        "confidence": {
            "mean_overall_confidence": round(
                statistics.fmean([item.confidence for item in predictions]), 4
            ),
            "min_overall_confidence": round(min(item.confidence for item in predictions), 4),
        },
        "engine_match_levels": _count_by(
            prediction.engine_match_level for prediction in predictions
        ),
        "components_without_data": _count_by(
            component
            for prediction in predictions
            for component in prediction.components_without_data
        ),
        "runtime": {
            "mean_duration_ms": round(
                statistics.fmean([item.duration_ms for item in predictions]), 1
            ),
            "max_duration_ms": max(item.duration_ms for item in predictions),
        },
    }


def _distribution(scores: Sequence[float], predictions: Sequence[Prediction]) -> dict[str, Any]:
    """Shape of the predicted-score cloud, overall and per expected label."""
    ordered = sorted(scores)
    histogram = {f"{start}-{start + 10}": 0 for start in range(0, 100, 10)}
    for score in scores:
        index = min(int(score // 10), 9)
        histogram[f"{index * 10}-{index * 10 + 10}"] += 1
    return {
        "min": round(min(ordered), 2),
        "p25": round(_quantile(ordered, 0.25), 2),
        "median": round(statistics.median(ordered), 2),
        "mean": round(statistics.fmean(ordered), 2),
        "p75": round(_quantile(ordered, 0.75), 2),
        "max": round(max(ordered), 2),
        "stdev": round(statistics.pstdev(ordered), 2),
        "histogram": histogram,
        "by_expected_label": {
            label: {
                "count": len(group),
                "min": round(min(group), 2),
                "mean": round(statistics.fmean(group), 2),
                "max": round(max(group), 2),
            }
            for label in LABELS
            if (
                group := [
                    item.predicted_score
                    for item in predictions
                    if item.pair.expected_label == label
                ]
            )
        },
    }


def _quantile(ordered: Sequence[float], fraction: float) -> float:
    """Linear-interpolated quantile of an already sorted sequence."""
    if len(ordered) == 1:
        return ordered[0]
    position = fraction * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _skill_metrics(predictions: Sequence[Prediction], vocabulary: frozenset[str]) -> dict[str, Any]:
    """Precision/recall/F1 of required-skill extraction against the gold list.

    Two readings are published side by side. ``overall`` scores the engine
    against every gold label, including the ones naming a technology the
    taxonomy has never heard of — those are unreachable by construction, so the
    number is a floor. ``in_vocabulary`` restricts the gold set to skills the
    taxonomy can express and therefore measures extraction rather than
    vocabulary coverage. The honest headline is the first one.
    """
    overall = SkillCounts()
    in_vocabulary = SkillCounts()
    per_pair_f1: list[float] = []
    unreachable: dict[str, int] = {}
    false_positive_counts: dict[str, int] = {}

    for prediction in predictions:
        extracted = {name.casefold(): name for name in prediction.extracted_required}
        truth = {name.casefold(): name for name in prediction.pair.required_skills_truth}
        overall.add(set(extracted), set(truth))

        pair_counts = SkillCounts()
        pair_counts.add(set(extracted), set(truth))
        per_pair_f1.append(pair_counts.f1)

        reachable = {key: name for key, name in truth.items() if name in vocabulary}
        in_vocabulary.add(set(extracted), set(reachable))

        for key, name in truth.items():
            if name not in vocabulary:
                unreachable[name] = unreachable.get(name, 0) + 1
            elif key not in extracted:
                continue
        for key, name in extracted.items():
            if key not in truth:
                false_positive_counts[name] = false_positive_counts.get(name, 0) + 1

    gold_total = sum(len(item.pair.required_skills_truth) for item in predictions)
    return {
        "gold_label_count": gold_total,
        "overall": overall.as_dict(),
        "in_vocabulary": in_vocabulary.as_dict(),
        "macro_f1_per_pair": round(statistics.fmean(per_pair_f1), 4),
        "gold_labels_outside_taxonomy": {
            "count": sum(unreachable.values()),
            "share": round(sum(unreachable.values()) / gold_total, 4) if gold_total else 0.0,
            "skills": dict(sorted(unreachable.items())),
        },
        "most_common_false_positives": dict(
            sorted(false_positive_counts.items(), key=lambda item: (-item[1], item[0]))[:15]
        ),
    }


def _count_by(values: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _harmonic(first: float, second: float) -> float:
    return 2.0 * first * second / (first + second) if (first + second) else 0.0


# ------------------------------------------------------------------ outputs
def write_json(
    path: Path,
    *,
    metrics: dict[str, Any],
    predictions: Sequence[Prediction],
    context: RunContext,
    dataset_meta: dict[str, Any],
    timestamp: datetime,
) -> None:
    """Write the machine-readable record of this run."""
    payload = {
        "generated_by": "backend/scripts/evaluate_matcher.py",
        "generated_at": timestamp.isoformat(),
        "disclaimer": (
            "Every number in this file was computed by the script from real pipeline "
            "output. No value is hand-written."
        ),
        "dataset": dataset_meta,
        "run": {
            "requested_backend": context.requested_backend,
            "embedding_backend": context.actual_backend,
            "model_name": context.model_name,
            "embedding_dimension": context.embedding_dimension,
            "is_degraded": context.is_degraded,
            "degradation_reason": context.degradation_reason,
            "taxonomy_version": context.taxonomy_version,
            "scoring_version": context.scoring_version,
            "python_version": sys.version.split()[0],
            "failed_pairs": context.failures,
        },
        "label_bands": {
            label: {"min_inclusive": low, "max_exclusive": min(high, 100.0)}
            for label, low, high in LABEL_BOUNDS
        },
        "metrics": metrics,
        "predictions": [_prediction_payload(prediction) for prediction in predictions],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _prediction_payload(prediction: Prediction) -> dict[str, Any]:
    truth = {name.casefold(): name for name in prediction.pair.required_skills_truth}
    extracted = {name.casefold(): name for name in prediction.extracted_required}
    return {
        "id": prediction.pair.id,
        "role": prediction.pair.role,
        "domain": prediction.pair.domain,
        "language": prediction.pair.language,
        "cv_language": prediction.pair.cv_language,
        "job_language": prediction.pair.job_language,
        "expected_label": prediction.pair.expected_label,
        "expected_score_range": list(prediction.pair.expected_range),
        "expected_midpoint": prediction.pair.expected_midpoint,
        "predicted_score": round(prediction.predicted_score, 2),
        "predicted_label": prediction.predicted_label,
        "engine_match_level": prediction.engine_match_level,
        "absolute_error": round(prediction.absolute_error, 2),
        "in_expected_range": prediction.in_expected_range,
        "overall_confidence": round(prediction.confidence, 4),
        "sub_scores": {key: round(value, 2) for key, value in prediction.sub_scores.items()},
        "weights_used": {key: round(value, 4) for key, value in prediction.weights_used.items()},
        "components_without_data": list(prediction.components_without_data),
        "duration_ms": prediction.duration_ms,
        "required_skills": {
            "truth": list(prediction.pair.required_skills_truth),
            "extracted": list(prediction.extracted_required),
            "matched": sorted(truth[key] for key in set(extracted) & set(truth)),
            "missed": sorted(truth[key] for key in set(truth) - set(extracted)),
            "spurious": sorted(extracted[key] for key in set(extracted) - set(truth)),
        },
    }


def write_summary(
    path: Path,
    *,
    metrics: dict[str, Any],
    predictions: Sequence[Prediction],
    context: RunContext,
    dataset_meta: dict[str, Any],
    timestamp: datetime,
) -> None:
    """Write the human-readable companion to ``latest.json``."""
    agreement = metrics["score_agreement"]
    classification = metrics["classification"]
    distribution = metrics["score_distribution"]
    skills = metrics["skill_extraction"]

    lines: list[str] = [
        "# Evaluation summary",
        "",
        "> Generated by `backend/scripts/evaluate_matcher.py`. Every number below was",
        "> computed from real pipeline output during the run described here. Nothing in",
        "> this file is hand-written; re-running the script overwrites it.",
        "",
        f"- Generated at: `{timestamp.isoformat()}`",
        f"- Dataset: `{dataset_meta['path']}` v{dataset_meta['version']} "
        f"({dataset_meta['pair_count']} pairs, sha256 `{dataset_meta['sha256'][:16]}…`)",
        f"- Requested backend: `{context.requested_backend}`",
        f"- Embedding backend actually used: `{context.actual_backend}` "
        f"(`{context.model_name}`, dim {context.embedding_dimension})",
        f"- Degraded: `{context.is_degraded}`",
        f"- Taxonomy `{context.taxonomy_version}`, scoring contract `{context.scoring_version}`",
        f"- Pairs analysed successfully: {metrics['pair_count']}"
        f"{'' if not context.failures else f' (failed: {len(context.failures)})'}",
        "",
        "## Score agreement with the human-assigned range",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| MAE (predicted vs expected midpoint) | {agreement['mae']:.2f} |",
        f"| RMSE | {agreement['rmse']:.2f} |",
        f"| Median absolute error | {agreement['median_absolute_error']:.2f} |",
        f"| Max absolute error | {agreement['max_absolute_error']:.2f} |",
        f"| Predictions inside the expected range | "
        f"{agreement['within_expected_range']}/{metrics['pair_count']} "
        f"({agreement['within_expected_range_rate'] * 100:.1f}%) |",
    ]
    for label, value in agreement["mae_by_expected_label"].items():
        lines.append(f"| MAE on `{label}` pairs | {value:.2f} |")

    lines += [
        "",
        "## Rank correlation",
        "",
        f"Spearman rho between the predicted score and the expected-label rank: "
        f"**{metrics['rank_correlation']['spearman_rho']:.4f}** "
        f"(p = {metrics['rank_correlation']['p_value']:.3g}).",
        "",
        "## Band classification (low / medium / high)",
        "",
        f"- Accuracy: **{classification['accuracy'] * 100:.1f}%**",
        f"- Macro-F1: **{classification['macro_f1']:.4f}**",
        "",
        "| Label | Precision | Recall | F1 | Support |",
        "|---|---|---|---|---|",
    ]
    for label, values in classification["per_class"].items():
        lines.append(
            f"| {label} | {values['precision']:.3f} | {values['recall']:.3f} | "
            f"{values['f1']:.3f} | {values['support']} |"
        )

    counts = classification["confusion_matrix"]["counts"]
    lines += [
        "",
        "### Confusion matrix (rows = expected, columns = predicted)",
        "",
        "| expected \\ predicted | " + " | ".join(LABELS) + " |",
        "|---|" + "---|" * len(LABELS),
    ]
    for index, label in enumerate(LABELS):
        lines.append(f"| **{label}** | " + " | ".join(str(cell) for cell in counts[index]) + " |")

    lines += [
        "",
        "## Predicted score distribution",
        "",
        f"min {distribution['min']:.2f} · p25 {distribution['p25']:.2f} · "
        f"median {distribution['median']:.2f} · mean {distribution['mean']:.2f} · "
        f"p75 {distribution['p75']:.2f} · max {distribution['max']:.2f} · "
        f"sd {distribution['stdev']:.2f}",
        "",
        "| Expected label | n | min | mean | max |",
        "|---|---|---|---|---|",
    ]
    for label, values in distribution["by_expected_label"].items():
        lines.append(
            f"| {label} | {values['count']} | {values['min']:.2f} | "
            f"{values['mean']:.2f} | {values['max']:.2f} |"
        )

    lines += [
        "",
        "## Required-skill extraction",
        "",
        f"Gold labels: {skills['gold_label_count']}. "
        f"{skills['gold_labels_outside_taxonomy']['count']} of them "
        f"({skills['gold_labels_outside_taxonomy']['share'] * 100:.1f}%) name a technology the "
        "taxonomy does not contain and are therefore unreachable by construction.",
        "",
        "| Gold set | Precision | Recall | F1 |",
        "|---|---|---|---|",
        f"| all gold labels | {skills['overall']['precision']:.3f} | "
        f"{skills['overall']['recall']:.3f} | {skills['overall']['f1']:.3f} |",
        f"| taxonomy-expressible only | {skills['in_vocabulary']['precision']:.3f} | "
        f"{skills['in_vocabulary']['recall']:.3f} | {skills['in_vocabulary']['f1']:.3f} |",
        "",
        f"Macro-F1 averaged per pair: {skills['macro_f1_per_pair']:.4f}",
        "",
        "## Per-pair results",
        "",
        "| id | role | lang | expected | range | predicted | band | Δ |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for prediction in predictions:
        pair = prediction.pair
        lines.append(
            f"| {pair.id} | {pair.role} | {pair.language} | {pair.expected_label} | "
            f"{pair.expected_range[0]:.0f}–{pair.expected_range[1]:.0f} | "
            f"{prediction.predicted_score:.2f} | {prediction.predicted_label} | "
            f"{prediction.absolute_error:.2f} |"
        )

    if context.failures:
        lines += ["", "## Failed pairs", ""]
        lines += [f"- `{failure}`" for failure in context.failures]

    lines += [
        "",
        "## Figures",
        "",
        "- `score_distribution.png` — predicted scores by expected label, with the band cuts",
        "- `confusion_matrix.png` — the table above, rendered",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def render_figures(
    output_dir: Path, metrics: dict[str, Any], predictions: Sequence[Prediction]
) -> None:
    """Render the two PNGs with the non-interactive Agg backend."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _render_distribution(output_dir / "score_distribution.png", predictions, plt)
    _render_confusion(output_dir / "confusion_matrix.png", metrics, plt)


def _render_distribution(path: Path, predictions: Sequence[Prediction], plt: Any) -> None:
    colours = {"low": "#c0504d", "medium": "#e0a458", "high": "#4f81a4"}
    grouped = [
        [item.predicted_score for item in predictions if item.pair.expected_label == label]
        for label in LABELS
    ]
    figure, axes = plt.subplots(figsize=(9, 5))
    axes.hist(
        grouped,
        bins=[value * 5 for value in range(21)],
        stacked=True,
        color=[colours[label] for label in LABELS],
        label=[
            f"expected {label} (n={len(group)})"
            for label, group in zip(LABELS, grouped, strict=True)
        ],
        edgecolor="white",
        linewidth=0.6,
    )
    # Headroom so the band captions and the legend never sit on top of a bar.
    tallest = max((int(patch.get_height()) for patch in axes.patches), default=1)
    axes.set_ylim(0, max(tallest, 1) * 1.45)
    caption_y = max(tallest, 1) * 1.12
    for boundary in (40.0, 75.0):
        axes.axvline(boundary, color="#333333", linestyle="--", linewidth=1.0)
    for centre, name in ((20.0, "low"), (57.5, "medium"), (87.5, "high")):
        axes.text(centre, caption_y, name, ha="center", fontsize=9, color="#333333")
    axes.set_xlim(0, 100)
    axes.set_xlabel("predicted overall score")
    axes.set_ylabel("number of pairs")
    axes.set_title("Predicted score distribution by human-assigned label")
    axes.legend(loc="upper right", fontsize=9)
    figure.tight_layout()
    figure.savefig(path, dpi=140)
    plt.close(figure)


def _render_confusion(path: Path, metrics: dict[str, Any], plt: Any) -> None:
    counts = metrics["classification"]["confusion_matrix"]["counts"]
    figure, axes = plt.subplots(figsize=(5.6, 5.0))
    image = axes.imshow(counts, cmap="Blues", vmin=0)
    axes.set_xticks(range(len(LABELS)), labels=list(LABELS))
    axes.set_yticks(range(len(LABELS)), labels=list(LABELS))
    axes.set_xlabel("predicted band")
    axes.set_ylabel("expected label")
    axes.set_title(
        f"Confusion matrix — accuracy {metrics['classification']['accuracy'] * 100:.1f}%, "
        f"macro-F1 {metrics['classification']['macro_f1']:.3f}",
        fontsize=10,
    )
    highest = max((cell for row in counts for cell in row), default=0)
    for row_index, row in enumerate(counts):
        for column_index, cell in enumerate(row):
            axes.text(
                column_index,
                row_index,
                str(cell),
                ha="center",
                va="center",
                color="white" if cell > highest / 2 else "#22303c",
                fontsize=13,
            )
    figure.colorbar(image, ax=axes, shrink=0.8)
    figure.tight_layout()
    figure.savefig(path, dpi=140)
    plt.close(figure)


def print_report(metrics: dict[str, Any], context: RunContext) -> None:
    """Print the readable summary table the contract asks for."""
    agreement = metrics["score_agreement"]
    classification = metrics["classification"]
    skills = metrics["skill_extraction"]
    rule = "-" * 62

    print()
    print(rule)
    print(f"{'EVALUATION SUMMARY':^62}")
    print(rule)
    print(f"{'backend':<34}{context.actual_backend}")
    print(f"{'model':<34}{context.model_name}")
    print(f"{'degraded':<34}{context.is_degraded}")
    print(f"{'pairs analysed':<34}{metrics['pair_count']}")
    print(rule)
    print(f"{'MAE (vs expected midpoint)':<34}{agreement['mae']:.2f}")
    print(f"{'RMSE':<34}{agreement['rmse']:.2f}")
    print(f"{'max absolute error':<34}{agreement['max_absolute_error']:.2f}")
    print(
        f"{'inside expected range':<34}"
        f"{agreement['within_expected_range']}/{metrics['pair_count']} "
        f"({agreement['within_expected_range_rate'] * 100:.1f}%)"
    )
    for label, value in agreement["mae_by_expected_label"].items():
        print(f"{f'  MAE on {label} pairs':<34}{value:.2f}")
    print(rule)
    print(f"{'Spearman rho (score vs rank)':<34}{metrics['rank_correlation']['spearman_rho']:.4f}")
    print(f"{'  p-value':<34}{metrics['rank_correlation']['p_value']:.3g}")
    print(rule)
    print(f"{'band accuracy':<34}{classification['accuracy'] * 100:.1f}%")
    print(f"{'band macro-F1':<34}{classification['macro_f1']:.4f}")
    print()
    print(f"  {'label':<8}{'prec':>8}{'recall':>8}{'f1':>8}{'support':>9}")
    for label, values in classification["per_class"].items():
        print(
            f"  {label:<8}{values['precision']:>8.3f}{values['recall']:>8.3f}"
            f"{values['f1']:>8.3f}{values['support']:>9}"
        )
    print()
    print("  confusion matrix (rows expected, columns predicted)")
    print(f"  {'':<8}" + "".join(f"{label:>9}" for label in LABELS))
    for index, label in enumerate(LABELS):
        row = classification["confusion_matrix"]["counts"][index]
        print(f"  {label:<8}" + "".join(f"{cell:>9}" for cell in row))
    print(rule)
    distribution = metrics["score_distribution"]
    print(
        f"{'score distribution':<34}"
        f"min {distribution['min']:.1f} / median {distribution['median']:.1f} / "
        f"max {distribution['max']:.1f} (sd {distribution['stdev']:.1f})"
    )
    for label, values in distribution["by_expected_label"].items():
        print(
            f"{f'  expected {label}':<34}"
            f"n={values['count']:<3} mean {values['mean']:.1f} "
            f"[{values['min']:.1f}, {values['max']:.1f}]"
        )
    print(rule)
    print(
        f"{'skill P / R / F1 (all gold)':<34}"
        f"{skills['overall']['precision']:.3f} / {skills['overall']['recall']:.3f} / "
        f"{skills['overall']['f1']:.3f}"
    )
    print(
        f"{'skill P / R / F1 (in-taxonomy)':<34}"
        f"{skills['in_vocabulary']['precision']:.3f} / "
        f"{skills['in_vocabulary']['recall']:.3f} / {skills['in_vocabulary']['f1']:.3f}"
    )
    print(
        f"{'gold labels outside taxonomy':<34}"
        f"{skills['gold_labels_outside_taxonomy']['count']}/{skills['gold_label_count']}"
    )
    print(rule)
    print()


# --------------------------------------------------------------------- main
def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate the matching engine on the labelled synthetic dataset.",
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="where to write the results (default: evaluation/results for --transformer, "
        "evaluation/results/lexical otherwise)",
    )
    parser.add_argument(
        "--transformer",
        action="store_true",
        help="use the real sentence-transformer model instead of the lexical backend",
    )
    parser.add_argument(
        "--timestamp",
        default=None,
        help="ISO-8601 timestamp recorded in the results (default: now, UTC)",
    )
    parser.add_argument(
        "--limit", type=int, default=0, help="analyse only the first N pairs (smoke runs)"
    )
    parser.add_argument(
        "--no-figures", action="store_true", help="skip PNG rendering (headless smoke runs)"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    # A Windows console defaults to a legacy code page; the report contains
    # Turkish role names, so make the stream able to carry them.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")

    arguments = _parse_args(argv)
    timestamp = (
        datetime.fromisoformat(arguments.timestamp) if arguments.timestamp else datetime.now(UTC)
    )

    dataset_path: Path = arguments.dataset
    try:
        document, pairs = load_dataset(dataset_path)
    except DatasetError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return EXIT_BAD_DATASET

    if arguments.limit > 0:
        if arguments.output_dir is None:
            # A partial run must never land in a published directory under the
            # name "latest": four pairs would masquerade as the whole dataset.
            print(
                "ERROR: --limit needs an explicit --output-dir so a partial run cannot "
                "overwrite the published results.",
                file=sys.stderr,
            )
            return EXIT_BAD_DATASET
        pairs = pairs[: arguments.limit]

    configure_backend(use_transformer=arguments.transformer)

    from app.core.logging import configure_logging
    from app.nlp.taxonomy import get_taxonomy

    configure_logging("WARNING")
    vocabulary = frozenset(definition.canonical_name for definition in get_taxonomy())

    requested = "transformer" if arguments.transformer else "lexical"
    context = RunContext(requested_backend=requested)
    print(f"Dataset : {dataset_path} (v{document['version']}, {len(pairs)} pairs)")
    print(f"Backend : {context.requested_backend}")
    print("Running the real pipeline for every pair ...")
    predictions = run_pairs(pairs, context)

    if not predictions:
        print("ERROR: no pair produced a result.", file=sys.stderr)
        return EXIT_PIPELINE_FAILURE

    metrics = compute_metrics(predictions, vocabulary)
    dataset_meta = {
        "path": dataset_path.resolve().relative_to(REPO_ROOT).as_posix(),
        "version": document["version"],
        "pair_count": len(pairs),
        "sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
    }

    output_dir: Path = arguments.output_dir or DEFAULT_OUTPUT_DIRS[requested]
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(
        output_dir / "latest.json",
        metrics=metrics,
        predictions=predictions,
        context=context,
        dataset_meta=dataset_meta,
        timestamp=timestamp,
    )
    write_summary(
        output_dir / "summary.md",
        metrics=metrics,
        predictions=predictions,
        context=context,
        dataset_meta=dataset_meta,
        timestamp=timestamp,
    )
    if not arguments.no_figures:
        render_figures(output_dir, metrics, predictions)

    print_report(metrics, context)
    print(f"Wrote {output_dir / 'latest.json'}")
    print(f"Wrote {output_dir / 'summary.md'}")
    if not arguments.no_figures:
        print(f"Wrote {output_dir / 'score_distribution.png'}")
        print(f"Wrote {output_dir / 'confusion_matrix.png'}")

    if context.failures:
        print(f"ERROR: {len(context.failures)} pair(s) failed to analyse.", file=sys.stderr)
        return EXIT_PIPELINE_FAILURE
    if arguments.transformer and context.is_degraded:
        print(
            "ERROR: --transformer was requested but the engine fell back to the lexical "
            f"backend ({context.degradation_reason}).",
            file=sys.stderr,
        )
        return EXIT_BACKEND_MISMATCH
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
