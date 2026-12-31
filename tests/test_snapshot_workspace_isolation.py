"""Milestone 4D.3 adversarial tests for snapshot-only workspace isolation and provenance."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from scientist_bot.adapters.docker_backend import DockerExecutionPolicy, DockerIsolatedBackend
from scientist_bot.core.hashing import sha256_bytes, sha256_file
from scientist_bot.core.input_snapshot import (
    AdditionalInputDeclaration,
    prepare_execution_input_snapshot,
    verify_dataset_comparison_report,
)
from scientist_bot.schemas.dataset_audit import DatasetComparisonReport
from scientist_bot.schemas.evidence import CodeEvidence
from scientist_bot.schemas.execution import (
    ApprovalRecord,
    DatasetComparisonEvidence,
    ExecutionManifest,
    MetricExtractor,
    ResolvedInput,
    ScientificApprovalDecision,
    ScientificApprovalPacket,
    hash_execution_manifest,
    hash_scientific_approval_packet,
)

_VALID_DIGEST = "rocker/r-ver@sha256:" + ("a" * 64)
_PDF_SHA = "b" * 64
_REPO_URL = "https://github.com/example/repo"
_REPO_COMMIT = "c" * 40
_STUDY_DOI = "10.0000/test"
_DS_DOI = "10.0000/data"


def _three_approved() -> list[ScientificApprovalDecision]:
    return [
        ScientificApprovalDecision(
            decision_id="paper_reproduction_scope",
            title="Scope",
            status="approved",
            approver="alice",
            decided_at_utc="2026-12-31T10:00:00+00:00",
        ),
        ScientificApprovalDecision(
            decision_id="primary_metric_and_tolerance",
            title="Metric",
            status="approved",
            approver="alice",
            decided_at_utc="2026-12-31T10:00:00+00:00",
        ),
        ScientificApprovalDecision(
            decision_id="controlled_execution_scope",
            title="Execution",
            status="approved",
            approver="alice",
            decided_at_utc="2026-12-31T10:00:00+00:00",
        ),
    ]


def _build_fixture(
    tmp_path: Path, *, with_helper: bool = False
) -> tuple[Path, ExecutionManifest, ApprovalRecord, ScientificApprovalPacket, object, str, str]:
    run_dir = tmp_path / "run_iso"
    repo_dir = run_dir / "workspace" / "repo"
    data_dir = run_dir / "workspace" / "data"
    repo_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)
    (run_dir / "artifacts").mkdir(parents=True)

    script = repo_dir / "run.R"
    script.write_text("cat('ok')\n", encoding="utf-8")
    ds = data_dir / "wdbc.data"
    ds.write_text("1,M,10.0\n", encoding="utf-8")
    # Undeclared sibling inside original repository — must NEVER be copied or mounted!
    (repo_dir / "unapproved.R").write_text("system('echo nope')\n", encoding="utf-8")

    script_sha = sha256_file(script)
    ds_sha = sha256_file(ds)
    additional_hashes: dict[str, str] = {}
    additional_decls: list[AdditionalInputDeclaration] = []
    if with_helper:
        helper = repo_dir / "helper.R"
        helper.write_text("h <- function(x) x\n", encoding="utf-8")
        helper_sha = sha256_file(helper)
        additional_hashes["helper.R"] = helper_sha
        additional_decls.append(
            AdditionalInputDeclaration(
                source_rel_path="workspace/repo/helper.R",
                dest_name="helper.R",
                expected_sha256=helper_sha,
                role="helper_script",
                provenance_ref="repo:helper.R",
            )
        )

    manifest = ExecutionManifest(
        run_id="run_iso",
        run_kind="real_reproduction",
        is_synthetic=False,
        status="ready",
        selected_experiment="Isolated R Exp",
        backend="docker_isolated",
        script_path="workspace/repo/run.R",
        script_sha256=script_sha,
        working_subdir="workspace/repo",
        timeout_seconds=120,
        memory_limit_mb=1024,
        network_enabled=False,
        gpu_required=False,
        expected_outputs=["artifacts/preds.csv"],
        target_sha256="1" * 64,
        audit_sha256="2" * 64,
        dataset_audit_sha256="3" * 64,
        repository_commit=_REPO_COMMIT,
        study_doi=_STUDY_DOI,
        paper_pdf_sha256=_PDF_SHA,
        repository_url=_REPO_URL,
        dataset_doi=_DS_DOI,
        dataset_sha256=ds_sha,
        execution_dataset_sha256=ds_sha,
        additional_input_hashes=additional_hashes,
        entrypoint=CodeEvidence(path="run.R", locator="run.R:L1", snippet="cat('ok')"),
        scientific_configuration=[
            ResolvedInput(audit_item_id="a1", name="seed", value="42", delivery="config")
        ],
        metric_name="brier",
        metric_artifact="artifacts/preds.csv",
        paper_target_value="0.012",
        metric_extractor=MetricExtractor(
            source="artifacts/preds.csv", format="csv", selector="p_pred"
        ),
    )
    m_sha = hash_execution_manifest(manifest)
    packet = ScientificApprovalPacket(
        packet_id="pkt-iso",
        run_id="run_iso",
        run_kind="real_reproduction",
        study_doi=_STUDY_DOI,
        paper_pdf_sha256=_PDF_SHA,
        repository_url=_REPO_URL,
        repository_commit=_REPO_COMMIT,
        dataset_doi=_DS_DOI,
        dataset_sha256=ds_sha,
        execution_dataset_sha256=ds_sha,
        approved_image_digest=_VALID_DIGEST,
        additional_input_hashes=additional_hashes,
        target_sha256="1" * 64,
        audit_sha256="2" * 64,
        dataset_audit_sha256="3" * 64,
        script_sha256=script_sha,
        manifest_sha256=m_sha,
        target_frozen=True,
        decisions=_three_approved(),
        unresolved_blockers=[],
        created_at_utc="2026-12-31T09:00:00+00:00",
    )
    p_sha = hash_scientific_approval_packet(packet)
    approval = ApprovalRecord(
        run_id="run_iso",
        run_kind="real_reproduction",
        approved=True,
        approved_by="alice",
        approval_mode="human",
        approved_at_utc="2026-12-31T10:00:00+00:00",
        manifest_sha256=m_sha,
        approval_packet_sha256=p_sha,
        rationale="Explicit test human attestation.",
    )
    snap = prepare_execution_input_snapshot(
        run_dir,
        manifest=manifest,
        source_script_path=script,
        source_dataset_path=ds,
        expected_dataset_sha256=ds_sha,
        additional_inputs=additional_decls,
    )
    return run_dir, manifest, approval, packet, snap, m_sha, ds_sha


def test_original_repo_never_mounted_and_result_retains_full_provenance(tmp_path: Path) -> None:
    run_dir, manifest, approval, packet, snap, m_sha, ds_sha = _build_fixture(
        tmp_path, with_helper=True
    )
    # Plant a malicious undeclared file in the original repo AFTER snapshot creation.
    (run_dir / "workspace" / "repo" / "evil_injected.R").write_text(
        "system('id')\n", encoding="utf-8"
    )

    cmds: list[list[str]] = []

    def ok_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        cmds.append(cmd)
        (run_dir / "artifacts" / "preds.csv").write_text("id,p_pred\n1,0.9\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=ok_runner
    )
    result = backend.execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=m_sha,
        approval_packet=packet,
        input_snapshot=snap,  # type: ignore[arg-type]
        expected_dataset_sha256=ds_sha,
    )
    assert result.status == "succeeded"
    assert result.manifest_sha256 == m_sha
    assert result.approval_packet_sha256 == approval.approval_packet_sha256
    assert result.snapshot_id == snap.snapshot_id  # type: ignore[attr-defined]
    assert result.script_sha256 == manifest.script_sha256
    assert result.dataset_sha256 == ds_sha
    assert result.additional_input_hashes == manifest.additional_input_hashes
    assert result.image_digest == _VALID_DIGEST

    joined = " ".join(cmds[0])
    # Original repo directory MUST NOT appear in any volume mount!
    assert "workspace/repo" not in joined
    assert "evil_injected.R" not in joined
    assert "unapproved.R" not in joined
    # Only snapshot workspace, script, dataset, declared helper, and artifacts are mounted!
    assert f"snapshots/{snap.snapshot_id}/workspace:/workspace:ro" in joined  # type: ignore[attr-defined]
    assert "/input/extra/helper.R:ro" in joined
    assert "/artifacts:rw" in joined


def test_symlinked_snapshots_parent_and_boundary_attacks_blocked(tmp_path: Path) -> None:
    run_dir, manifest, approval, packet, snap, m_sha, ds_sha = _build_fixture(tmp_path)
    called: list[list[str]] = []

    def fake_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        called.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=fake_runner
    )

    def _expect_blocked(**overrides: object) -> None:
        kwargs: dict[str, object] = {
            "manifest_sha256": m_sha,
            "approval_packet": packet,
            "input_snapshot": snap,
            "expected_dataset_sha256": ds_sha,
        }
        kwargs.update(overrides)
        m = kwargs.pop("manifest", manifest)
        a = kwargs.pop("approval", approval)
        with pytest.raises((PermissionError, ValueError, FileNotFoundError)):
            backend.execute(run_dir, m, a, **kwargs)  # type: ignore[arg-type]

    # 1. Snapshot input path escaping snapshot root.
    _expect_blocked(
        input_snapshot=snap.model_copy(update={"script_rel_path": "workspace/repo/run.R"})  # type: ignore[attr-defined]
    )
    # 2. Tampered snapshot metadata (size mismatch).
    _expect_blocked(
        input_snapshot=snap.model_copy(update={"script_size_bytes": 99999})  # type: ignore[attr-defined]
    )
    # 3. Undeclared extra file injected inside snapshot tree.
    snap_ws = run_dir / snap.workspace_rel_path  # type: ignore[attr-defined]
    os.chmod(snap_ws, 0o700)
    (snap_ws / "sneaky.R").write_text("bad\n", encoding="utf-8")
    _expect_blocked()
    (snap_ws / "sneaky.R").unlink()
    os.chmod(snap_ws, 0o500)

    # 4. Undeclared helper hash mismatch between snapshot and manifest.
    _, m2, a2, p2, s2, _m2_sha, ds2_sha = _build_fixture(tmp_path / "helper_case", with_helper=True)
    m2_bad = m2.model_copy(update={"additional_input_hashes": {}})
    m2_bad_sha = hash_execution_manifest(m2_bad)
    with pytest.raises((PermissionError, ValueError)):
        backend.execute(
            tmp_path / "helper_case" / "run_iso",
            m2_bad,
            a2.model_copy(update={"manifest_sha256": m2_bad_sha}),
            manifest_sha256=m2_bad_sha,
            approval_packet=p2,
            input_snapshot=s2,  # type: ignore[arg-type]
            expected_dataset_sha256=ds2_sha,
        )

    # 5. Symlinked `snapshots` parent directory rejected during preparation!
    alt_run = tmp_path / "symlink_run"
    (alt_run / "workspace" / "repo").mkdir(parents=True)
    (alt_run / "workspace" / "data").mkdir(parents=True)
    outside = tmp_path / "outside_snaps"
    outside.mkdir()
    (alt_run / "snapshots").symlink_to(outside)
    sc = alt_run / "workspace" / "repo" / "run.R"
    sc.write_text("cat('ok')\n", encoding="utf-8")
    df = alt_run / "workspace" / "data" / "wdbc.data"
    df.write_text("1,M,10.0\n", encoding="utf-8")
    m_alt = manifest.model_copy(
        update={"script_sha256": sha256_file(sc), "dataset_sha256": sha256_file(df)}
    )
    with pytest.raises(ValueError, match="symlink"):
        prepare_execution_input_snapshot(
            alt_run,
            manifest=m_alt,
            source_script_path=sc,
            source_dataset_path=df,
            expected_dataset_sha256=sha256_file(df),
        )

    assert called == []


def test_comparison_report_size_encoding_and_structural_diff_hardening(tmp_path: Path) -> None:
    run_dir = tmp_path / "cmp_run"
    audits = run_dir / "audits"
    audits.mkdir(parents=True)
    report_obj = DatasetComparisonReport(
        reference_name="wdbc.data",
        reference_sha256="1" * 64,
        candidate_name="derived.csv",
        candidate_sha256="2" * 64,
        reference_rows=10,
        candidate_rows=10,
        comparable_columns=5,
        row_mismatches=0,
        cell_mismatches=0,
        max_abs_numeric_diff=0.0,
        structural_differences=["Header row added"],
        identical_substantive_data=True,
    )
    raw = json.dumps(report_obj.model_dump(), sort_keys=True).encode("utf-8")
    rpt = audits / "cmp.json"
    rpt.write_bytes(raw)
    ev = DatasetComparisonEvidence(
        canonical_dataset_doi=_DS_DOI,
        canonical_dataset_sha256="1" * 64,
        execution_dataset_sha256="2" * 64,
        comparison_report_rel_path="audits/cmp.json",
        comparison_report_sha256=sha256_bytes(raw),
        reference_rows=10,
        candidate_rows=10,
        comparable_columns=5,
        row_mismatches=0,
        cell_mismatches=0,
        structural_differences=["DIFFERENT STRUCTURAL CLAIM"],
        identical_substantive_data=True,
        source_artifact_locator="uci",
        candidate_artifact_locator="derived",
    )
    errs = verify_dataset_comparison_report(
        run_dir, ev, canonical_dataset_sha256="1" * 64, execution_dataset_sha256="2" * 64
    )
    assert any("structural_differences" in e for e in errs)

    # Oversized report rejected.
    size_errs = verify_dataset_comparison_report(
        run_dir,
        ev,
        canonical_dataset_sha256="1" * 64,
        execution_dataset_sha256="2" * 64,
        max_bytes=16,
    )
    assert any("max_bytes" in e for e in size_errs)

    # Invalid UTF-8 report rejected.
    rpt.write_bytes(b"\xff\xfe{bad")
    utf8_errs = verify_dataset_comparison_report(
        run_dir, ev, canonical_dataset_sha256="1" * 64, execution_dataset_sha256="2" * 64
    )
    assert any("invalid UTF-8" in e for e in utf8_errs)
