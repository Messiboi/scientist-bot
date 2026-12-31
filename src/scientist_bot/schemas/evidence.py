"""Paper evidence, repository evidence, and frozen target contracts.

Adapted from AMD-AGI/Repo2Reproduce (commit 6b767860b6fec56398142dea9458b6548294b2c8),
``repo2reproduce/schemas.py``.
Copyright 2026 Advanced Micro Devices, Inc.
Licensed under the Apache License, Version 2.0.

Modifications:
- Added explicit ``run_kind`` and ``is_synthetic`` labeling on ``TargetContract``.
- Added strict safe-path validation on ``CodeEvidence.path``.
- Removed Claude-specific and ROCm-specific fields.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scientist_bot.core.security import validate_relative_path

from .common import RunKind, ScientificCategory


class PaperEvidence(BaseModel):
    """Verbatim source evidence for a scientific setting or target claim."""

    model_config = ConfigDict(extra="forbid")

    quote: str = Field(..., min_length=8)
    locator: str = Field(..., min_length=1)
    source_sha256: str | None = None
    verified: bool = False


class CodeEvidence(BaseModel):
    """A concrete, safe relative repository location supporting an audit claim."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(..., min_length=1)
    locator: str | None = None
    snippet: str | None = None

    @model_validator(mode="after")
    def validate_path(self) -> CodeEvidence:
        self.path = validate_relative_path(self.path, "code_evidence.path")
        return self


class ScientificRequirement(BaseModel):
    """One paper- or protocol-stated requirement for the selected experiment."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    category: ScientificCategory
    name: str = Field(..., min_length=1)
    value: str = Field(..., min_length=1)
    critical: bool = True
    evidence: PaperEvidence


class TargetContract(BaseModel):
    """Frozen, evidence-grounded definition of the single result to evaluate."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    run_kind: RunKind = "real_reproduction"
    is_synthetic: bool = False
    status: Literal["ready", "blocked"]
    selected_experiment: str
    contribution: str
    result_location: str
    metric_name: str
    metric_value: str
    metric_units: str | None = None
    metric_definition: str
    metric_direction: Literal[
        "higher_is_better",
        "lower_is_better",
        "not_applicable",
        "unknown",
    ] = "lower_is_better"
    tolerance: float | None = Field(default=None, ge=0.0)
    aggregation: str
    selection_reason: str
    requirements: list[ScientificRequirement] = Field(default_factory=list)
    supporting_evidence: list[PaperEvidence] = Field(default_factory=list)
    alternatives_considered: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    blocked_reason: str | None = None

    @model_validator(mode="after")
    def validate_target(self) -> TargetContract:
        if self.run_kind == "synthetic_demo" and not self.is_synthetic:
            raise ValueError("synthetic_demo target contracts must set is_synthetic=True")
        if self.is_synthetic and self.run_kind == "real_reproduction":
            raise ValueError("real_reproduction target contracts cannot set is_synthetic=True")
        if self.status == "blocked":
            if not self.blocked_reason or not self.blocked_reason.strip():
                raise ValueError("blocked_reason is required when target status is 'blocked'")
            return self
        required_text = {
            "selected_experiment": self.selected_experiment,
            "contribution": self.contribution,
            "result_location": self.result_location,
            "metric_name": self.metric_name,
            "metric_value": self.metric_value,
            "metric_definition": self.metric_definition,
            "aggregation": self.aggregation,
            "selection_reason": self.selection_reason,
        }
        missing = [name for name, value in required_text.items() if not value.strip()]
        if missing:
            raise ValueError(f"ready target is missing required text fields: {', '.join(missing)}")
        if not self.requirements:
            raise ValueError("ready target requires at least one scientific requirement")
        ids = [item.id for item in self.requirements]
        if len(ids) != len(set(ids)):
            raise ValueError("target scientific requirement ids must be unique")
        return self
