"""Provenance ledger, independent evaluation, and final report contracts.

Adapted from AMD-AGI/Repo2Reproduce (commit 6b767860b6fec56398142dea9458b6548294b2c8),
``repo2reproduce/schemas.py``.
Copyright 2026 Advanced Micro Devices, Inc.
Licensed under the Apache License, Version 2.0.

Modifications:
- Added ``ProvenanceEntry`` and ``ProvenanceLedger`` for end-to-end SHA-256 artifact tracking.
- Added ``IndependentEvaluation`` so metric verdicts are computed deterministically rather
  than trusted from an LLM or runner self-report.
- Added explicit ``run_kind``, ``is_synthetic``, and disclaimer text in ``FinalReport``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scientist_bot.core.security import validate_relative_path

from .common import RunKind, SHA256Str
from .evidence import PaperEvidence

ReportVerdict = Literal["match", "miss", "run_incomplete", "needs_review"]


class ProvenanceEntry(BaseModel):
    """SHA-256 integrity record for a single run input or output artifact."""

    model_config = ConfigDict(extra="forbid")

    path: str
    role: Literal[
        "input_dataset",
        "paper_source",
        "target_contract",
        "configuration_audit",
        "dataset_license_audit",
        "experiment_script",
        "execution_manifest",
        "approval_record",
        "execution_result",
        "execution_log",
        "output_artifact",
        "evaluation",
        "report",
    ]
    sha256: SHA256Str
    size_bytes: int = Field(..., ge=0)
    producer: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_entry_path(self) -> ProvenanceEntry:
        self.path = validate_relative_path(self.path, "provenance.path")
        return self


class ProvenanceLedger(BaseModel):
    """Complete artifact provenance inventory for a single run."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    run_id: str = Field(..., min_length=1)
    run_kind: RunKind
    is_synthetic: bool
    python_version: str = Field(..., min_length=1)
    platform: str = Field(..., min_length=1)
    created_at_utc: str = Field(..., min_length=1)
    entries: list[ProvenanceEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_paths(self) -> ProvenanceLedger:
        paths = [entry.path for entry in self.entries]
        if len(paths) != len(set(paths)):
            raise ValueError("provenance ledger paths must be unique")
        return self


class ReportResultLocation(BaseModel):
    """Location of the evaluated target result in the paper or synthetic spec."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(..., min_length=1)
    table_or_figure: str | None = None
    row: str | None = None
    column: str | None = None
    cell: str | None = None


class BaselineComparison(BaseModel):
    """Optional baseline comparison attached to a reproduction verdict."""

    model_config = ConfigDict(extra="forbid")

    applicable: bool
    method: str | None = None
    value: str | None = None
    metric_direction: Literal[
        "higher_is_better",
        "lower_is_better",
        "not_applicable",
        "unknown",
    ] = "not_applicable"
    paper_evidence: PaperEvidence | None = None
    applicability_explanation: str = Field(..., min_length=1)


class MetricComparison(BaseModel):
    """Deterministic comparison between target value and independently computed metric."""

    model_config = ConfigDict(extra="forbid")

    comparable: bool
    calculation: str = Field(..., min_length=1)
    absolute_error: float | None = Field(default=None, ge=0.0)
    relative_error_percent: float | None = Field(default=None, ge=0.0)
    tolerance: float | None = Field(default=None, ge=0.0)
    verdict: ReportVerdict
    explanation: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_verdict(self) -> MetricComparison:
        if self.verdict in {"match", "miss"} and not self.comparable:
            raise ValueError("match/miss verdict requires comparable values")
        return self


class IndependentEvaluation(BaseModel):
    """Machine-checkable result of independent metric recomputation."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    run_id: str = Field(..., min_length=1)
    evaluator_name: str = Field(..., min_length=1)
    metric_name: str = Field(..., min_length=1)
    target_value: float | None = None
    runner_reported_value: float | None = None
    independently_computed_value: float | None = None
    additional_metrics: dict[str, float] = Field(default_factory=dict)
    runner_matches_independent: bool | None = None
    input_sha256: SHA256Str | None = None
    predictions_sha256: SHA256Str | None = None
    comparison: MetricComparison
    evaluated_at_utc: str = Field(..., min_length=1)


class AssumptionRecord(BaseModel):
    """Explicit fallback or modeling assumption recorded during a run."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    category: Literal["config", "environment", "evaluation", "synthetic_design"]
    setting: str = Field(..., min_length=1)
    value_used: str | None = None
    paper_status: Literal["not_specified", "ambiguous", "not_applicable"]
    source_type: Literal[
        "code_default",
        "experiment_config",
        "readme",
        "environment",
        "synthetic_spec",
        "other",
    ]
    source_path: str | None = None
    audit_item_ids: list[str] = Field(default_factory=list)
    rationale: str = Field(..., min_length=1)
    impact: str = Field(..., min_length=1)


class ReportArtifactReferences(BaseModel):
    """Run-root-relative paths to authoritative evidence files."""

    model_config = ConfigDict(extra="forbid")

    target_contract: str = "target.json"
    configuration_audit: str = "configuration_audit.json"
    dataset_license_audit: str = "dataset_license_audit.json"
    execution_manifest: str = "execution_manifest.json"
    approval_record: str = "approval_record.json"
    execution_result: str = "execution_result.json"
    execution_log: str
    metric_artifact: str
    independent_evaluation: str = "independent_evaluation.json"
    provenance_ledger: str = "provenance.json"
    script_sha256: SHA256Str


class FinalReport(BaseModel):
    """Transparent, machine-readable final report for a Scientist Bot run."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    run_id: str = Field(..., min_length=1)
    run_kind: RunKind
    is_synthetic: bool
    disclaimer: str = Field(..., min_length=1)
    selected_experiment: str = Field(..., min_length=1)
    metric_name: str = Field(..., min_length=1)
    paper_target_value: str = Field(..., min_length=1)
    achieved_value: str | None = None
    independently_computed_value: str | None = None
    execution_status: Literal["succeeded", "failed", "timed_out", "blocked"]
    result_location: ReportResultLocation
    comparison: MetricComparison
    baseline: BaselineComparison
    assumptions: list[AssumptionRecord] = Field(default_factory=list)
    artifacts: ReportArtifactReferences
    generated_at_utc: str = Field(..., min_length=1)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_synthetic_disclosure(self) -> FinalReport:
        if self.run_kind == "synthetic_demo" and not self.is_synthetic:
            raise ValueError("synthetic_demo final report must set is_synthetic=True")
        if self.is_synthetic and "synthetic" not in self.disclaimer.lower():
            raise ValueError("synthetic final report disclaimer must explicitly state 'synthetic'")
        return self
