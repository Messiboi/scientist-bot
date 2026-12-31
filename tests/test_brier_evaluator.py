"""Tests for the independent binary Brier-score evaluator and input-integrity hardening."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from scientist_bot.core.hashing import sha256_bytes, sha256_file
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

    ev_miss = evaluate_brier_predictions(
        run_id="brier-test-2",
        labels_csv=labels,
        predictions_csv=preds,
        target_brier=0.012,
        tolerance=0.0005,
    )
    assert ev_miss.comparison.verdict == "miss"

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


def test_evaluate_brier_input_integrity_hardening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    labels = tmp_path / "labels.csv"
    labels.write_text("id,y_true\n1,1\n2,0\n", encoding="utf-8")
    preds = tmp_path / "preds.csv"
    preds.write_text("id,p_pred\n1,0.9\n2,0.1\n", encoding="utf-8")

    # Invalid UTF-8 rejected.
    bad_utf8 = tmp_path / "bad_utf8.csv"
    bad_utf8.write_bytes(b"id,p_pred\n1,\xff\xfe\n2,0.1\n")
    with pytest.raises(ValueError, match="invalid UTF-8"):
        evaluate_brier_predictions(
            run_id="b-utf8",
            labels_csv=labels,
            predictions_csv=bad_utf8,
            target_brier=0.01,
            tolerance=0.001,
        )

    # Oversized file rejected.
    with pytest.raises(ValueError, match="max_bytes"):
        evaluate_brier_predictions(
            run_id="b-big",
            labels_csv=labels,
            predictions_csv=preds,
            target_brier=0.01,
            tolerance=0.001,
            max_bytes=8,
        )

    # Exceeding max_rows rejected.
    with pytest.raises(ValueError, match="max_rows"):
        evaluate_brier_predictions(
            run_id="b-rows",
            labels_csv=labels,
            predictions_csv=preds,
            target_brier=0.01,
            tolerance=0.001,
            max_rows=1,
        )

    # Duplicate header rejected.
    dup_hdr = tmp_path / "dup_hdr.csv"
    dup_hdr.write_text("id,p_pred,p_pred\n1,0.9,0.8\n2,0.1,0.2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate header"):
        evaluate_brier_predictions(
            run_id="b-dup-hdr",
            labels_csv=labels,
            predictions_csv=dup_hdr,
            target_brier=0.01,
            tolerance=0.001,
        )

    # Malformed row length rejected.
    bad_row = tmp_path / "bad_row.csv"
    bad_row.write_text("id,p_pred\n1,0.9\n2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed CSV row"):
        evaluate_brier_predictions(
            run_id="b-row",
            labels_csv=labels,
            predictions_csv=bad_row,
            target_brier=0.01,
            tolerance=0.001,
        )

    # Missing/NA values and mismatched IDs rejected.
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

    # Symlink rejected.
    link = tmp_path / "link.csv"
    link.symlink_to(preds)
    with pytest.raises(ValueError, match="symlink"):
        evaluate_brier_predictions(
            run_id="b-sym",
            labels_csv=labels,
            predictions_csv=link,
            target_brier=0.01,
            tolerance=0.001,
        )

    # Verify single-read snapshot (hash comes from exact parsed bytes, even if mutated later).
    original_read_bytes = Path.read_bytes
    original_preds_bytes = original_read_bytes(preds)
    read_counts: dict[str, int] = {}

    def counting_read(self: Path) -> bytes:
        read_counts[self.name] = read_counts.get(self.name, 0) + 1
        data = original_read_bytes(self)
        if self == preds:
            # Mutate file on disk AFTER reading snapshot to prove hash binds to parsed bytes.
            self.write_text("id,p_pred\n1,0.0\n2,1.0\n", encoding="utf-8")
        return data

    monkeypatch.setattr(Path, "read_bytes", counting_read)
    ev_snap = evaluate_brier_predictions(
        run_id="b-snap",
        labels_csv=labels,
        predictions_csv=preds,
        target_brier=0.01,
        tolerance=0.001,
    )
    assert read_counts["labels.csv"] == 1
    assert read_counts["preds.csv"] == 1
    assert ev_snap.predictions_sha256 == sha256_bytes(original_preds_bytes)
    assert ev_snap.independently_computed_value == pytest.approx(0.01)
