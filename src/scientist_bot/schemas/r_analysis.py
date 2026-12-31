"""Typed contracts for static R analysis, R runtime specs, and dependency manifests."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .common import SHA256Str
from .repository import CodeSymbolRecord, EvidenceState, ExtractedSetting

RFindingSeverity = Literal["critical", "warning", "info"]


class RFunctionDef(BaseModel):
    """Statically identified R function definition."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    parameters: list[str] = Field(default_factory=list)
    line_start: int = Field(..., ge=1)
    line_end: int = Field(..., ge=1)
    locator: str = Field(..., min_length=1)
    evidence_state: EvidenceState = "declared"


class RAssignment(BaseModel):
    """Statically extracted R assignment (``<-``, ``=``, or ``<<-``)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    operator: str = Field(..., min_length=1)
    raw_value: str
    is_literal: bool
    line_number: int = Field(..., ge=1)
    locator: str = Field(..., min_length=1)
    evidence_state: EvidenceState = "declared"


class RFunctionCall(BaseModel):
    """Statically observed R function call site."""

    model_config = ConfigDict(extra="forbid")

    callee: str = Field(..., min_length=1)
    raw_args: str = ""
    line_number: int = Field(..., ge=1)
    locator: str = Field(..., min_length=1)


class RPackageRef(BaseModel):
    """Package declaration or namespace usage observed statically in R source."""

    model_config = ConfigDict(extra="forbid")

    package_name: str = Field(..., min_length=1)
    usage_kind: Literal["library", "require", "namespace", "install_packages", "listed_in_needed"]
    line_number: int = Field(..., ge=1)
    locator: str = Field(..., min_length=1)
    resolved_version: str | None = None


class RMethodologyFinding(BaseModel):
    """Evidence-backed methodological, leakage, or reproducibility finding in R code."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str = Field(..., min_length=1)
    severity: RFindingSeverity
    category: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    line_locator: str = Field(..., min_length=1)
    snippet: str = ""
    explanation: str = Field(..., min_length=1)
    extraction_method: str = "r_lexical_static_v1"
    confidence: Literal["high", "medium", "low"] = "high"


class RStaticAnalysisReport(BaseModel):
    """Structured output of zero-execution static analysis for one R source file."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    source_path: str = Field(..., min_length=1)
    source_sha256: SHA256Str
    size_bytes: int = Field(..., ge=0)
    line_count: int = Field(..., ge=0)
    parser_mode: Literal["r_lexical_static_v1", "r_native_parse_readonly"] = "r_lexical_static_v1"
    is_complete: bool = True
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    functions: list[RFunctionDef] = Field(default_factory=list)
    assignments: list[RAssignment] = Field(default_factory=list)
    calls: list[RFunctionCall] = Field(default_factory=list)
    packages: list[RPackageRef] = Field(default_factory=list)
    dataset_loaders: list[RFunctionCall] = Field(default_factory=list)
    preprocessing_ops: list[RFunctionCall] = Field(default_factory=list)
    model_calls: list[RFunctionCall] = Field(default_factory=list)
    cv_calls: list[RFunctionCall] = Field(default_factory=list)
    seed_calls: list[RFunctionCall] = Field(default_factory=list)
    metric_refs: list[RFunctionCall] = Field(default_factory=list)
    output_artifacts: list[RFunctionCall] = Field(default_factory=list)
    hardcoded_paths: list[RAssignment] = Field(default_factory=list)
    env_var_refs: list[RFunctionCall] = Field(default_factory=list)
    install_calls: list[RFunctionCall] = Field(default_factory=list)
    network_calls: list[RFunctionCall] = Field(default_factory=list)
    security_risks: list[RMethodologyFinding] = Field(default_factory=list)
    methodology_findings: list[RMethodologyFinding] = Field(default_factory=list)
    extracted_settings: list[ExtractedSetting] = Field(default_factory=list)
    symbols: list[CodeSymbolRecord] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class RPackageDependency(BaseModel):
    """One R package dependency with honest version resolution status."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    resolved_version: str | None = None
    version_source: Literal["unresolved", "lockfile", "session_info"] = "unresolved"
    source_repository: str = "CRAN"
    license_spdx: str | None = None
    usage_locators: list[str] = Field(default_factory=list)
    install_required: bool | None = None
    notes: str = ""


class RDependencyManifest(BaseModel):
    """Unfabricated R dependency manifest (never guesses unverified package versions)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    source_script: str = Field(..., min_length=1)
    source_sha256: SHA256Str
    packages: list[RPackageDependency] = Field(default_factory=list)
    unresolved_packages: list[str] = Field(default_factory=list)
    has_verified_lockfile: bool = False
    warnings: list[str] = Field(default_factory=list)


class RRuntimeSpec(BaseModel):
    """Reusable specification describing required vs detected R execution runtime."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    desired_r_version: str | None = None
    desired_version_source: str = ""
    detected_r_version: str | None = None
    operating_system: str = Field(..., min_length=1)
    architecture: str = Field(..., min_length=1)
    dependency_manifest: RDependencyManifest
    environment_variables: list[str] = Field(default_factory=list)
    execution_prerequisites: list[str] = Field(default_factory=list)
    missing_dependencies: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    ready_for_execution: bool = False
