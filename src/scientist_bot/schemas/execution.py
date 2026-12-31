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

from scientist_bot.core.hashing import sha256_canonical_json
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
    approval_packet_sha256: SHA256Str | None = None
    rationale: str = Field(..., min_length=1)
    attestation_notice: str = (
        "Human attestation only; not a cryptographic digital signature or verified identity."
    )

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


class DatasetComparisonEvidence(BaseModel):
    """Typed, hash-bound evidence linking a canonical dataset to an execution dataset copy."""

    model_config = ConfigDict(extra="forbid")

    canonical_dataset_doi: str = Field(..., min_length=1)
    canonical_dataset_sha256: SHA256Str
    execution_dataset_sha256: SHA256Str
    comparison_report_schema_version: Literal[1] = 1
    comparison_report_rel_path: str = Field(..., min_length=1)
    comparison_report_sha256: SHA256Str
    reference_rows: int = Field(..., ge=0)
    candidate_rows: int = Field(..., ge=0)
    comparable_columns: int = Field(..., ge=0)
    row_mismatches: int = Field(..., ge=0)
    cell_mismatches: int = Field(..., ge=0)
    structural_differences: list[str] = Field(default_factory=list)
    identical_substantive_data: bool
    source_artifact_locator: str = Field(..., min_length=1)
    candidate_artifact_locator: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_consistency(self) -> DatasetComparisonEvidence:
        self.comparison_report_rel_path = validate_relative_path(
            self.comparison_report_rel_path, "comparison_report_rel_path"
        )
        if self.identical_substantive_data and (
            self.row_mismatches != 0
            or self.cell_mismatches != 0
            or self.reference_rows != self.candidate_rows
        ):
            raise ValueError(
                "identical_substantive_data=True is inconsistent with non-zero "
                "row/cell mismatches or differing row counts"
            )
        return self


