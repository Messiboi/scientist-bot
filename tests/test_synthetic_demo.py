"""Integration tests for evidence verification, synthetic demo determinism, and tampering."""

from __future__ import annotations

import json
from pathlib import Path

from scientist_bot.core.run_store import RunStore
from scientist_bot.schemas import CodeEvidence, PaperEvidence
from scientist_bot.verification.validators import (
    validate_run_directory,
    verify_code_evidence,
    verify_text_evidence,
)
from scientist_bot.workflows.synthetic_demo import run_synthetic_demo


def test_text_and_code_evidence_verification(tmp_path: Path) -> None:
    ev = PaperEvidence(quote="RMSE = 0.35 on validation", locator="Sec 4")
    assert verify_text_evidence("Results show\nRMSE =   0.35 on validation set.", ev) is True
    assert verify_text_evidence("Different text entirely.", ev) is False

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "model.py").write_text("def fit():\n    return 42\n", encoding="utf-8")
    assert verify_code_evidence(repo, CodeEvidence(path="model.py", snippet="return 42")) == []
    assert verify_code_evidence(repo, CodeEvidence(path="model.py", snippet="return 99")) != []


def test_synthetic_demo_is_deterministic_and_valid(tmp_path: Path) -> None:
    store = RunStore(base_dir=tmp_path)
    run_a = run_synthetic_demo(store=store, run_id="det-a")
    run_b = run_synthetic_demo(store=store, run_id="det-b")

    assert run_a.validation.valid is True
    assert run_b.validation.valid is True
    assert run_a.verdict == "match"
    assert run_a.target_rmse == run_b.target_rmse
    assert run_a.computed_rmse == run_b.computed_rmse

    # Deterministic input and output artifacts must match byte-for-byte.
    for rel in (
        "inputs/synthetic_observations.csv",
        "artifacts/predictions.csv",
        "artifacts/metrics.json",
        "workspace/synthetic_repo/run_ols.py",
    ):
        assert (run_a.run_dir / rel).read_bytes() == (run_b.run_dir / rel).read_bytes()

    report = json.loads((run_a.run_dir / "final_report.json").read_text(encoding="utf-8"))
    assert report["is_synthetic"] is True
    assert "synthetic" in report["disclaimer"].lower()


def test_validator_catches_tampered_artifact(tmp_path: Path) -> None:
    store = RunStore(base_dir=tmp_path)
    outcome = run_synthetic_demo(store=store, run_id="tamper-1")
    metrics = outcome.run_dir / "artifacts" / "metrics.json"
    metrics.write_text('{"rmse": 0.0}\n', encoding="utf-8")

    result = validate_run_directory(outcome.run_dir)
    assert result.valid is False
    assert any("SHA-256 mismatch" in err for err in result.errors)


def test_validator_catches_incomplete_run(tmp_path: Path) -> None:
    store = RunStore(base_dir=tmp_path)
    outcome = run_synthetic_demo(store=store, run_id="incomplete-1")
    (outcome.run_dir / "provenance.json").unlink()

    result = validate_run_directory(outcome.run_dir)
    assert result.valid is False
    assert any("missing required run artifacts" in err for err in result.errors)


def test_validator_catches_hash_chain_break(tmp_path: Path) -> None:
    store = RunStore(base_dir=tmp_path)
    outcome = run_synthetic_demo(store=store, run_id="chain-1")
    manifest_path = outcome.run_dir / "execution_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["target_sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = validate_run_directory(outcome.run_dir)
    assert result.valid is False
    assert any("target_sha256" in err for err in result.errors)
