"""Tests for the independent binary Brier-score evaluator."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from scientist_bot.core.hashing import sha256_file
from scientist_bot.verification.evaluator import compute_brier_score, evaluate_brier_predictions


def test_compute_brier_score_hand_calculated_fixtures() -> None:
    # (0.9-1)^2 + (0.2-0)^2 + (0.8-1)^2 + (0.1-0)^2 = 0.01 + 0.04 + 0.04 + 0.01 = 0.10 / 4 = 0.025
    assert compute_brier_score([1.0, 0.0, 1.0, 0.0], [0.9, 0.2, 0.8, 0.1]) == pytest.approx(0.025)
    assert compute_brier_score([1.0, 0.0], [1.0, 0.0]) == pytest.approx(0.0)
    assert compute_brier_score([1.0, 0.0], [0.0, 1.0]) == pytest.approx(1.0)


def test_compute_brier_score_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        compute_brier_score([], [])
    with pytest.raises(ValueError, match="length mismatch"):
        compute_brier_score([1.0, 0.0], [0.5])
    with pytest.raises(ValueError, match="binary label"):
        compute_brier_score([0.5, 0.0], [0.5, 0.5])
    with pytest.raises(ValueError, match="within \\[0, 1\\]"):
        compute_brier_score([1.0], [1.01])
    with pytest.raises(ValueError, match="within \\[0, 1\\]"):
        compute_brier_score([0.0], [-0.01])
    with pytest.raises(ValueError, match="non-finite"):
        compute_brier_score([1.0], [math.nan])
    with pytest.raises(ValueError, match="non-finite"):
        compute_brier_score([1.0], [math.inf])


def test_evaluate_brier_predictions_match_miss_and_runner_disagreement(tmp_path: Path) -> None:
    labels = tmp_path / "labels.csv"
    labels.write_text("id,y_true\n1,1\n2,0\n3,1\n4,0\n", encoding="utf-8")
    preds = tmp_path / "preds.csv"
    preds.write_text("id,p_pred\n4,0.1\n2,0.2\n1,0.9\n3,0.8\n", encoding="utf-8")

    # Exact match within tolerance (0.025 vs 0.0252 +- 0.0005).
    ev_match = evaluate_brier_predictions(
        run_id="brier-test-1",
        labels_csv=labels,
        predictions_csv=preds,
        target_brier=0.0252,
        tolerance=0.0005,
        runner_reported_brier=0.025,
    )
    assert ev_match.evaluator_name == "independent_brier_evaluator_v1"
    assert ev_match.independently_computed_value == pytest.approx(0.025)
    assert ev_match.input_sha256 == sha256_file(labels)
    assert ev_match.predictions_sha256 == sha256_file(preds)
    assert ev_match.runner_matches_independent is True
    assert ev_match.comparison.verdict == "match"
    assert ev_match.additional_metrics["threshold_independent"] == 1.0

    # Miss outside tolerance.
    ev_miss = evaluate_brier_predictions(
        run_id="brier-test-2",
        labels_csv=labels,
        predictions_csv=preds,
        target_brier=0.012,
        tolerance=0.0005,
    )
    assert ev_miss.comparison.verdict == "miss"

    # Runner self-report disagrees -> downgraded to needs_review.
    ev_disagree = evaluate_brier_predictions(
        run_id="brier-test-3",
        labels_csv=labels,
        predictions_csv=preds,
        target_brier=0.025,
        tolerance=0.0005,
        runner_reported_brier=0.012,
    )
    assert ev_disagree.runner_matches_independent is False
    assert ev_disagree.comparison.verdict == "needs_review"


def test_evaluate_brier_predictions_rejects_bad_csv_and_missing_ids(tmp_path: Path) -> None:
    labels = tmp_path / "labels.csv"
    labels.write_text("id,y_true\n1,1\n2,0\n", encoding="utf-8")

    bad_na = tmp_path / "bad_na.csv"
    bad_na.write_text("id,p_pred\n1,NA\n2,0.1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing or non-finite"):
        evaluate_brier_predictions(
            run_id="b-na",
            labels_csv=labels,
            predictions_csv=bad_na,
            target_brier=0.01,
            tolerance=0.001,
        )

    bad_ids = tmp_path / "bad_ids.csv"
    bad_ids.write_text("id,p_pred\n1,0.9\n99,0.1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="IDs do not match"):
        evaluate_brier_predictions(
            run_id="b-id",
            labels_csv=labels,
            predictions_csv=bad_ids,
            target_brier=0.01,
            tolerance=0.001,
        )
