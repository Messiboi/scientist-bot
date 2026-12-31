"""Approval, execution specification, manifest, and execution result contracts.

Adapted from AMD-AGI/Repo2Reproduce (commit 6b767860b6fec56398142dea9458b6548294b2c8),
``repo2reproduce/schemas.py``.
Copyright 2026 Advanced Micro Devices, Inc.
Licensed under the Apache License, Version 2.0.

Modifications:
- Removed mandatory Docker container paths (``/run/workspace``) and ROCm fields so
  local-first, Docker, and future AxonOS NVIDIA backends share one manifest schema.
- Added ``ApprovalRecord`` requiring explicit human approval for real executions.
- Added explicit ``run_kind``, ``is_synthetic``, ``backend``, and resource limit fields.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scientist_bot.core.security import validate_relative_path, validate_run_root_path

from .common import RunKind, SHA256Str
from .evidence import CodeEvidence


class ResolvedInput(BaseModel):
    """A resolved scientific input delivered to the experiment."""

    model_config = ConfigDict(extra="forbid")

    audit_item_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    value: str = Field(..., min_length=1)
    delivery: Literal["cli", "config", "environment", "data", "artifact", "hardcoded", "other"]
    rendered: str | None = None

    @model_validator(mode="after")
    def validate_delivery(self) -> ResolvedInput:
        if self.delivery == "cli" and not self.rendered:
            raise ValueError("CLI-delivered inputs require an exact rendered fragment")
        return self


class MetricExtractor(BaseModel):
    """Deterministic rule describing how to locate raw outputs for evaluation."""

    model_config = ConfigDict(extra="forbid")

    source: str
    format: Literal["json", "csv"]
    selector: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_source(self) -> MetricExtractor:
        self.source = validate_run_root_path(self.source, "metric_extractor.source", "artifacts")
        return self


class ApprovalRecord(BaseModel):
    """Auditable record of execution approval (mandatory human gate for real runs)."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(..., min_length=1)
    run_kind: RunKind
    approved: bool
    approved_by: str = Field(..., min_length=1)
    approval_mode: Literal["human", "synthetic_auto_policy"]
    approved_at_utc: str = Field(..., min_length=1)
    manifest_sha256: SHA256Str
    rationale: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_approval_policy(self) -> ApprovalRecord:
        if self.run_kind != "synthetic_demo" and self.approval_mode != "human":
            raise ValueError(
                "real_reproduction and benchmark_case executions require human approval"
            )
        return self


DecisionStatus = Literal["pending", "approved", "rejected", "needs_more_evidence"]


class ScientificApprovalDecision(BaseModel):
    """One explicit human approval decision inside a multi-gate approval packet."""

    model_config = ConfigDict(extra="forbid")

    decision_id: Literal[
        "paper_reproduction_scope",
        "primary_metric_and_tolerance",
        "controlled_execution_scope",
    ]
    title: str = Field(..., min_length=1)
    status: DecisionStatus = "pending"
    approver: str | None = None
    decided_at_utc: str | None = None
    evidence_references: list[str] = Field(default_factory=list)
    notes: str = ""

    @model_validator(mode="after")
    def validate_human_decision(self) -> ScientificApprovalDecision:
        if self.status in {"approved", "rejected"}:
            if not self.approver or not self.approver.strip():
                raise ValueError(
                    f"decision {self.decision_id!r} with status {self.status!r} requires approver"
                )
            if not self.decided_at_utc or not self.decided_at_utc.strip():
                raise ValueError(
                    f"decision {self.decision_id!r} with status {self.status!r} "
                    "requires decided_at_utc"
                )
        return self


