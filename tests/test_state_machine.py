"""Tests for orchestrator state machine and execution approval gates."""

from __future__ import annotations

from pathlib import Path

import pytest

from scientist_bot.adapters.execution_backend import (
    AxonOSNvidiaBackendStub,
    LocalControlledBackend,
)
from scientist_bot.core import InvalidTransitionError, RunStateMachine, WorkflowState
from scientist_bot.core.hashing import sha256_bytes
from scientist_bot.schemas import (
    ApprovalRecord,
    CodeEvidence,
    ExecutionManifest,
    MetricExtractor,
    ResolvedInput,
)


def test_state_machine_disallows_skipping_approval() -> None:
    sm = RunStateMachine()
    sm.transition(WorkflowState.PAPER_INGESTED)
    sm.transition(WorkflowState.TARGET_FROZEN)
    sm.transition(WorkflowState.REPO_INSPECTED)
    sm.transition(WorkflowState.CONFIG_AUDITED)
    sm.transition(WorkflowState.DATASET_AUDITED)
    sm.transition(WorkflowState.PLAN_READY)
    with pytest.raises(InvalidTransitionError):
        sm.transition(WorkflowState.EXECUTING)


def test_state_machine_records_history() -> None:
    sm = RunStateMachine()
    sm.transition(WorkflowState.PAPER_INGESTED, reason="parsed")
    history = sm.to_history_dicts()
    assert len(history) == 1
    assert history[0]["from_state"] == "created"
    assert history[0]["to_state"] == "paper_ingested"
    assert history[0]["reason"] == "parsed"


def test_local_backend_rejects_mismatched_approval_hash(tmp_path: Path) -> None:
    script = tmp_path / "workspace" / "repo" / "run.py"
    script.parent.mkdir(parents=True)
    script.write_bytes(b"print('ok')\n")
    script_sha = sha256_bytes(script.read_bytes())

    manifest = ExecutionManifest(
        run_id="r1",
        run_kind="synthetic_demo",
        is_synthetic=True,
        status="ready",
        selected_experiment="exp",
        script_path="workspace/repo/run.py",
        script_sha256=script_sha,
        working_subdir="workspace/repo",
        timeout_seconds=10,
        expected_outputs=["artifacts/metrics.json"],
        target_sha256="a" * 64,
        audit_sha256="b" * 64,
        dataset_audit_sha256="c" * 64,
        repository_commit="abc123",
        entrypoint=CodeEvidence(path="run.py"),
        scientific_configuration=[
            ResolvedInput(audit_item_id="i1", name="seed", value="42", delivery="data")
        ],
        metric_name="rmse",
        metric_artifact="artifacts/metrics.json",
        paper_target_value="0.1",
        metric_extractor=MetricExtractor(
            source="artifacts/metrics.json", format="json", selector="rmse"
        ),
    )
    bad_approval = ApprovalRecord(
        run_id="r1",
        run_kind="synthetic_demo",
        approved=True,
        approved_by="tester",
        approval_mode="synthetic_auto_policy",
        approved_at_utc="2026-12-31T00:00:00+00:00",
        manifest_sha256="d" * 64,
        rationale="wrong hash",
    )

    with pytest.raises(PermissionError):
        LocalControlledBackend().execute(tmp_path, manifest, bad_approval, manifest_sha256="e" * 64)


def test_axonos_stub_refuses_automatic_gpu_launch(tmp_path: Path) -> None:
    manifest = ExecutionManifest(
        run_id="gpu-1",
        status="blocked",
        selected_experiment="exp",
        blocked_reason="not approved",
    )
    approval = ApprovalRecord(
        run_id="gpu-1",
        run_kind="real_reproduction",
        approved=False,
        approved_by="human",
        approval_mode="human",
        approved_at_utc="2026-12-31T00:00:00+00:00",
        manifest_sha256="a" * 64,
        rationale="awaiting review",
    )
    with pytest.raises(NotImplementedError):
        AxonOSNvidiaBackendStub().execute(tmp_path, manifest, approval, manifest_sha256="a" * 64)
