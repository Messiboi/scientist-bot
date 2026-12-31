"""Mocked tests for DockerIsolatedBackend security gates and ScientificApprovalPacket."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scientist_bot.adapters.docker_backend import DockerExecutionPolicy, DockerIsolatedBackend
from scientist_bot.core.hashing import sha256_file
from scientist_bot.schemas.evidence import CodeEvidence
from scientist_bot.schemas.execution import (
    ApprovalRecord,
    ExecutionManifest,
    MetricExtractor,
    ResolvedInput,
    ScientificApprovalDecision,
    ScientificApprovalPacket,
)
from scientist_bot.workflows.approval import build_pending_case_a_approval_packet

_VALID_DIGEST = "rocker/r-ver@sha256:" + ("a" * 64)


def _approved_packet(sha: str = "b" * 64) -> ScientificApprovalPacket:
    return ScientificApprovalPacket(
        packet_id="pkt-test",
        study_doi="10.0000/test",
        paper_pdf_sha256=sha,
        repository_url="https://github.com/example/repo",
        repository_commit="c" * 40,
        dataset_doi="10.0000/data",
        dataset_sha256="d" * 64,
        target_frozen=True,
        decisions=[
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
        ],
        created_at_utc="2026-12-31T09:00:00+00:00",
    )


def _setup_run(tmp_path: Path) -> tuple[Path, ExecutionManifest, ApprovalRecord, str, str]:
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
    manifest_sha = "e" * 64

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
        repository_commit="4" * 40,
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
    approval = ApprovalRecord(
        run_id="run_1",
        run_kind="real_reproduction",
        approved=True,
        approved_by="alice",
        approval_mode="human",
        approved_at_utc="2026-12-31T10:00:00+00:00",
        manifest_sha256=manifest_sha,
        rationale="Explicit test approval.",
    )
    return run_dir, manifest, approval, manifest_sha, ds_sha


def test_case_a_approval_packet_defaults_strictly_to_pending() -> None:
    pkt = build_pending_case_a_approval_packet()
    assert pkt.target_frozen is False
    assert pkt.all_approved() is False
    assert all(d.status == "pending" for d in pkt.decisions)
    assert all(d.approver is None for d in pkt.decisions)

    file_pkt = ScientificApprovalPacket.model_validate(
        json.loads(Path("examples/case_a_approval_packet.json").read_text(encoding="utf-8"))
    )
    assert file_pkt.target_frozen is False
    assert file_pkt.all_approved() is False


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


def test_docker_backend_blocks_approval_bypass_and_tampered_hashes(tmp_path: Path) -> None:
    run_dir, manifest, approval, manifest_sha, ds_sha = _setup_run(tmp_path)
    called: list[list[str]] = []

    def fake_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        called.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=fake_runner
    )

    # Unapproved / mismatched manifest hash.
    with pytest.raises(PermissionError, match="missing or mismatched approval"):
        backend.execute(
            run_dir,
            manifest,
            approval.model_copy(update={"approved": False}),
            manifest_sha256=manifest_sha,
            approval_packet=_approved_packet(),
        )
    with pytest.raises(PermissionError, match="missing or mismatched approval"):
        backend.execute(
            run_dir,
            manifest,
            approval,
            manifest_sha256="f" * 64,
            approval_packet=_approved_packet(),
        )
    # Missing approval packet or partial approval (2/3).
    with pytest.raises(PermissionError, match="ScientificApprovalPacket"):
        backend.execute(run_dir, manifest, approval, manifest_sha256=manifest_sha)
    with pytest.raises(PermissionError, match="ScientificApprovalPacket"):
        backend.execute(
            run_dir,
            manifest,
            approval,
            manifest_sha256=manifest_sha,
            approval_packet=build_pending_case_a_approval_packet(),
        )
    # Arbitrary extra Docker flags forbidden.
    with pytest.raises(PermissionError, match="arbitrary user-supplied Docker flags"):
        backend.execute(
            run_dir,
            manifest,
            approval,
            manifest_sha256=manifest_sha,
            approval_packet=_approved_packet(),
            extra_docker_flags=["--privileged"],
        )
    # Network / GPU forbidden.
    with pytest.raises(PermissionError, match="network_enabled"):
        backend.execute(
            run_dir,
            manifest.model_copy(update={"network_enabled": True}),
            approval,
            manifest_sha256=manifest_sha,
            approval_packet=_approved_packet(),
        )
    # Exceeding memory cap.
    with pytest.raises(ValueError, match="memory_limit_mb"):
        backend.execute(
            run_dir,
            manifest.model_copy(update={"memory_limit_mb": 16384}),
            approval,
            manifest_sha256=manifest_sha,
            approval_packet=_approved_packet(),
        )
    # Tampered script hash and tampered dataset hash.
    with pytest.raises(ValueError, match="script SHA-256"):
        backend.execute(
            run_dir,
            manifest.model_copy(update={"script_sha256": "9" * 64}),
            approval,
            manifest_sha256=manifest_sha,
            approval_packet=_approved_packet(),
        )
    with pytest.raises(ValueError, match="dataset SHA-256"):
        backend.execute(
            run_dir,
            manifest,
            approval,
            manifest_sha256=manifest_sha,
            approval_packet=_approved_packet(),
            dataset_rel_path="workspace/data/wdbc.data",
            expected_dataset_sha256="8" * 64,
        )
    assert called == []
    assert ds_sha != "8" * 64


def test_docker_backend_mocked_hardened_command_and_timeout_cleanup(tmp_path: Path) -> None:
    run_dir, manifest, approval, manifest_sha, ds_sha = _setup_run(tmp_path)
    recorded_cmds: list[list[str]] = []
    recorded_envs: list[object] = []

    def success_runner(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        recorded_cmds.append(cmd)
        recorded_envs.append(kwargs.get("env"))
        (run_dir / "artifacts" / "preds.csv").write_text("id,p_pred\n1,0.9\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "done token=sk-secret1234567890", "")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=success_runner
    )
    result = backend.execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=manifest_sha,
        approval_packet=_approved_packet(),
        dataset_rel_path="workspace/data/wdbc.data",
        expected_dataset_sha256=ds_sha,
    )
    assert result.status == "succeeded"
    cmd = recorded_cmds[0]
    assert recorded_envs[0] == {}
    for flag in ("--rm", "--read-only", "--network", "none", "--cap-drop", "ALL", "65534:65534"):
        assert flag in cmd
    assert "no-new-privileges:true" in cmd
    assert _VALID_DIGEST in cmd
    assert not any("docker.sock" in tok for tok in cmd)
    assert any(tok.endswith(":ro") and "wdbc.data" in tok for tok in cmd)
    assert any(tok.endswith(":rw") and "/artifacts" in tok for tok in cmd)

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
        approval_packet=_approved_packet(),
    )
    assert t_result.status == "timed_out"
    assert any(c[:3] == ["docker", "rm", "-f"] for c in cleanup_cmds)

    # Missing Docker binary / image handled cleanly.
    def missing_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("docker binary not found")

    m_backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_VALID_DIGEST), runner=missing_runner
    )
    m_result = m_backend.execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=manifest_sha,
        approval_packet=_approved_packet(),
    )
    assert m_result.status == "failed"
    assert "unavailable" in (m_result.error or "").lower()

    # Flag-like entrypoint arg rejected.
    with pytest.raises(ValueError, match="flag-like argument"):
        backend.build_command(
            script_file=run_dir / "workspace" / "repo" / "run.R",
            work_dir=run_dir / "workspace" / "repo",
            artifacts_dir=run_dir / "artifacts",
            dataset_file=None,
            container_name="sb-safe",
            entrypoint_args=["--privileged"],
        )