class ScientificApprovalPacket(BaseModel):
    """Multi-decision human approval packet (defaults strictly to ``pending``).

    NOTE: Records human attestation names and timestamps only — NOT cryptographic
    digital signatures or independently authenticated identities. Hashes protect
    record integrity and detect accidental or unauthorized modifications.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    packet_id: str = Field(..., min_length=1)
    run_id: str | None = None
    run_kind: RunKind | None = None
    study_doi: str = Field(..., min_length=1)
    paper_pdf_sha256: SHA256Str
    repository_url: str = Field(..., min_length=1)
    repository_commit: str = Field(..., min_length=1)
    dataset_doi: str = Field(..., min_length=1)
    dataset_sha256: SHA256Str
    execution_dataset_sha256: SHA256Str | None = None
    dataset_transformation_note: str | None = None
    dataset_comparison_evidence: DatasetComparisonEvidence | None = None
    approved_image_digest: str | None = None
    additional_input_hashes: dict[str, SHA256Str] = Field(default_factory=dict)
    target_sha256: SHA256Str | None = None
    audit_sha256: SHA256Str | None = None
    dataset_audit_sha256: SHA256Str | None = None
    script_sha256: SHA256Str | None = None
    manifest_sha256: SHA256Str | None = None
    target_frozen: bool = False
    decisions: list[ScientificApprovalDecision] = Field(..., min_length=3, max_length=3)
    unresolved_blockers: list[str] = Field(default_factory=list)
    attestation_notice: str = (
        "Human attestation only; not a cryptographic digital signature or verified identity."
    )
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
        """Return True strictly when all 3 decisions are approved, target frozen, no blockers."""
        return (
            all(
                d.status == "approved"
                and bool(d.approver and d.approver.strip())
                and bool(d.decided_at_utc and d.decided_at_utc.strip())
                for d in self.decisions
            )
            and self.target_frozen is True
            and len(self.unresolved_blockers) == 0
        )

    def validate_execution_readiness(
        self,
        *,
        manifest: ExecutionManifest,
        computed_manifest_sha256: str,
        mounted_dataset_sha256: str | None = None,
        policy_image_digest: str | None = None,
    ) -> list[str]:
        """Compare immutable values across packet, manifest, canonical hash, and dataset bytes."""
        errors: list[str] = []
        for d in self.decisions:
            if d.status != "approved":
                errors.append(f"decision {d.decision_id!r} is {d.status!r} (must be 'approved')")
            elif not (d.approver and d.approver.strip()):
                errors.append(f"decision {d.decision_id!r} is missing approver")
            elif not (d.decided_at_utc and d.decided_at_utc.strip()):
                errors.append(f"decision {d.decision_id!r} is missing decided_at_utc")
        if not self.target_frozen:
            errors.append("approval packet target_frozen must be True")
        if self.unresolved_blockers:
            errors.append(
                f"approval packet still has {len(self.unresolved_blockers)} unresolved blocker(s)"
            )

        # Immutable run & artifact bindings (actual value comparisons, never booleans).
        if self.run_id != manifest.run_id:
            errors.append(
                f"packet run_id ({self.run_id!r}) != manifest.run_id ({manifest.run_id!r})"
            )
        if self.run_kind != manifest.run_kind:
            errors.append(
                f"packet run_kind ({self.run_kind!r}) != manifest.run_kind ({manifest.run_kind!r})"
            )
        if not manifest.study_doi or self.study_doi != manifest.study_doi:
            errors.append(
                f"packet study_doi ({self.study_doi!r}) != "
                f"manifest.study_doi ({manifest.study_doi!r})"
            )
        if not manifest.paper_pdf_sha256 or self.paper_pdf_sha256 != manifest.paper_pdf_sha256:
            errors.append("packet paper_pdf_sha256 does not match manifest.paper_pdf_sha256")
        if not manifest.repository_url or self.repository_url != manifest.repository_url:
            errors.append(
                f"packet repository_url ({self.repository_url!r}) != "
                f"manifest.repository_url ({manifest.repository_url!r})"
            )
        if not manifest.repository_commit or self.repository_commit != manifest.repository_commit:
            errors.append("packet repository_commit does not match manifest.repository_commit")
        if not manifest.dataset_doi or self.dataset_doi != manifest.dataset_doi:
            errors.append(
                f"packet dataset_doi ({self.dataset_doi!r}) != "
                f"manifest.dataset_doi ({manifest.dataset_doi!r})"
            )
        if not manifest.dataset_sha256 or self.dataset_sha256 != manifest.dataset_sha256:
            errors.append("packet dataset_sha256 does not match manifest.dataset_sha256")
        if not self.target_sha256 or self.target_sha256 != manifest.target_sha256:
            errors.append("packet target_sha256 does not match manifest.target_sha256")
        if not self.audit_sha256 or self.audit_sha256 != manifest.audit_sha256:
            errors.append("packet audit_sha256 does not match manifest.audit_sha256")
        if (
            not self.dataset_audit_sha256
            or self.dataset_audit_sha256 != manifest.dataset_audit_sha256
        ):
            errors.append(
                "packet dataset_audit_sha256 does not match manifest.dataset_audit_sha256"
            )
        if not self.script_sha256 or self.script_sha256 != manifest.script_sha256:
            errors.append("packet script_sha256 does not match manifest.script_sha256")
        if not self.manifest_sha256 or self.manifest_sha256 != computed_manifest_sha256:
            errors.append(
                "packet manifest_sha256 does not match canonical hash of ExecutionManifest"
            )

        approved_exec_ds = self.execution_dataset_sha256 or self.dataset_sha256
        manifest_exec_ds = manifest.execution_dataset_sha256 or manifest.dataset_sha256
        if manifest_exec_ds != approved_exec_ds:
            errors.append(
                "manifest execution dataset SHA-256 does not match approved "
                "execution dataset SHA-256"
            )
        if mounted_dataset_sha256 is None:
            errors.append("mounted dataset SHA-256 is required and cannot be omitted")
        elif mounted_dataset_sha256 != approved_exec_ds:
            errors.append("mounted dataset bytes SHA-256 does not match approved dataset SHA-256")

        if approved_exec_ds != self.dataset_sha256:
            if not (self.dataset_transformation_note and self.dataset_transformation_note.strip()):
                errors.append(
                    "derived execution dataset differs from canonical dataset_sha256 but "
                    "dataset_transformation_note is missing"
                )
            if self.dataset_comparison_evidence is None:
                errors.append(
                    "derived execution dataset differs from canonical dataset_sha256 but "
                    "structured dataset_comparison_evidence is missing"
                )
            else:
                ev = self.dataset_comparison_evidence
                if ev.canonical_dataset_doi != self.dataset_doi:
                    errors.append(
                        "dataset_comparison_evidence canonical_dataset_doi does not match "
                        "packet.dataset_doi"
                    )
                if ev.canonical_dataset_sha256 != self.dataset_sha256:
                    errors.append(
                        "dataset_comparison_evidence canonical_dataset_sha256 does not match "
                        "packet.dataset_sha256"
                    )
                if ev.execution_dataset_sha256 != approved_exec_ds:
                    errors.append(
                        "dataset_comparison_evidence execution_dataset_sha256 does not match "
                        "approved execution dataset SHA-256"
                    )
                if not ev.identical_substantive_data:
                    errors.append(
                        "dataset_comparison_evidence reports identical_substantive_data=False"
                    )
        if policy_image_digest is not None and (
            not self.approved_image_digest or self.approved_image_digest != policy_image_digest
        ):
            errors.append(
                f"packet approved_image_digest ({self.approved_image_digest!r}) does not match "
                f"pinned policy image digest ({policy_image_digest!r})"
            )
        if self.additional_input_hashes != manifest.additional_input_hashes:
            errors.append(
                "packet additional_input_hashes do not match manifest.additional_input_hashes"
            )
        return errors


def hash_scientific_approval_packet(packet: ScientificApprovalPacket) -> str:
    """Return canonical SHA-256 digest over all approval-relevant packet fields.

    Strict acyclic chain: ``ExecutionManifest`` -> ``manifest_sha256`` ->
    ``ScientificApprovalPacket`` -> ``approval_packet_sha256`` -> ``ApprovalRecord``.
    There is no self-referential packet-hash field inside the hashed bytes.
    """
    return sha256_canonical_json(packet.model_dump())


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
    study_doi: str | None = None
    paper_pdf_sha256: SHA256Str | None = None
    repository_url: str | None = None
    dataset_doi: str | None = None
    dataset_sha256: SHA256Str | None = None
    execution_dataset_sha256: SHA256Str | None = None
    dataset_transformation_note: str | None = None
    additional_input_hashes: dict[str, SHA256Str] = Field(default_factory=dict)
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


def hash_execution_manifest(manifest: ExecutionManifest) -> str:
    """Return the canonical SHA-256 digest of an ``ExecutionManifest``."""
    return sha256_canonical_json(manifest.model_dump())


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
    approval_packet_sha256: SHA256Str | None = None
    snapshot_id: str | None = None
    script_sha256: SHA256Str | None = None
    dataset_sha256: SHA256Str | None = None
    additional_input_hashes: dict[str, SHA256Str] = Field(default_factory=dict)
    image_digest: str | None = None
    comparison_report_sha256: SHA256Str | None = None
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
