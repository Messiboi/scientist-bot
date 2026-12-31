"""Independent scientific metric evaluator.

The LLM and the experiment runner are NEVER the final authority on correctness.
This module independently reads raw input observations and saved prediction rows,
recomputes RMSE and R^2 from scratch, and compares them deterministically against
the frozen target value and tolerance.
"""

from __future__ import annotations

import csv
import io
import math
from datetime import datetime, timezone
from pathlib import Path

from scientist_bot.core.hashing import sha256_bytes, sha256_file
from scientist_bot.schemas.report import IndependentEvaluation, MetricComparison

DEFAULT_MAX_EVAL_BYTES = 50 * 1024 * 1024
DEFAULT_MAX_EVAL_ROWS = 1_000_000


def compare_numeric_metric(
    *,
    target_value: float,
    computed_value: float,
    tolerance: float,
    metric_name: str,
) -> MetricComparison:
    """Compare an independently computed numeric metric against its frozen target."""
    if not (math.isfinite(target_value) and math.isfinite(computed_value)):
        return MetricComparison(
            comparable=False,
            calculation=f"non-finite value detected for {metric_name}",
            tolerance=tolerance,
            verdict="needs_review",
            explanation="Target or independently computed metric is NaN or infinite.",
        )

    abs_err = abs(computed_value - target_value)
    rel_err_pct = (abs_err / abs(target_value) * 100.0) if target_value != 0.0 else None
    within = abs_err <= tolerance
    verdict = "match" if within else "miss"
    calculation = (
        f"|{computed_value:.8f} - {target_value:.8f}| = {abs_err:.8f} "
        f"({'<=' if within else '>'} tolerance {tolerance:.8f})"
    )
    explanation = (
        f"Independently computed {metric_name}={computed_value:.8f} matches frozen target "
        f"{target_value:.8f} within tolerance {tolerance:.8f}."
        if within
        else f"Independently computed {metric_name}={computed_value:.8f} differs from target "
        f"{target_value:.8f} by {abs_err:.8f}, exceeding tolerance {tolerance:.8f}."
    )
    return MetricComparison(
        comparable=True,
        calculation=calculation,
        absolute_error=abs_err,
        relative_error_percent=rel_err_pct,
        tolerance=tolerance,
        verdict=verdict,
        explanation=explanation,
    )


