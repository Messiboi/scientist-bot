"""Configuration reconciliation and dataset/licence audit contracts.

Adapted from AMD-AGI/Repo2Reproduce (commit 6b767860b6fec56398142dea9458b6548294b2c8),
``repo2reproduce/schemas.py``.
Copyright 2026 Advanced Micro Devices, Inc.
Licensed under the Apache License, Version 2.0.

Modifications:
- Added ``DatasetLicenseAudit`` to enforce accessibility and licence auditing before execution.
- Added strict ``extra="forbid"`` and SHA-256 validation via ``SHA256Str``.
- Tightened repository relative-path checks through ``scientist_bot.core.security``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scientist_bot.core.security import validate_relative_path

from .common import ScientificCategory, SHA256Str
from .evidence import CodeEvidence, PaperEvidence

ScientificFinding = Literal[
    "match",
    "paper_preferred",
    "paper_missing",
    "paper_partially_implemented",
    "paper_not_implemented",
    "conflict_detected",
]


class ExecutionPathStep(BaseModel):
    """One traced step in the experiment code path."""

    model_config = ConfigDict(extra="forbid")

    order: int = Field(..., ge=1)
    role: str = Field(..., min_length=1)
    evidence: CodeEvidence
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)


class ScientificConfigurationItem(BaseModel):
    """One canonical scientific setting reconciled between paper and code."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    category: ScientificCategory
    name: str = Field(..., min_length=1)
    requirement_ids: list[str] = Field(default_factory=list)
    paper_value: str | None = None
    paper_evidence: PaperEvidence | None = None
    code_default: str | None = None
    code_experiment_value: str | None = None
    code_evidence: CodeEvidence | None = None
    consumed_by: CodeEvidence | None = None
    chosen_value: str | None = None
    finding: ScientificFinding
    notes: str = ""

    @model_validator(mode="after")
    def validate_finding(self) -> ScientificConfigurationItem:
        if self.paper_value is not None and self.paper_evidence is None:
            raise ValueError("paper_value requires verbatim paper_evidence")
        if self.finding in {"match", "paper_preferred"} and (
            self.paper_value is None or self.code_evidence is None or self.chosen_value is None
        ):
            raise ValueError(
                f"{self.finding} requires paper_value, code_evidence, and chosen_value"
            )
        if self.finding == "paper_missing":
            if self.paper_value is not None or self.code_evidence is None:
                raise ValueError("paper_missing requires code_evidence and no paper_value")
            if self.chosen_value is None:
                raise ValueError("paper_missing requires an explicit chosen_value fallback")
        if self.finding == "paper_partially_implemented" and (
            self.paper_value is None or self.code_evidence is None
        ):
            raise ValueError("paper_partially_implemented requires paper_value and code_evidence")
        if self.finding == "paper_not_implemented" and (
            self.paper_value is None or not self.requirement_ids
        ):
            raise ValueError(
                "paper_not_implemented requires paper_value and at least one requirement_id"
            )
        if self.finding == "conflict_detected" and (
            self.paper_value is None or self.code_evidence is None
        ):
            raise ValueError("conflict_detected requires paper_value and code_evidence")
        return self


class ConfigurationAudit(BaseModel):
    """Bidirectional reconciliation between frozen paper requirements and repository code."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    target_sha256: SHA256Str
    repository_path: str
    repository_commit: str = Field(..., min_length=1)
    experiment_kind: str = Field(..., min_length=1)
    entry_points: list[CodeEvidence] = Field(default_factory=list)
    execution_path: list[ExecutionPathStep] = Field(default_factory=list)
    configuration: list[ScientificConfigurationItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_audit_state(self) -> ConfigurationAudit:
        self.repository_path = validate_relative_path(self.repository_path, "repository_path")
        if not self.repository_commit.strip():
            raise ValueError("repository_commit cannot be empty")
        if not self.entry_points or not self.execution_path:
            raise ValueError("configuration audit requires entry_points and execution_path")
        if not self.configuration:
            raise ValueError("configuration audit requires at least one configuration item")
        ids = [item.id for item in self.configuration]
        if len(ids) != len(set(ids)):
            raise ValueError("configuration audit item ids must be unique")
        return self


class DatasetLicenseAudit(BaseModel):
    """Audit record describing dataset availability, licence terms, and restrictions."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    dataset_name: str = Field(..., min_length=1)
    source_type: Literal["synthetic_local", "public_url", "restricted", "local_user_provided"]
    license_spdx: str = Field(..., min_length=1)
    redistribution_allowed: bool
    commercial_use_allowed: bool | None = None
    requires_credentials: bool = False
    usage_restrictions: list[str] = Field(default_factory=list)
    dataset_sha256: SHA256Str | None = None
    dataset_path: str | None = None
    status: Literal["approved", "restricted_review_required", "blocked"]
    notes: str = ""

    @model_validator(mode="after")
    def validate_dataset_path(self) -> DatasetLicenseAudit:
        if self.dataset_path is not None:
            self.dataset_path = validate_relative_path(self.dataset_path, "dataset_path")
        if self.requires_credentials and self.status == "approved":
            raise ValueError(
                "datasets requiring credentials cannot be auto-approved without review"
            )
        return self
