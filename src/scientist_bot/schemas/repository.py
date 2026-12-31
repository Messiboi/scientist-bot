"""Typed contracts for static repository intelligence and bidirectional reconciliation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scientist_bot.core.security import validate_relative_path

from .audit import ScientificFinding
from .common import ScientificCategory, SHA256Str
from .evidence import CodeEvidence, PaperEvidence

ValueKind = Literal["literal", "computed_expression", "env_var", "inherited", "unresolved"]
EvidenceState = Literal["declared", "referenced", "confirmed_consumed"]
ParserType = Literal[
    "python_ast",
    "r_static",
    "json",
    "toml",
    "yaml",
    "ini",
    "notebook_json",
    "text",
]
SymbolKind = Literal[
    "module",
    "function",
    "class",
    "entrypoint",
    "experiment_script",
    "argparse_arg",
    "constant",
    "config_call",
    "dataset_ref",
    "preprocessing_ref",
    "model_ref",
    "training_fn",
    "inference_fn",
    "metric_def",
    "checkpoint_ref",
    "seed_ref",
]


class RepoAcquisitionRecord(BaseModel):
    """Immutable provenance record describing how a repository snapshot was acquired."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    repository_url: str = Field(..., min_length=1)
    repository_owner: str | None = None
    repository_name: str | None = None
    requested_ref: str | None = None
    requested_commit: str | None = None
    resolved_commit: str = Field(..., min_length=1)
    acquisition_method: Literal["git_https_no_checkout", "local_fixture_readonly"]
    acquired_at_utc: str = Field(..., min_length=1)
    file_count: int = Field(..., ge=0)
    total_bytes: int = Field(..., ge=0)
    symlinks_detected: list[str] = Field(default_factory=list)
    lfs_pointers_detected: list[str] = Field(default_factory=list)
    oversized_files_skipped: list[str] = Field(default_factory=list)
    submodules_skipped: list[str] = Field(default_factory=list)
    skipped_files: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ExtractedSetting(BaseModel):
    """One scientific or configuration setting extracted statically without code execution."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(..., min_length=1)
    value: str | None = None
    raw_expression: str | None = None
    value_kind: ValueKind
    evidence_state: EvidenceState = "declared"
    file_path: str
    line_locator: str = Field(..., min_length=1)
    source_sha256: SHA256Str
    parser_type: ParserType
    extraction_method: str = Field(..., min_length=1)
    confidence: Literal["high", "medium", "low"] = "medium"
    category_hint: ScientificCategory = "other"
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_path(self) -> ExtractedSetting:
        self.file_path = validate_relative_path(self.file_path, "setting.file_path")
        return self


class CodeSymbolRecord(BaseModel):
    """Static symbol or structural code element extracted from an untrusted repository."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    kind: SymbolKind
    file_path: str
    line_start: int = Field(..., ge=1)
    line_end: int = Field(..., ge=1)
    locator: str = Field(..., min_length=1)
    source_sha256: SHA256Str
    detail: str = ""
    evidence_state: EvidenceState = "declared"

    @model_validator(mode="after")
    def validate_path(self) -> CodeSymbolRecord:
        self.file_path = validate_relative_path(self.file_path, "symbol.file_path")
        return self


class DependencyDeclaration(BaseModel):
    """Static package dependency declaration parsed from metadata files."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    specifier: str = ""
    source_file: str
    line_locator: str = Field(..., min_length=1)
    source_sha256: SHA256Str

    @model_validator(mode="after")
    def validate_path(self) -> DependencyDeclaration:
        self.source_file = validate_relative_path(self.source_file, "dependency.source_file")
        return self


class RepositoryIntelligenceReport(BaseModel):
    """Complete read-only static inventory of a scientific code repository snapshot."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    run_id: str = Field(..., min_length=1)
    acquisition: RepoAcquisitionRecord
    files_inspected: list[str] = Field(default_factory=list)
    file_hashes: dict[str, SHA256Str] = Field(default_factory=dict)
    entrypoint_candidates: list[CodeEvidence] = Field(default_factory=list)
    experiment_scripts: list[str] = Field(default_factory=list)
    config_files: list[str] = Field(default_factory=list)
    dataset_loaders: list[CodeSymbolRecord] = Field(default_factory=list)
    preprocessing_refs: list[CodeSymbolRecord] = Field(default_factory=list)
    model_definitions: list[CodeSymbolRecord] = Field(default_factory=list)
    training_functions: list[CodeSymbolRecord] = Field(default_factory=list)
    inference_functions: list[CodeSymbolRecord] = Field(default_factory=list)
    metric_definitions: list[CodeSymbolRecord] = Field(default_factory=list)
    checkpoint_refs: list[CodeSymbolRecord] = Field(default_factory=list)
    seed_settings: list[ExtractedSetting] = Field(default_factory=list)
    dependency_declarations: list[DependencyDeclaration] = Field(default_factory=list)
    extracted_settings: list[ExtractedSetting] = Field(default_factory=list)
    symbols: list[CodeSymbolRecord] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ReconciliationItem(BaseModel):
    """One bidirectional reconciliation finding between paper and repository."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    direction: Literal["paper_to_code", "code_to_paper", "bidirectional"]
    category: ScientificCategory
    setting_name: str = Field(..., min_length=1)
    requirement_ids: list[str] = Field(default_factory=list)
    paper_value: str | None = None
    paper_evidence: PaperEvidence | None = None
    code_value: str | None = None
    code_value_kind: ValueKind | None = None
    code_evidence: CodeEvidence | None = None
    code_evidence_state: EvidenceState | None = None
    finding: ScientificFinding
    resolution_status: Literal["resolved", "needs_review", "unresolved"]
    paper_evidence_verified: bool = False
    paper_evidence_issues: list[str] = Field(default_factory=list)
    explanation: str = Field(..., min_length=1)
    notes: str = ""


class ReconciliationReport(BaseModel):
    """Summary and detailed evidence for paper-versus-code reconciliation."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    run_id: str = Field(..., min_length=1)
    target_sha256: SHA256Str
    original_pdf_sha256: SHA256Str | None = None
    repository_url: str = Field(..., min_length=1)
    repository_commit: str = Field(..., min_length=1)
    overall_status: Literal["reconciled", "conflicts_detected", "needs_review", "incomplete"]
    paper_verified_count: int = Field(default=0, ge=0)
    paper_unverified_count: int = Field(default=0, ge=0)
    direction_a_total: int = Field(..., ge=0)
    direction_a_matched: int = Field(..., ge=0)
    direction_a_candidate_matches: int = Field(default=0, ge=0)
    direction_b_undocumented: int = Field(..., ge=0)
    code_state_counts: dict[str, int] = Field(default_factory=dict)
    summary_counts: dict[str, int] = Field(default_factory=dict)
    items: list[ReconciliationItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generated_at_utc: str = Field(..., min_length=1)