def _read_csv_rows(path: Path, required_columns: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"required evaluation file missing: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV file is missing a header row: {path}")
        missing = [col for col in required_columns if col not in reader.fieldnames]
        if missing:
            raise ValueError(f"CSV file {path.name} missing required columns: {', '.join(missing)}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"CSV file contains no rows: {path}")
    return rows


def evaluate_ols_predictions(
    *,
    run_id: str,
    dataset_csv: Path,
    predictions_csv: Path,
    target_rmse: float,
    tolerance: float,
    runner_reported_rmse: float | None = None,
    runner_consistency_tol: float = 1e-9,
) -> IndependentEvaluation:
    """Independently compute RMSE and R^2 by joining raw ground truth and predictions."""
    data_rows = _read_csv_rows(dataset_csv, ("id", "x", "y"))
    pred_rows = _read_csv_rows(predictions_csv, ("id", "y_pred"))

    truth_by_id: dict[str, float] = {}
    for row in data_rows:
        row_id = row["id"].strip()
        if row_id in truth_by_id:
            raise ValueError(f"duplicate id in dataset CSV: {row_id}")
        truth_by_id[row_id] = float(row["y"])

    pred_by_id: dict[str, float] = {}
    for row in pred_rows:
        row_id = row["id"].strip()
        if row_id in pred_by_id:
            raise ValueError(f"duplicate id in predictions CSV: {row_id}")
        pred_by_id[row_id] = float(row["y_pred"])

    if set(truth_by_id.keys()) != set(pred_by_id.keys()):
        missing_preds = sorted(set(truth_by_id.keys()) - set(pred_by_id.keys()))
        extra_preds = sorted(set(pred_by_id.keys()) - set(truth_by_id.keys()))
        raise ValueError(
            f"prediction IDs do not match ground-truth IDs "
            f"(missing={missing_preds[:5]}, extra={extra_preds[:5]})"
        )

    ordered_ids = sorted(truth_by_id.keys())
    y_true = [truth_by_id[row_id] for row_id in ordered_ids]
    y_pred = [pred_by_id[row_id] for row_id in ordered_ids]
    n = len(y_true)

    sse = sum((yt - yp) ** 2 for yt, yp in zip(y_true, y_pred, strict=True))
    rmse = math.sqrt(sse / n)
    mae = sum(abs(yt - yp) for yt, yp in zip(y_true, y_pred, strict=True)) / n
    y_mean = sum(y_true) / n
    sst = sum((yt - y_mean) ** 2 for yt in y_true)
    r2 = 1.0 - (sse / sst) if sst > 0.0 else 0.0

    comparison = compare_numeric_metric(
        target_value=target_rmse,
        computed_value=rmse,
        tolerance=tolerance,
        metric_name="rmse",
    )

    runner_matches: bool | None = None
    if runner_reported_rmse is not None:
        runner_matches = math.isfinite(runner_reported_rmse) and (
            abs(runner_reported_rmse - rmse) <= runner_consistency_tol
        )
        if not runner_matches:
            comparison = MetricComparison(
                comparable=True,
                calculation=comparison.calculation,
                absolute_error=comparison.absolute_error,
                relative_error_percent=comparison.relative_error_percent,
                tolerance=comparison.tolerance,
                verdict="needs_review",
                explanation=(
                    f"Runner-reported RMSE ({runner_reported_rmse:.8f}) disagrees with "
                    f"independently computed RMSE ({rmse:.8f}). Independent value takes precedence."
                ),
            )

    return IndependentEvaluation(
        run_id=run_id,
        evaluator_name="independent_ols_evaluator_v1",
        metric_name="rmse",
        target_value=target_rmse,
        runner_reported_value=runner_reported_rmse,
        independently_computed_value=rmse,
        additional_metrics={"mae": mae, "r2": r2, "n_samples": float(n)},
        runner_matches_independent=runner_matches,
        input_sha256=sha256_file(dataset_csv),
        predictions_sha256=sha256_file(predictions_csv),
        comparison=comparison,
        evaluated_at_utc=datetime.now(timezone.utc).isoformat(),
    )


def compute_brier_score(y_true: list[float], p_pred: list[float]) -> float:
    """Independently compute standard binary Brier score: ``mean((p_i - y_i)^2)``.

    Validates equal non-empty lengths, binary outcomes in ``{0, 1}``, finite
    probabilities in ``[0, 1]``, and rejects any NaN/Inf values. This metric is
    strictly probability-based and threshold-independent.
    """
    if not y_true or not p_pred:
        raise ValueError("y_true and p_pred must be non-empty")
    if len(y_true) != len(p_pred):
        raise ValueError(f"length mismatch: len(y_true)={len(y_true)} != len(p_pred)={len(p_pred)}")
    total = 0.0
    for idx, (yt, pp) in enumerate(zip(y_true, p_pred, strict=True)):
        if not (math.isfinite(yt) and math.isfinite(pp)):
            raise ValueError(f"non-finite value at index {idx}: y_true={yt!r}, p_pred={pp!r}")
        if yt not in (0.0, 1.0):
            raise ValueError(f"binary label at index {idx} must be 0 or 1, got {yt!r}")
        if not (0.0 <= pp <= 1.0):
            raise ValueError(
                f"predicted probability at index {idx} must be within [0, 1], got {pp!r}"
            )
        total += (pp - yt) ** 2
    return total / len(y_true)


def _parse_strict_float(raw: str, *, field: str, row_id: str) -> float:
    cleaned = raw.strip()
    if not cleaned or cleaned.lower() in {"na", "n/a", "nan", "null", "none", "inf", "-inf"}:
        raise ValueError(f"missing or non-finite {field} for id={row_id!r}: {raw!r}")
    val = float(cleaned)
    if not math.isfinite(val):
        raise ValueError(f"non-finite {field} for id={row_id!r}: {raw!r}")
    return val


def _read_strict_eval_csv_snapshot(
    path: Path,
    required_columns: tuple[str, ...],
    *,
    max_bytes: int = DEFAULT_MAX_EVAL_BYTES,
    max_rows: int = DEFAULT_MAX_EVAL_ROWS,
) -> tuple[str, list[dict[str, str]]]:
    """Read raw CSV bytes once, hash them, validate UTF-8, headers, row lengths, and bounds."""
    if path.is_symlink():
        raise ValueError(f"refusing to follow symlink for evaluation file: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"required evaluation file missing: {path}")
    stat_size = path.stat().st_size
    if stat_size > max_bytes:
        raise ValueError(
            f"evaluation file exceeds max_bytes ({stat_size} > {max_bytes}): {path.name}"
        )
    raw = path.read_bytes()
    if len(raw) > max_bytes:
        raise ValueError(
            f"evaluation file grew beyond max_bytes ({len(raw)} > {max_bytes}): {path.name}"
        )
    digest = sha256_bytes(raw)
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"evaluation file {path.name} (sha256={digest[:12]}...) contains invalid UTF-8 "
            f"at offset {exc.start}: {exc.reason}"
        ) from exc

    parsed = list(csv.reader(io.StringIO(text, newline="")))
    if not parsed:
        raise ValueError(f"CSV file is missing a header row: {path.name}")
    header = parsed[0]
    if not header:
        raise ValueError(f"CSV file has an empty header row: {path.name}")
    if len(header) != len(set(header)):
        raise ValueError(f"CSV file {path.name} contains duplicate header column names")
    missing = [col for col in required_columns if col not in header]
    if missing:
        raise ValueError(f"CSV file {path.name} missing required columns: {', '.join(missing)}")

    data_rows = parsed[1:]
    if not data_rows:
        raise ValueError(f"CSV file contains no rows: {path.name}")
    if len(data_rows) > max_rows:
        raise ValueError(f"CSV file {path.name} exceeds max_rows ({len(data_rows)} > {max_rows})")

    expected_len = len(header)
    dict_rows: list[dict[str, str]] = []
    for row_idx, row in enumerate(data_rows, start=2):
        if len(row) != expected_len:
            raise ValueError(
                f"malformed CSV row {row_idx} in {path.name}: expected {expected_len} columns, "
                f"got {len(row)}"
            )
        dict_rows.append(dict(zip(header, row, strict=True)))
    return digest, dict_rows


def evaluate_brier_predictions(
    *,
    run_id: str,
    labels_csv: Path,
    predictions_csv: Path,
    target_brier: float,
    tolerance: float,
    label_column: str = "y_true",
    prob_column: str = "p_pred",
    id_column: str = "id",
    runner_reported_brier: float | None = None,
    runner_consistency_tol: float = 1e-9,
    max_bytes: int = DEFAULT_MAX_EVAL_BYTES,
    max_rows: int = DEFAULT_MAX_EVAL_ROWS,
) -> IndependentEvaluation:
    """Independently compute binary Brier score from raw label and probability CSVs.

    Distinct from threshold-dependent classification metrics (accuracy, sensitivity,
    specificity, Youden threshold). Computes SHA-256 digests directly from the exact
    byte snapshots that were parsed (eliminating TOCTOU reread mismatches).
    """
    labels_sha, label_rows = _read_strict_eval_csv_snapshot(
        labels_csv,
        (id_column, label_column),
        max_bytes=max_bytes,
        max_rows=max_rows,
    )
    preds_sha, pred_rows = _read_strict_eval_csv_snapshot(
        predictions_csv,
        (id_column, prob_column),
        max_bytes=max_bytes,
        max_rows=max_rows,
    )

    truth_by_id: dict[str, float] = {}
    for row in label_rows:
        row_id = row[id_column].strip()
        if not row_id:
            raise ValueError("empty id encountered in labels CSV")
        if row_id in truth_by_id:
            raise ValueError(f"duplicate id in labels CSV: {row_id}")
        truth_by_id[row_id] = _parse_strict_float(
            row[label_column], field=label_column, row_id=row_id
        )

    pred_by_id: dict[str, float] = {}
    for row in pred_rows:
        row_id = row[id_column].strip()
        if not row_id:
            raise ValueError("empty id encountered in predictions CSV")
        if row_id in pred_by_id:
            raise ValueError(f"duplicate id in predictions CSV: {row_id}")
        pred_by_id[row_id] = _parse_strict_float(row[prob_column], field=prob_column, row_id=row_id)

    if set(truth_by_id.keys()) != set(pred_by_id.keys()):
        missing_preds = sorted(set(truth_by_id.keys()) - set(pred_by_id.keys()))
        extra_preds = sorted(set(pred_by_id.keys()) - set(truth_by_id.keys()))
        raise ValueError(
            f"prediction IDs do not match label IDs "
            f"(missing={missing_preds[:5]}, extra={extra_preds[:5]})"
        )

    ordered_ids = sorted(truth_by_id.keys())
    y_true = [truth_by_id[rid] for rid in ordered_ids]
    p_pred = [pred_by_id[rid] for rid in ordered_ids]
    brier = compute_brier_score(y_true, p_pred)

    comparison = compare_numeric_metric(
        target_value=target_brier,
        computed_value=brier,
        tolerance=tolerance,
        metric_name="brier",
    )

    runner_matches: bool | None = None
    if runner_reported_brier is not None:
        runner_matches = math.isfinite(runner_reported_brier) and (
            abs(runner_reported_brier - brier) <= runner_consistency_tol
        )
        if not runner_matches:
            comparison = MetricComparison(
                comparable=True,
                calculation=comparison.calculation,
                absolute_error=comparison.absolute_error,
                relative_error_percent=comparison.relative_error_percent,
                tolerance=comparison.tolerance,
                verdict="needs_review",
                explanation=(
                    f"Runner-reported Brier ({runner_reported_brier:.8f}) disagrees with "
                    f"independently computed Brier ({brier:.8f}). Independent value takes "
                    "precedence."
                ),
            )

    pos_rate = sum(y_true) / len(y_true)
    null_brier = pos_rate * (1.0 - pos_rate)
    return IndependentEvaluation(
        run_id=run_id,
        evaluator_name="independent_brier_evaluator_v1",
        metric_name="brier",
        target_value=target_brier,
        runner_reported_value=runner_reported_brier,
        independently_computed_value=brier,
        additional_metrics={
            "n_samples": float(len(y_true)),
            "prevalence": pos_rate,
            "null_model_brier": null_brier,
            "threshold_independent": 1.0,
        },
        runner_matches_independent=runner_matches,
        input_sha256=labels_sha,
        predictions_sha256=preds_sha,
        comparison=comparison,
        evaluated_at_utc=datetime.now(timezone.utc).isoformat(),
    )
