"""Adversarial regression suite for packet hashing, comparison evidence, and input snapshots."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from scientist_bot.adapters.docker_backend import DockerExecutionPolicy, DockerIsolatedBackend
from scientist_bot.core.hashing import sha256_bytes, sha256_file
from scientist_bot.core.input_snapshot import (
    ExecutionInputSnapshot,
    prepare_execution_input_snapshot,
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
from scientist_bot.workflows.approval import build_pending_case_a_approval_packet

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
            evidence_references=["doc:preflight"],
        ),
        ScientificApprovalDecision(
            decision_id="primary_metric_and_tolerance",
            title="Metric",
            status="approved",
            approver="alice",
            decided_at_utc="2026-12-31T10:00:00+00:00",
            evidence_references=["table:1"],
        ),
        ScientificApprovalDecision(
            decision_id="controlled_execution_scope",
            title="Execution",
            status="approved",
            approver="alice",
            decided_at_utc="2026-12-31T10:00:00+00:00",
            evidence_references=["docker:manifest"],
        ),
    ]


def _setup_run(
    tmp_path: Path,
) -> tuple[
    Path,
    ExecutionManifest,
    ApprovalRecord,
    ScientificApprovalPacket,
    ExecutionInputSnapshot,
    str,
    str,
]:
    run_dir = tmp_path / "run_1"
    (run_dir / "workspace" / "repo").mkdir(parents=True)
    (run_dir / "workspace" / "data").mkdir(parents=True)
    (run_dir / "artifacts").mkdir(parents=True)
    script = run_dir / "workspace" / "repo" / "run.R"
    script.write_text("cat('ok')\n", encoding="utf-8")
    ds = run_dir / "workspace" / "data" / "wdbc.data"
    ds.write_text("1,M,10.0\n", encoding="utf-8")
    script_sha = sha256_file(script)
    ds_sha = sha256_file(ds)

    manifest = ExecutionManifest(
        run_id="run_1",
        run_kind="real_reproduction",
        is_synthetic=False,
        status="ready",
        selected_experiment="Test R Exp",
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
    manifest_sha = hash_execution_manifest(manifest)
    packet = ScientificApprovalPacket(
        packet_id="pkt-test",
        run_id="run_1",
        run_kind="real_reproduction",
        study_doi=_STUDY_DOI,
        paper_pdf_sha256=_PDF_SHA,
        repository_url=_REPO_URL,
        repository_commit=_REPO_COMMIT,
        dataset_doi=_DS_DOI,
        dataset_sha256=ds_sha,
        execution_dataset_sha256=ds_sha,
        approved_image_digest=_VALID_DIGEST,
        target_sha256="1" * 64,
        audit_sha256="2" * 64,
        dataset_audit_sha256="3" * 64,
        script_sha256=script_sha,
        manifest_sha256=manifest_sha,
        target_frozen=True,
        decisions=_three_approved(),
        unresolved_blockers=[],
        created_at_utc="2026-12-31T09:00:00+00:00",
    )
    packet_sha = hash_scientific_approval_packet(packet)
    approval = ApprovalRecord(
        run_id="run_1",
        run_kind="real_reproduction",
        approved=True,
        approved_by="alice",
        approval_mode="human",
        approved_at_utc="2026-12-31T10:00:00+00:00",
        manifest_sha256=manifest_sha,
        approval_packet_sha256=packet_sha,
        rationale="Explicit test human attestation.",
    )
    snapshot = prepare_execution_input_snapshot(
        run_dir,
        manifest=manifest,
        source_script_path=script,
        source_dataset_path=ds,
        expected_dataset_sha256=ds_sha,
    )
    return run_dir, manifest, approval, packet, snapshot, manifest_sha, ds_sha


def _write_derived_comparison_bundle(
    run_dir: Path,
    *,
    canonical_sha: str,
    derived_bytes: bytes,
    report_override: dict[str, object] | None = None,
) -> tuple[str, DatasetComparisonEvidence]:
    derived_path = run_dir / "workspace" / "data" / "derived.csv"
    derived_path.write_bytes(derived_bytes)
    derived_sha = sha256_bytes(derived_bytes)
    report_data: dict[str, object] = {
        "schema_version": 1,
        "reference_name": "wdbc.data",
        "reference_sha256": canonical_sha,
        "candidate_name": "derived.csv",
        "candidate_sha256": derived_sha,
        "reference_rows": 1,
        "candidate_rows": 1,
        "comparable_columns": 3,
        "row_mismatches": 0,
        "cell_mismatches": 0,
        "max_abs_numeric_diff": 0.0,
        "structural_differences": ["Header row added"],
        "identical_substantive_data": True,
        "notes": ["Verified substantive equivalence."],
    }
    if report_override:
        report_data.update(report_override)
    report_obj = DatasetComparisonReport.model_validate(report_data)
    report_rel = "audits/dataset_comparison.json"
    report_path = run_dir / report_rel
    report_path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(report_obj.model_dump(), indent=2, sort_keys=True).encode("utf-8")
    report_path.write_bytes(raw)
    report_sha = sha256_bytes(raw)

    ev = DatasetComparisonEvidence(
        canonical_dataset_doi=_DS_DOI,
        canonical_dataset_sha256=canonical_sha,
        execution_dataset_sha256=derived_sha,
        comparison_report_schema_version=1,
        comparison_report_rel_path=report_rel,
        comparison_report_sha256=report_sha,
        reference_rows=report_obj.reference_rows,
        candidate_rows=report_obj.candidate_rows,
        comparable_columns=report_obj.comparable_columns,
        row_mismatches=report_obj.row_mismatches,
        cell_mismatches=report_obj.cell_mismatches,
        structural_differences=report_obj.structural_differences,
        identical_substantive_data=report_obj.identical_substantive_data,
        source_artifact_locator="uci:wdbc.data",
        candidate_artifact_locator="workspace/data/derived.csv",
    )
    return derived_sha, ev


def test_case_a_approval_packet_remains_strictly_pending() -> None:
    pkt = build_pending_case_a_approval_packet()
    assert pkt.target_frozen is False
    assert pkt.all_approved() is False
    assert pkt.approved_image_digest is None
    assert all(d.status == "pending" for d in pkt.decisions)
    file_pkt = ScientificApprovalPacket.model_validate(
        json.loads(Path("examples/case_a_approval_packet.json").read_text(encoding="utf-8"))
    )
    assert file_pkt.target_frozen is False
    assert file_pkt.all_approved() is False
    metric_dec = next(
        d for d in file_pkt.decisions if d.decision_id == "primary_metric_and_tolerance"
    )
    assert metric_dec.status == "pending"
    assert any("PMC13412056" in ref for ref in metric_dec.evidence_references)


def test_packet_hash_changes_on_every_approval_relevant_mutation(tmp_path: Path) -> None:
    _, _, _, pkt, _, _, _ = _setup_run(tmp_path)
    base_hash = hash_scientific_approval_packet(pkt)
    assert base_hash == hash_scientific_approval_packet(pkt.model_copy(deep=True))

    # Decision status, approver, timestamp, evidence refs, unresolved blockers, image digest.
    d_status = list(pkt.decisions)
    d_status[0] = d_status[0].model_copy(update={"status": "rejected"})
    assert hash_scientific_approval_packet(pkt.model_copy(update={"decisions": d_status})) != (
        base_hash
    )
    d_approver = list(pkt.decisions)
    d_approver[0] = d_approver[0].model_copy(update={"approver": "bob"})
    assert hash_scientific_approval_packet(pkt.model_copy(update={"decisions": d_approver})) != (
        base_hash
    )
    d_ts = list(pkt.decisions)
    d_ts[0] = d_ts[0].model_copy(update={"decided_at_utc": "2026-12-31T11:00:00+00:00"})
    assert hash_scientific_approval_packet(pkt.model_copy(update={"decisions": d_ts})) != base_hash
    d_refs = list(pkt.decisions)
    d_refs[0] = d_refs[0].model_copy(update={"evidence_references": ["doc:other"]})
    assert (
        hash_scientific_approval_packet(pkt.model_copy(update={"decisions": d_refs})) != base_hash
    )
    assert (
        hash_scientific_approval_packet(pkt.model_copy(update={"unresolved_blockers": ["new"]}))
        != base_hash
    )
    assert (
        hash_scientific_approval_packet(
            pkt.model_copy(update={"approved_image_digest": "rocker/r-ver@sha256:" + ("9" * 64)})
        )
        != base_hash
    )


def test_dataset_comparison_evidence_rejects_inconsistent_verdict() -> None:
    with pytest.raises(ValueError, match="inconsistent with non-zero"):
        DatasetComparisonEvidence(
            canonical_dataset_doi=_DS_DOI,
            canonical_dataset_sha256="1" * 64,
            execution_dataset_sha256="2" * 64,
            comparison_report_rel_path="audits/cmp.json",
            comparison_report_sha256="3" * 64,
            reference_rows=10,
            candidate_rows=10,
            comparable_columns=5,
            row_mismatches=1,
            cell_mismatches=2,
            identical_substantive_data=True,
            source_artifact_locator="src",
            candidate_artifact_locator="cand",
        )


def test_adversarial_approval_chain_and_snapshot_regressions(tmp_path: Path) -> None:
    run_dir, manifest, approval, packet, snapshot, manifest_sha, ds_sha = _setup_run(tmp_path)
    called: list[list[str]] = []

    def fake_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        called.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=fake_runner
    )

    def _expect_blocked(**overrides: object) -> None:
        kwargs: dict[str, object] = {
            "manifest_sha256": manifest_sha,
            "approval_packet": packet,
            "input_snapshot": snapshot,
            "expected_dataset_sha256": ds_sha,
        }
        kwargs.update(overrides)
        m = kwargs.pop("manifest", manifest)
        a = kwargs.pop("approval", approval)
        with pytest.raises((PermissionError, ValueError, FileNotFoundError)):
            backend.execute(run_dir, m, a, **kwargs)  # type: ignore[arg-type]

    # 1. Packet hash mismatch / reuse across packets / missing packet_sha256.
    _expect_blocked(approval=approval.model_copy(update={"approval_packet_sha256": None}))
    _expect_blocked(approval=approval.model_copy(update={"approval_packet_sha256": "0" * 64}))
    mutated_pkt = packet.model_copy(update={"packet_id": "other-pkt"})
    _expect_blocked(approval_packet=mutated_pkt)
    # Re-mutated decision / approver / timestamp / evidence refs / unresolved blockers.
    d_bad = list(packet.decisions)
    d_bad[1] = d_bad[1].model_copy(update={"approver": "eve"})
    _expect_blocked(approval_packet=packet.model_copy(update={"decisions": d_bad}))
    _expect_blocked(approval_packet=packet.model_copy(update={"unresolved_blockers": ["open"]}))
    _expect_blocked(approval_packet=packet.model_copy(update={"target_frozen": False}))

    # 2. Wrong image digest bound to packet.
    wrong_img_pkt = packet.model_copy(
        update={"approved_image_digest": "rocker/r-ver@sha256:" + ("f" * 64)}
    )
    wrong_img_approval = approval.model_copy(
        update={"approval_packet_sha256": hash_scientific_approval_packet(wrong_img_pkt)}
    )
    _expect_blocked(approval_packet=wrong_img_pkt, approval=wrong_img_approval)

    # 3. Missing snapshot, stale snapshot for different manifest, altered manifest.
    _expect_blocked(input_snapshot=None)
    _expect_blocked(input_snapshot=snapshot.model_copy(update={"manifest_sha256": "9" * 64}))
    _expect_blocked(
        manifest=manifest.model_copy(update={"memory_limit_mb": 2048}),
    )

    # 4. Derived dataset with missing / corrupted / wrong-hash comparison report.
    derived_bytes = b"id,diagnosis,f1\n1,M,10.0\n"
    derived_sha, ev = _write_derived_comparison_bundle(
        run_dir, canonical_sha=ds_sha, derived_bytes=derived_bytes
    )
    d_manifest = manifest.model_copy(update={"execution_dataset_sha256": derived_sha})
    d_m_sha = hash_execution_manifest(d_manifest)
    d_snap = prepare_execution_input_snapshot(
        run_dir,
        manifest=d_manifest,
        source_script_path=run_dir / "workspace" / "repo" / "run.R",
        source_dataset_path=run_dir / "workspace" / "data" / "derived.csv",
        expected_dataset_sha256=derived_sha,
        snapshot_id="snap-derived-bad",
    )
    # Missing structured comparison report.
    d_pkt_missing = packet.model_copy(
        update={
            "execution_dataset_sha256": derived_sha,
            "manifest_sha256": d_m_sha,
            "dataset_transformation_note": "Added header.",
            "dataset_comparison_evidence": None,
        }
    )
    _expect_blocked(
        manifest=d_manifest,
        manifest_sha256=d_m_sha,
        input_snapshot=d_snap,
        expected_dataset_sha256=derived_sha,
        approval_packet=d_pkt_missing,
        approval=approval.model_copy(
            update={
                "manifest_sha256": d_m_sha,
                "approval_packet_sha256": hash_scientific_approval_packet(d_pkt_missing),
            }
        ),
    )
    # Corrupt report bytes on disk.
    d_pkt_corrupt = packet.model_copy(
        update={
            "execution_dataset_sha256": derived_sha,
            "manifest_sha256": d_m_sha,
            "dataset_transformation_note": "Added header.",
            "dataset_comparison_evidence": ev,
        }
    )
    cmp_path = run_dir / ev.comparison_report_rel_path
    cmp_path.write_text("{corrupt json", encoding="utf-8")
    _expect_blocked(
        manifest=d_manifest,
        manifest_sha256=d_m_sha,
        input_snapshot=d_snap,
        expected_dataset_sha256=derived_sha,
        approval_packet=d_pkt_corrupt,
        approval=approval.model_copy(
            update={
                "manifest_sha256": d_m_sha,
                "approval_packet_sha256": hash_scientific_approval_packet(d_pkt_corrupt),
            }
        ),
    )
    # Incorrect canonical source SHA inside comparison report.
    _, bad_src_ev = _write_derived_comparison_bundle(
        run_dir,
        canonical_sha=ds_sha,
        derived_bytes=derived_bytes,
        report_override={"reference_sha256": "5" * 64},
    )
    d_pkt_bad_src = d_pkt_corrupt.model_copy(update={"dataset_comparison_evidence": bad_src_ev})
    _expect_blocked(
        manifest=d_manifest,
        manifest_sha256=d_m_sha,
        input_snapshot=d_snap,
        expected_dataset_sha256=derived_sha,
        approval_packet=d_pkt_bad_src,
        approval=approval.model_copy(
            update={
                "manifest_sha256": d_m_sha,
                "approval_packet_sha256": hash_scientific_approval_packet(d_pkt_bad_src),
            }
        ),
    )

    # 5. Tampered snapshot file & symlink substitution rejected.
    snap_data = run_dir / snapshot.dataset_rel_path
    os.chmod(snap_data.parent, 0o700)
    os.chmod(snap_data, 0o600)
    snap_data.write_text("1,M,999.0\n", encoding="utf-8")
    _expect_blocked()
    snap_data.unlink()
    snap_data.symlink_to(run_dir / "workspace" / "data" / "wdbc.data")
    _expect_blocked()

    # Docker runner MUST never have been invoked in any adversarial scenario.
    assert called == []


def test_snapshot_overwrite_refused_and_verified_execution_mounts_snapshot(tmp_path: Path) -> None:
    run_dir, manifest, approval, packet, snapshot, manifest_sha, ds_sha = _setup_run(tmp_path)
    # Overwriting existing snapshot directory is refused.
    with pytest.raises(FileExistsError, match="already exists"):
        prepare_execution_input_snapshot(
            run_dir,
            manifest=manifest,
            source_script_path=run_dir / "workspace" / "repo" / "run.R",
            source_dataset_path=run_dir / "workspace" / "data" / "wdbc.data",
            expected_dataset_sha256=ds_sha,
            snapshot_id=snapshot.snapshot_id,
        )

    # Mutating ORIGINAL source after snapshot does NOT alter snapshot bytes!
    (run_dir / "workspace" / "repo" / "run.R").write_text("cat('MUTATED')\n", encoding="utf-8")

    recorded_cmds: list[list[str]] = []

    def ok_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        recorded_cmds.append(cmd)
        (run_dir / "artifacts" / "preds.csv").write_text("id,p_pred\n1,0.9\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=ok_runner
    )
    result = backend.execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=manifest_sha,
        approval_packet=packet,
        input_snapshot=snapshot,
        expected_dataset_sha256=ds_sha,
    )
    assert result.status == "succeeded"
    cmd_str = " ".join(recorded_cmds[0])
    assert f"snapshots/{snapshot.snapshot_id}/script/run.R" in cmd_str
    assert f"snapshots/{snapshot.snapshot_id}/data/wdbc.data" in cmd_str
    assert ":ro" in cmd_str
