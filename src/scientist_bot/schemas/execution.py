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

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scientist_bot.core.hashing import sha256_canonical_json
from scientist_bot.core.security import validate_relative_path, validate_run_root_path

from .common import RunKind, SHA256Str
from .evidence import CodeEvidence

_REGISTRY_DIGEST_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]*@sha256:[0-9a-f]{64}$")
_LOCAL_IMAGE_ID_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_R_NUMERIC_VERSION_RE = re.compile(r"^\d+(?:[.-]\d+)*$")

CASE_A_EXPECTED_CLOSURE_COUNT = 118
CASE_A_DIRECT_R_PACKAGES: tuple[str, ...] = (
    "broom",
    "forcats",
    "fs",
    "glmnet",
    "glue",
    "pROC",
    "patchwork",
    "rsample",
    "tidyverse",
    "yardstick",
)


def _compare_r_numeric_versions(actual: str, required: str) -> int:
    """Compare two numeric R version strings (`.` or `-` separators)."""
    a_clean = actual.strip()
    b_clean = required.strip()
    if not _R_NUMERIC_VERSION_RE.fullmatch(a_clean):
        raise ValueError(f"invalid numeric R version: {actual!r}")
    if not _R_NUMERIC_VERSION_RE.fullmatch(b_clean):
        raise ValueError(f"invalid numeric R version: {required!r}")
    a_parts = [int(x) for x in re.split(r"[.-]", a_clean)]
    b_parts = [int(x) for x in re.split(r"[.-]", b_clean)]
    max_len = max(len(a_parts), len(b_parts))
    a_parts.extend([0] * (max_len - len(a_parts)))
    b_parts.extend([0] * (max_len - len(b_parts)))
    return -1 if a_parts < b_parts else (1 if a_parts > b_parts else 0)


def classify_image_identity(value: str) -> Literal["registry_digest", "local_image_id"]:
    """Validate and classify an immutable OCI/Docker image reference.

    Accepts either:
    - ``<repository>@sha256:<64-hex>`` (registry content-addressed manifest digest), or
    - ``sha256:<64-hex>`` (local Docker content-addressed image ID — no registry push needed).

    Rejects mutable tags, bare repository names, short IDs, and uppercase/truncated hashes.
    """
    if _REGISTRY_DIGEST_RE.match(value):
        return "registry_digest"
    if _LOCAL_IMAGE_ID_RE.match(value):
        return "local_image_id"
    raise ValueError(
        "Image identity must be an immutable '<repo>@sha256:<64-hex>' digest or local "
        f"'sha256:<64-hex>' image ID; got {value!r}"
    )


def is_immutable_image_identity(value: str) -> bool:
    """Return True strictly for immutable registry digests or local 64-hex image IDs."""
    return bool(_REGISTRY_DIGEST_RE.match(value) or _LOCAL_IMAGE_ID_RE.match(value))


