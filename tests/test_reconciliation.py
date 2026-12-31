"""Integration tests for static repo intelligence, reconciliation, KG, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

from scientist_bot.analysis.repo_intelligence import analyze_repository_directory
from scientist_bot.cli import main
from scientist_bot.schemas.knowledge_graph import KnowledgeGraph
from scientist_bot.workflows.reconciliation_demo import (
    create_synthetic_paper_and_repo_fixture_with_paper,
    run_synthetic_reconciliation_pair,
)


def test_synthetic_reconciliation_pair_and_untrusted_code_safety(tmp_path: Path) -> None:
    repo_dir = tmp_path / "repo"
    sentinel = tmp_path / "evil_sentinel.txt"

    repo_report, audit, recon, kg = run_synthetic_reconciliation_pair(
        repo_dir,
        run_id="recon-test-1",
        marker_file=sentinel,
    )

    # CRITICAL PROOF: malicious setup.py and install.sh were NEVER executed.
    assert not sentinel.exists()
    assert any("setup.py" in w and "NOT executed" in w for w in repo_report.warnings)
    assert any("install.sh" in w and "NOT executed" in w for w in repo_report.warnings)

    # Security boundary checks: LFS pointer detected, symlink skipped.
    assert "large_weights.bin" in repo_report.acquisition.lfs_pointers_detected
    assert "unsafe_link.txt" in repo_report.acquisition.symlinks_detected
    assert "unsafe_link.txt" not in repo_report.files_inspected

    # Code intelligence checks.
    assert "pyproject.toml" in repo_report.config_files
    assert "config.json" in repo_report.config_files
    assert "settings.ini" in repo_report.config_files
    assert "train.py" in repo_report.experiment_scripts
    assert any(d.name == "numpy" for d in repo_report.dependency_declarations)
    assert any(d.name == "scipy" for d in repo_report.dependency_declarations)
    assert any(m.name == "compute_rmse" for m in repo_report.metric_definitions)
    assert len(repo_report.entrypoint_candidates) >= 1

    # Reconciliation finding checks (hardened Milestone 3.1 semantics).
    by_name = {item.setting_name: item for item in recon.items}
    assert recon.paper_verified_count == 4
    assert recon.paper_unverified_count == 0
    assert by_name["learning_rate"].paper_evidence_verified is True
    assert by_name["learning_rate"].finding == "match"
    # Static literal match alone is NOT resolved because consumption is not confirmed.
    assert by_name["learning_rate"].resolution_status == "needs_review"
    assert recon.direction_a_matched == 0
    assert recon.direction_a_candidate_matches >= 1
    assert by_name["batch_size"].finding == "conflict_detected"
    assert by_name["batch_size"].resolution_status == "needs_review"
    assert by_name["dropout"].finding == "paper_not_implemented"
    assert by_name["dropout"].resolution_status == "unresolved"
    assert by_name["weight_decay"].finding == "paper_missing"
    assert by_name["weight_decay"].resolution_status == "needs_review"
    assert by_name["rmse"].finding == "paper_partially_implemented"
    assert by_name["rmse"].resolution_status == "needs_review"
    assert recon.overall_status == "conflicts_detected"
    assert audit.repository_commit == "1" * 40

    # KnowledgeGraph epistemic integrity: never promotes static findings to verified conclusions.
    assert isinstance(kg, KnowledgeGraph)
    assert len(kg.nodes) >= 5
    assert len(kg.edges) >= 4
    assert all(n.epistemic_category != "independently_verified_conclusion" for n in kg.nodes)


def test_oversized_file_skipped(tmp_path: Path) -> None:
    from scientist_bot.adapters.repo_acquisition import RepoAcquisitionLimits

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "small.py").write_text("SEED = 1\n", encoding="utf-8")
    (repo_dir / "big.txt").write_text("x" * 2000, encoding="utf-8")

    report = analyze_repository_directory(
        repo_dir,
        run_id="size-check",
        limits=RepoAcquisitionLimits(max_file_bytes=500),
    )
    assert "small.py" in report.files_inspected
    assert "big.txt" in report.acquisition.oversized_files_skipped
    assert "big.txt" not in report.files_inspected


def test_cli_audit_config_inspect_config_and_audit_report(tmp_path: Path, capsys: object) -> None:
    runs_dir = tmp_path / "runs"
    run_dir = runs_dir / "cli-recon-1"
    repo_dir = run_dir / "workspace" / "repo"
    target, syn_paper = create_synthetic_paper_and_repo_fixture_with_paper(repo_dir)
    target_path = tmp_path / "target.json"
    target_path.write_text(json.dumps(target.model_dump(), indent=2), encoding="utf-8")
    paper_path = tmp_path / "structured_paper.json"
    paper_path.write_text(json.dumps(syn_paper.model_dump(), indent=2), encoding="utf-8")

    intel = analyze_repository_directory(
        repo_dir,
        run_id="cli-recon-1",
        repository_url="local://synthetic",
        resolved_commit="2" * 40,
    )
    (run_dir / "repository_intelligence.json").write_text(
        json.dumps(intel.model_dump(), indent=2), encoding="utf-8"
    )

    rc_audit = main(
        [
            "--runs-dir",
            str(runs_dir),
            "audit-config",
            "cli-recon-1",
            "--target",
            str(target_path),
            "--paper",
            str(paper_path),
            "--json",
        ]
    )
    assert rc_audit == 0
    assert (run_dir / "configuration_audit.json").is_file()
    assert (run_dir / "reconciliation_report.json").is_file()
    assert (run_dir / "knowledge_graph.json").is_file()

    assert main(["--runs-dir", str(runs_dir), "inspect-config", "cli-recon-1"]) == 0
    assert main(["--runs-dir", str(runs_dir), "audit-report", "cli-recon-1"]) == 0

    # inspect-repo rejects unsafe URL cleanly without network call.
    rc_bad = main(
        [
            "--runs-dir",
            str(runs_dir),
            "inspect-repo",
            "https://gitlab.com/owner/repo",
            "--run-id",
            "bad-url-run",
        ]
    )
    assert rc_bad == 2