class ScientificApprovalPacket(BaseModel):
    """Multi-decision human approval packet (defaults strictly to ``pending``)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    packet_id: str = Field(..., min_length=1)
    study_doi: str = Field(..., min_length=1)
    paper_pdf_sha256: SHA256Str
    repository_url: str = Field(..., min_length=1)
    repository_commit: str = Field(..., min_length=1)
    dataset_doi: str = Field(..., min_length=1)
    dataset_sha256: SHA256Str
    target_frozen: bool = False
    decisions: list[ScientificApprovalDecision] = Field(..., min_length=3, max_length=3)
    unresolved_blockers: list[str] = Field(default_factory=list)
    created_at_utc: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_unique_decisions(self) -> ScientificApprovalPacket:
        ids = [d.decision_id for d in self.decisions]
        expected = {
            "paper_reproduction_scope",
            "primary_metric_and_tolerance",
            "controlled_execution_scope",
        }
        if set(ids) != expected or len(ids) != 3:
            raise ValueError(
                "approval packet must contain exactly one decision for each of: "
                + ", ".join(sorted(expected))
            )
        return self

    def all_approved(self) -> bool:
        """Return True strictly when every required decision is explicitly human-approved."""
        return all(d.status == "approved" for d in self.decisions)


class ExecutionManifest(BaseModel):
    """Frozen, inspectable manifest describing a single experiment execution."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    run_id: str = Field(..., min_length=1)
    run_kind: RunKind = "real_reproduction"
    is_synthetic: bool = False
    status: Literal["ready", "blocked"]
    selected_experiment: str
    backend: Literal["local_controlled", "docker_isolated", "axonos_nvidia_stub"] = (
        "local_controlled"
    )
    script_path: str | None = None
    script_sha256: SHA256Str | None = None
    working_subdir: str | None = None
    timeout_seconds: int | None = Field(default=None, gt=0, le=604800)
    memory_limit_mb: int | None = Field(default=None, gt=0)
    network_enabled: bool = False
    gpu_required: bool = False
    expected_outputs: list[str] = Field(default_factory=list)
    target_sha256: SHA256Str | None = None
    audit_sha256: SHA256Str | None = None
    dataset_audit_sha256: SHA256Str | None = None
    repository_commit: str | None = None
    entrypoint: CodeEvidence | None = None
    scientific_configuration: list[ResolvedInput] = Field(default_factory=list)
    metric_name: str | None = None
    metric_artifact: str | None = None
    paper_target_value: str | None = None
    metric_extractor: MetricExtractor | None = None
    blocked_reason: str | None = None
    state_history: list[dict[str, str]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_manifest(self) -> ExecutionManifest:
        if not self.selected_experiment.strip():
            raise ValueError("selected_experiment cannot be empty")
        if self.run_kind == "synthetic_demo" and not self.is_synthetic:
            raise ValueError("synthetic_demo manifest must set is_synthetic=True")
        if self.is_synthetic and self.run_kind == "real_reproduction":
            raise ValueError("real_reproduction manifest cannot set is_synthetic=True")
        if self.status == "blocked":
            if not self.blocked_reason or not self.blocked_reason.strip():
                raise ValueError("blocked_reason is required when manifest status is 'blocked'")
            return self

        required = {
            "script_path": self.script_path,
            "script_sha256": self.script_sha256,
            "working_subdir": self.working_subdir,
            "timeout_seconds": self.timeout_seconds,
            "target_sha256": self.target_sha256,
            "audit_sha256": self.audit_sha256,
            "dataset_audit_sha256": self.dataset_audit_sha256,
            "repository_commit": self.repository_commit,
            "entrypoint": self.entrypoint,
            "metric_name": self.metric_name,
            "metric_artifact": self.metric_artifact,
            "paper_target_value": self.paper_target_value,
            "metric_extractor": self.metric_extractor,
        }
        missing = [name for name, value in required.items() if value is None or value == ""]
        if missing:
            raise ValueError(f"ready manifest is missing: {', '.join(missing)}")

        assert self.script_path is not None
        assert self.working_subdir is not None
        assert self.metric_artifact is not None

        self.script_path = validate_run_root_path(self.script_path, "script_path", "workspace")
        self.working_subdir = validate_relative_path(self.working_subdir, "working_subdir")
        if self.working_subdir.split("/")[0] != "workspace":
            raise ValueError("working_subdir must be rooted under workspace")
        if not self.expected_outputs:
            raise ValueError("ready manifest requires at least one expected_outputs entry")
        self.expected_outputs = [
            validate_run_root_path(item, "expected_outputs item", "artifacts")
            for item in self.expected_outputs
        ]
        self.metric_artifact = validate_run_root_path(
            self.metric_artifact, "metric_artifact", "artifacts"
        )
        if not self.scientific_configuration:
            raise ValueError("ready manifest requires scientific_configuration entries")
        return self


class ExecutionResult(BaseModel):
    """Durable execution output emitted by an execution backend."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    status: Literal["succeeded", "failed", "timed_out", "blocked"]
    backend: str = Field(..., min_length=1)
    command: list[str]
    exit_code: int | None
    timed_out: bool
    duration_seconds: float = Field(..., ge=0.0)
    log_path: str
    expected_outputs: list[str]
    missing_outputs: list[str]
    manifest_sha256: SHA256Str
    reported_metric: str | None = None
    metric_source: str | None = None
    error: str | None = None

    @model_validator(mode="after")
    def validate_paths(self) -> ExecutionResult:
        self.log_path = validate_run_root_path(self.log_path, "log_path", "logs")
        self.expected_outputs = [
            validate_run_root_path(item, "expected_outputs item", "artifacts")
            for item in self.expected_outputs
        ]
        self.missing_outputs = [
            validate_run_root_path(item, "missing_outputs item", "artifacts")
            for item in self.missing_outputs
        ]
        if self.metric_source is not None:
            self.metric_source = validate_run_root_path(
                self.metric_source, "metric_source", "artifacts"
            )
        return self
