"""Tests for the independent OLS metric evaluator."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from scientist_bot.verification.evaluator import compare_numeric_metric, evaluate_ols_predictions


def test_compare_numeric_metric_match_and_miss() -> None:
    match = compare_numeric_metric(
        target_value=0.35, computed_value=0.3500002, tolerance=1e-5, metric_name="rmse"
    )
    assert match.verdict == "match"
    assert match.comparable is True

    miss = compare_numeric_metric(
        target_value=0.35, computed_value=0.50, tolerance=1e-5, metric_name="rmse"
    )
    assert miss.verdict == "miss"
    assert miss.absolute_error == pytest.approx(0.15)


def test_evaluate_ols_predictions_computes_exact_rmse(tmp_path: Path) -> None:
    ds = tmp_path / "data.csv"
    preds = tmp_path / "preds.csv"
    ds.write_text("id,x,y\na,0,1.0\nb,1,3.0\nc,2,5.0\n", encoding="utf-8")
    preds.write_text("id,y_pred\na,1.0\nb,4.0\nc,5.0\n", encoding="utf-8")
    expected_rmse = math.sqrt(1.0 / 3.0)

    ev = evaluate_ols_predictions(
        run_id="eval-1",
        dataset_csv=ds,
        predictions_csv=preds,
        target_rmse=expected_rmse,
        tolerance=1e-6,
        runner_reported_rmse=expected_rmse,
    )
    assert ev.independently_computed_value == pytest.approx(expected_rmse)
    assert ev.runner_matches_independent is True
    assert ev.comparison.verdict == "match"


def test_evaluate_ols_flags_runner_disagreement(tmp_path: Path) -> None:
    ds = tmp_path / "data.csv"
    preds = tmp_path / "preds.csv"
    ds.write_text("id,x,y\na,0,1.0\nb,1,3.0\n", encoding="utf-8")
    preds.write_text("id,y_pred\na,1.0\nb,4.0\n", encoding="utf-8")

    ev = evaluate_ols_predictions(
        run_id="eval-2",
        dataset_csv=ds,
        predictions_csv=preds,
        target_rmse=0.0,
        tolerance=1e-3,
        runner_reported_rmse=0.0,  # Lies and reports 0.0 instead of sqrt(0.5)
    )
    assert ev.runner_matches_independent is False
    assert ev.comparison.verdict == "needs_review"
    assert ev.independently_computed_value == pytest.approx(math.sqrt(0.5))


def test_evaluate_ols_rejects_mismatched_ids(tmp_path: Path) -> None:
    ds = tmp_path / "data.csv"
    preds = tmp_path / "preds.csv"
    ds.write_text("id,x,y\na,0,1.0\nb,1,3.0\n", encoding="utf-8")
    preds.write_text("id,y_pred\na,1.0\nc,3.0\n", encoding="utf-8")

    with pytest.raises(ValueError, match="IDs do not match"):
        evaluate_ols_predictions(
            run_id="eval-3",
            dataset_csv=ds,
            predictions_csv=preds,
            target_rmse=0.0,
            tolerance=1e-3,
        )