def _extract_sha256_digest(value: str) -> str:
    """Return the canonical ``sha256:<64-hex>`` component from an immutable image identity."""
    classify_image_identity(value)
    return value.split("@", 1)[1] if "@" in value else value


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
    base_image_reference: str | None = None
    base_image_digest: str | None = None
    runtime_image_reference: str | None = None
    runtime_image_identity: str | None = None
    runtime_build_manifest_sha256: SHA256Str | None = None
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
        if self.approved_image_digest is not None:
            if not is_immutable_image_identity(self.approved_image_digest):
                errors.append(
                    f"packet approved_image_digest ({self.approved_image_digest!r}) is not an "
                    "immutable registry digest or local sha256 image ID"
                )
            elif (
                self.base_image_digest
                and is_immutable_image_identity(self.base_image_digest)
                and _extract_sha256_digest(self.approved_image_digest)
                == _extract_sha256_digest(self.base_image_digest)
            ):
                errors.append(
                    "packet approved_image_digest must identify the FINAL runtime image, "
                    "not base_image_digest"
                )
        if self.runtime_image_identity is not None and (
            not self.approved_image_digest
            or self.approved_image_digest != self.runtime_image_identity
        ):
            errors.append(
                f"packet approved_image_digest ({self.approved_image_digest!r}) does not match "
                f"runtime_image_identity ({self.runtime_image_identity!r})"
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


class BuildAuthorizationManifest(BaseModel):
    """Proposed runtime build specification — strictly separate from research execution.

    Authorizing this manifest permits building a local container image ONLY; it never
    authorizes running an author script, research experiment, GPU/AxonOS job, or
    runtime network access.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    build_id: str = Field(..., min_length=1)
    runtime_id: str = Field(..., min_length=1)
    status: Literal["proposal_unbuilt", "ready_for_build_approval"] = "proposal_unbuilt"
    platform: Literal["linux/arm64", "linux/amd64"] = "linux/arm64"
    base_image_reference: str = Field(..., min_length=1)
    base_image_digest: str = Field(..., min_length=1)
    runtime_image_reference: str = Field(..., min_length=1)
    ubuntu_snapshot_id: str = Field(..., min_length=1)
    ubuntu_apt_manifest_path: str | None = None
    ubuntu_apt_manifest_sha256: SHA256Str
    ppm_snapshot_date: str = Field(..., min_length=1)
    ppm_source_canonical_sha256: SHA256Str
    ppm_binary_manifest_path: str | None = None
    ppm_binary_manifest_sha256: SHA256Str
    dockerfile_path: str = Field(..., min_length=1)
    dockerfile_sha256: SHA256Str
    dockerignore_path: str | None = None
    dockerignore_sha256: SHA256Str | None = None
    docker_build_context_files: dict[str, SHA256Str] = Field(default_factory=dict)
    build_script_path: str | None = None
    build_script_sha256: SHA256Str | None = None
    permitted_build_network_sources: list[str] = Field(..., min_length=1)
    network_enforcement_mode: Literal["declaration_only_not_enforced", "prefetch_offline_build"] = (
        "declaration_only_not_enforced"
    )
    explicitly_excluded: list[str] = Field(..., min_length=1)
    required_build_time_checks: list[str] = Field(..., min_length=1)
    copies_author_script_into_image: Literal[False] = False
    copies_dataset_into_image: Literal[False] = False
    requires_paid_registry_or_credentials: Literal[False] = False

    @model_validator(mode="after")
    def validate_build_manifest(self) -> BuildAuthorizationManifest:
        classify_image_identity(self.base_image_digest)
        self.dockerfile_path = validate_relative_path(self.dockerfile_path, "dockerfile_path")
        if self.ubuntu_apt_manifest_path is not None:
            self.ubuntu_apt_manifest_path = validate_relative_path(
                self.ubuntu_apt_manifest_path, "ubuntu_apt_manifest_path"
            )
        if self.ppm_binary_manifest_path is not None:
            self.ppm_binary_manifest_path = validate_relative_path(
                self.ppm_binary_manifest_path, "ppm_binary_manifest_path"
            )
        if bool(self.dockerignore_path) != bool(self.dockerignore_sha256):
            raise ValueError(
                "dockerignore_path and dockerignore_sha256 must either both be set or both be None"
            )
        if self.dockerignore_path is not None:
            self.dockerignore_path = validate_relative_path(
                self.dockerignore_path, "dockerignore_path"
            )
        normalized_ctx: dict[str, str] = {}
        for rel_p, digest in self.docker_build_context_files.items():
            normalized_ctx[validate_relative_path(rel_p, "docker_build_context_files key")] = digest
        self.docker_build_context_files = dict(sorted(normalized_ctx.items()))
        if self.build_script_path is not None:
            self.build_script_path = validate_relative_path(
                self.build_script_path, "build_script_path"
            )
        if bool(self.build_script_path) != bool(self.build_script_sha256):
            raise ValueError(
                "build_script_path and build_script_sha256 must either both be set or both be None"
            )
        return self


def hash_build_manifest(manifest: BuildAuthorizationManifest) -> str:
    """Return canonical SHA-256 digest of a ``BuildAuthorizationManifest``."""
    return sha256_canonical_json(manifest.model_dump())


class BuildAuthorizationRecord(BaseModel):
    """Explicit human authorization strictly scoped to building a container image.

    Hard type-level locks prevent build approval from ever implying authorization for
    research execution, experiment network access, GPU/AxonOS usage, or paid services.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    build_id: str = Field(..., min_length=1)
    status: DecisionStatus = "pending"
    build_manifest_sha256: SHA256Str
    approver: str | None = None
    decided_at_utc: str | None = None
    authorizes_research_execution: Literal[False] = False
    authorizes_experiment_network: Literal[False] = False
    authorizes_gpu_or_axonos: Literal[False] = False
    authorizes_paid_services: Literal[False] = False
    notes: str = ""
    attestation_notice: str = (
        "Human attestation only; not a cryptographic digital signature or verified identity."
    )

    @model_validator(mode="after")
    def validate_decision_fields(self) -> BuildAuthorizationRecord:
        if self.status in {"approved", "rejected"}:
            if not self.approver or not self.approver.strip():
                raise ValueError(
                    f"build authorization with status {self.status!r} requires approver"
                )
            if not self.decided_at_utc or not self.decided_at_utc.strip():
                raise ValueError(
                    f"build authorization with status {self.status!r} requires decided_at_utc"
                )
        return self

    def validate_build_readiness(self, manifest: BuildAuthorizationManifest) -> list[str]:
        """Verify build authorization matches an approved, ready build manifest."""
        errors: list[str] = []
        if manifest.status != "ready_for_build_approval":
            errors.append(
                f"build manifest status is {manifest.status!r} (must be 'ready_for_build_approval')"
            )
        if self.status != "approved":
            errors.append(f"build authorization status is {self.status!r} (must be 'approved')")
        if not (self.approver and self.approver.strip()):
            errors.append("build authorization is missing approver")
        if not (self.decided_at_utc and self.decided_at_utc.strip()):
            errors.append("build authorization is missing decided_at_utc")
        if self.build_id != manifest.build_id:
            errors.append(
                f"build authorization build_id ({self.build_id!r}) != "
                f"manifest.build_id ({manifest.build_id!r})"
            )
        computed = hash_build_manifest(manifest)
        if self.build_manifest_sha256 != computed:
            errors.append(
                "build authorization build_manifest_sha256 does not match canonical hash of "
                "BuildAuthorizationManifest"
            )
        return errors


class RuntimeBuildRecord(BaseModel):
    """Post-build identity record linking a build manifest to its final local runtime image."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    build_id: str = Field(..., min_length=1)
    build_manifest_sha256: SHA256Str
    base_image_digest: str = Field(..., min_length=1)
    runtime_image_reference: str = Field(..., min_length=1)
    runtime_image_identity: str = Field(..., min_length=1)
    built_at_utc: str = Field(..., min_length=1)
    matrix_version_verified: str | None = None
    session_info_sha256: SHA256Str | None = None
    installed_packages_sha256: SHA256Str | None = None
    direct_packages_loaded: list[str] = Field(default_factory=list)
    installed_closure_verified: bool = False
    installed_closure_report_sha256: SHA256Str | None = None
    package_comparison_summary: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_distinct_identities(self) -> RuntimeBuildRecord:
        classify_image_identity(self.base_image_digest)
        classify_image_identity(self.runtime_image_identity)
        if _extract_sha256_digest(self.runtime_image_identity) == _extract_sha256_digest(
            self.base_image_digest
        ):
            raise ValueError(
                "runtime_image_identity must differ from base_image_digest "
                "(final built runtime image cannot reuse the upstream base digest)"
            )
        return self

    def validate_against_build(
        self,
        *,
        manifest: BuildAuthorizationManifest,
        auth_record: BuildAuthorizationRecord,
        required_direct_packages: tuple[str, ...] = CASE_A_DIRECT_R_PACKAGES,
    ) -> list[str]:
        """Validate post-build evidence against the approved build manifest and record.

        The 118-package closure requirement (``CASE_A_EXPECTED_CLOSURE_COUNT``) is
        immutable and cannot be overridden by callers.
        """
        errors = list(auth_record.validate_build_readiness(manifest))
        computed_manifest_sha = hash_build_manifest(manifest)

        if self.build_id != manifest.build_id:
            errors.append(
                f"runtime build record build_id ({self.build_id!r}) != "
                f"manifest.build_id ({manifest.build_id!r})"
            )
        if self.build_manifest_sha256 != computed_manifest_sha:
            errors.append(
                "runtime build record build_manifest_sha256 does not match canonical hash "
                "of BuildAuthorizationManifest"
            )
        if self.runtime_image_reference != manifest.runtime_image_reference:
            errors.append(
                f"runtime_image_reference ({self.runtime_image_reference!r}) != "
                f"manifest.runtime_image_reference ({manifest.runtime_image_reference!r})"
            )
        if _extract_sha256_digest(self.base_image_digest) != _extract_sha256_digest(
            manifest.base_image_digest
        ):
            errors.append(
                "runtime build record base_image_digest does not match manifest.base_image_digest"
            )
        if _extract_sha256_digest(self.runtime_image_identity) == _extract_sha256_digest(
            manifest.base_image_digest
        ):
            errors.append("runtime_image_identity must differ from manifest.base_image_digest")

        # Required post-build scientific & provenance checks
        if not self.matrix_version_verified or not self.matrix_version_verified.strip():
            errors.append("missing verified Matrix package version (requires >= 1.0-6)")
        else:
            try:
                if _compare_r_numeric_versions(self.matrix_version_verified, "1.0-6") < 0:
                    errors.append(
                        f"verified Matrix version {self.matrix_version_verified!r} is below 1.0-6"
                    )
            except ValueError as exc:
                errors.append(f"invalid matrix_version_verified: {exc}")

        if not self.session_info_sha256:
            errors.append("missing session_info_sha256 evidence")
        if not self.installed_packages_sha256:
            errors.append("missing installed_packages_sha256 evidence")

        loaded = set(self.direct_packages_loaded)
        missing_direct = sorted(set(required_direct_packages) - loaded)
        if missing_direct:
            errors.append(
                "not all required direct packages loaded: missing " + ", ".join(missing_direct)
            )

        if not self.installed_closure_verified:
            errors.append("installed_closure_verified must be True")
        if not self.installed_closure_report_sha256:
            errors.append("missing installed_closure_report_sha256 evidence")

        summary = self.package_comparison_summary
        if not summary:
            errors.append("missing package_comparison_summary for 118-package closure")
        else:
            required_counts = {
                "expected_total": CASE_A_EXPECTED_CLOSURE_COUNT,
                "exact_matches": CASE_A_EXPECTED_CLOSURE_COUNT,
                "missing": 0,
                "version_mismatches": 0,
                "unexpected": 0,
            }
            for key, expected_val in required_counts.items():
                actual_val = summary.get(key)
                if isinstance(actual_val, bool) or not isinstance(actual_val, int):
                    errors.append(
                        f"package comparison missing or non-integer {key!r} "
                        f"(expected {expected_val})"
                    )
                elif actual_val != expected_val:
                    errors.append(
                        f"package comparison reports {key}={actual_val} (expected {expected_val})"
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
