"""Mocked regression suite for DockerIsolatedBackend authorization & binding gates."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scientist_bot.adapters.docker_backend import DockerExecutionPolicy, DockerIsolatedBackend
from scientist_bot.core.hashing import sha256_bytes, sha256_file
from scientist_bot.schemas.evidence import CodeEvidence
from scientist_bot.schemas.execution import (
    ApprovalRecord,
    ExecutionManifest,
    MetricExtractor,
    ResolvedInput,
    ScientificApprovalDecision,
    ScientificApprovalPacket,
    hash_execution_manifest,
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


def _setup_run(
    tmp_path: Path,
) -> tuple[Path, ExecutionManifest, ApprovalRecord, ScientificApprovalPacket, str, str]:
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
    approval = ApprovalRecord(
        run_id="run_1",
        run_kind="real_reproduction",
        approved=True,
        approved_by="alice",
        approval_mode="human",
        approved_at_utc="2026-12-31T10:00:00+00:00",
        manifest_sha256=manifest_sha,
        rationale="Explicit test human attestation.",
    )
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
    return run_dir, manifest, approval, packet, manifest_sha, ds_sha


def test_case_a_approval_packet_defaults_pending_and_has_pmc_ref() -> None:
    pkt = build_pending_case_a_approval_packet()
    assert pkt.target_frozen is False
    assert pkt.all_approved() is False
    assert pkt.unresolved_blockers
    assert all(d.status == "pending" for d in pkt.decisions)
    assert "attestation" in pkt.attestation_notice.lower()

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


def test_all_approved_rejects_unfrozen_target_and_unresolved_blockers(tmp_path: Path) -> None:
    _, _, _, pkt, _, _ = _setup_run(tmp_path)
    assert pkt.all_approved() is True
    assert pkt.model_copy(update={"target_frozen": False}).all_approved() is False
    assert pkt.model_copy(update={"unresolved_blockers": ["still open"]}).all_approved() is False


def test_approval_decision_validation_rejects_unsigned_approval() -> None:
    with pytest.raises(ValueError, match="requires approver"):
        ScientificApprovalDecision(
            decision_id="paper_reproduction_scope",
            title="Scope",
            status="approved",
            approver=None,
            decided_at_utc="2026-12-31T10:00:00+00:00",
        )
    with pytest.raises(ValueError, match="requires decided_at_utc"):
        ScientificApprovalDecision(
            decision_id="paper_reproduction_scope",
            title="Scope",
            status="rejected",
            approver="bob",
            decided_at_utc=None,
        )


def test_docker_policy_rejects_floating_tags_root_and_excess_limits() -> None:
    with pytest.raises(ValueError, match="@sha256"):
        DockerExecutionPolicy(image_digest="rocker/r-ver:4.5.0").validate()
    with pytest.raises(ValueError, match="@sha256"):
        DockerExecutionPolicy(image_digest="rocker/r-ver:latest").validate()
    with pytest.raises(ValueError, match="non-root"):
        DockerExecutionPolicy(image_digest=_VALID_DIGEST, user="0:0").validate()
    with pytest.raises(ValueError, match="Unsupported Docker platform"):
        DockerExecutionPolicy(image_digest=_VALID_DIGEST, platform="linux/s390x").validate()
    with pytest.raises(ValueError, match="cpus"):
        DockerExecutionPolicy(image_digest=_VALID_DIGEST, cpus=16.0).validate()
    with pytest.raises(ValueError, match="memory_mb"):
        DockerExecutionPolicy(image_digest=_VALID_DIGEST, memory_mb=32768).validate()


def test_docker_backend_blocks_every_binding_and_tampering_violation(tmp_path: Path) -> None:
    run_dir, manifest, approval, packet, manifest_sha, ds_sha = _setup_run(tmp_path)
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
            "dataset_rel_path": "workspace/data/wdbc.data",
            "expected_dataset_sha256": ds_sha,
        }
        kwargs.update(overrides)
        m = kwargs.pop("manifest", manifest)
        a = kwargs.pop("approval", approval)
        with pytest.raises((PermissionError, ValueError, FileNotFoundError)):
            backend.execute(run_dir, m, a, **kwargs)  # type: ignore[arg-type]

    # 1. Approval status / stale or forged manifest hash / cross-run reuse.
    _expect_blocked(approval=approval.model_copy(update={"approved": False}))
    _expect_blocked(manifest_sha256="f" * 64)
    _expect_blocked(approval=approval.model_copy(update={"manifest_sha256": "f" * 64}))
    _expect_blocked(approval=approval.model_copy(update={"run_id": "different_run"}))
    _expect_blocked(approval=approval.model_copy(update={"run_kind": "benchmark_case"}))

    # 2. Target unfrozen, unresolved blockers, incomplete 2/3 decisions, missing packet.
    _expect_blocked(approval_packet=None)
    _expect_blocked(approval_packet=packet.model_copy(update={"target_frozen": False}))
    _expect_blocked(approval_packet=packet.model_copy(update={"unresolved_blockers": ["open"]}))
    decs_partial = list(packet.decisions)
    decs_partial[2] = decs_partial[2].model_copy(update={"status": "pending"})
    _expect_blocked(approval_packet=packet.model_copy(update={"decisions": decs_partial}))

    # 3. Study DOI, paper hash, repo URL/commit, dataset DOI/hash mismatches.
    _expect_blocked(approval_packet=packet.model_copy(update={"study_doi": "10.9999/wrong"}))
    _expect_blocked(approval_packet=packet.model_copy(update={"paper_pdf_sha256": "7" * 64}))
    _expect_blocked(approval_packet=packet.model_copy(update={"repository_commit": "0" * 40}))
    _expect_blocked(approval_packet=packet.model_copy(update={"dataset_doi": "10.9999/wrong"}))
    _expect_blocked(approval_packet=packet.model_copy(update={"dataset_sha256": "6" * 64}))
    _expect_blocked(expected_dataset_sha256="8" * 64)
    _expect_blocked(dataset_rel_path=None)
    _expect_blocked(expected_dataset_sha256=None)

    # 4. Changed script, configuration, or resource limits after approval.
    _expect_blocked(manifest=manifest.model_copy(update={"script_sha256": "9" * 64}))
    _expect_blocked(
        manifest=manifest.model_copy(
            update={
                "scientific_configuration": [
                    ResolvedInput(audit_item_id="a1", name="seed", value="999", delivery="config")
                ]
            }
        )
    )
    _expect_blocked(manifest=manifest.model_copy(update={"memory_limit_mb": 2048}))
    _expect_blocked(manifest=manifest.model_copy(update={"timeout_seconds": 300}))
    _expect_blocked(manifest=manifest.model_copy(update={"network_enabled": True}))
    _expect_blocked(extra_docker_flags=["--privileged"])

    # 5. Derived execution dataset without transformation note + comparison evidence.
    derived_bytes = b"id,diagnosis,f1\n1,M,10.0\n"
    derived_path = run_dir / "workspace" / "data" / "derived.csv"
    derived_path.write_bytes(derived_bytes)
    derived_sha = sha256_bytes(derived_bytes)
    derived_manifest = manifest.model_copy(update={"execution_dataset_sha256": derived_sha})
    derived_m_sha = hash_execution_manifest(derived_manifest)
    derived_approval = approval.model_copy(update={"manifest_sha256": derived_m_sha})
    derived_pkt_no_note = packet.model_copy(
        update={
            "execution_dataset_sha256": derived_sha,
            "manifest_sha256": derived_m_sha,
            "dataset_transformation_note": None,
            "dataset_comparison_evidence": None,
        }
    )
    _expect_blocked(
        manifest=derived_manifest,
        approval=derived_approval,
        manifest_sha256=derived_m_sha,
        approval_packet=derived_pkt_no_note,
        dataset_rel_path="workspace/data/derived.csv",
        expected_dataset_sha256=derived_sha,
    )

    # Every single blocked attempt MUST leave Docker runner completely uninvoked.
    assert called == []


def test_docker_backend_mocked_success_derived_dataset_and_timeout(tmp_path: Path) -> None:
    run_dir, manifest, approval, packet, manifest_sha, ds_sha = _setup_run(tmp_path)
    recorded_cmds: list[list[str]] = []
    recorded_envs: list[object] = []

    def success_runner(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        recorded_cmds.append(cmd)
        recorded_envs.append(kwargs.get("env"))
        (run_dir / "artifacts" / "preds.csv").write_text("id,p_pred\n1,0.9\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=success_runner
    )
    result = backend.execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=manifest_sha,
        approval_packet=packet,
        dataset_rel_path="workspace/data/wdbc.data",
        expected_dataset_sha256=ds_sha,
    )
    assert result.status == "succeeded"
    assert result.manifest_sha256 == manifest_sha
    cmd = recorded_cmds[0]
    assert recorded_envs[0] == {}
    for flag in ("--rm", "--read-only", "--network", "none", "--cap-drop", "ALL", "65534:65534"):
        assert flag in cmd
    assert "no-new-privileges:true" in cmd
    assert _VALID_DIGEST in cmd
    assert not any("docker.sock" in tok for tok in cmd)

    # Derived dataset WITH documented transformation note + comparison evidence succeeds.
    derived_bytes = b"id,diagnosis,f1\n1,M,10.0\n"
    (run_dir / "workspace" / "data" / "derived.csv").write_bytes(derived_bytes)
    derived_sha = sha256_bytes(derived_bytes)
    derived_manifest = manifest.model_copy(update={"execution_dataset_sha256": derived_sha})
    derived_m_sha = hash_execution_manifest(derived_manifest)
    derived_approval = approval.model_copy(update={"manifest_sha256": derived_m_sha})
    derived_pkt = packet.model_copy(
        update={
            "execution_dataset_sha256": derived_sha,
            "manifest_sha256": derived_m_sha,
            "dataset_transformation_note": "Added header row for R read.csv compatibility.",
            "dataset_comparison_evidence": "0 cell mismatches across 569x32 substantive values.",
        }
    )
    d_result = backend.execute(
        run_dir,
        derived_manifest,
        derived_approval,
        manifest_sha256=derived_m_sha,
        approval_packet=derived_pkt,
        dataset_rel_path="workspace/data/derived.csv",
        expected_dataset_sha256=derived_sha,
    )
    assert d_result.status == "succeeded"

    # Timeout triggers rm -f cleanup.
    cleanup_cmds: list[list[str]] = []

    def timeout_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        cleanup_cmds.append(cmd)
        if cmd[1] == "run":
            raise subprocess.TimeoutExpired(cmd, timeout=1)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    t_backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=timeout_runner
    )
    t_result = t_backend.execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=manifest_sha,
        approval_packet=packet,
        dataset_rel_path="workspace/data/wdbc.data",
        expected_dataset_sha256=ds_sha,
    )
    assert t_result.status == "timed_out"
    assert any(c[:3] == ["docker", "rm", "-f"] for c in cleanup_cmds)
