"""Independent scientific metric evaluator.

The LLM and the experiment runner are NEVER the final authority on correctness.
This module independently reads raw input observations and saved prediction rows,
recomputes RMSE and R^2 from scratch, and compares them deterministically against
the frozen target value and tolerance.
"""

from __future__ import annotations

import csv
import math
from datetime import datetime, timezone
from pathlib import Path

from scientist_bot.core.hashing import sha256_file
from scientist_bot.schemas.report import IndependentEvaluation, MetricComparison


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
