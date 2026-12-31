"""Typed contracts for independent scientific dataset auditing and comparison."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .common import SHA256Str


class ColumnProfile(BaseModel):
    """Schema, missingness, and numeric summary for a single CSV column."""

    model_config = ConfigDict(extra="forbid")

    index: int = Field(..., ge=0)
    name: str
    inferred_type: Literal["integer", "float", "string", "empty", "mixed"]
    non_null_count: int = Field(..., ge=0)
    missing_count: int = Field(..., ge=0)
    unique_count: int = Field(..., ge=0)
    all_missing: bool = False
    numeric_min: float | None = None
    numeric_max: float | None = None
    invalid_numeric_count: int = Field(default=0, ge=0)
    notes: list[str] = Field(default_factory=list)


class DatasetLicenseMetadata(BaseModel):
    """Separate licensing record for dataset, code repo, and API/service terms."""

    model_config = ConfigDict(extra="forbid")

    dataset_name: str = Field(..., min_length=1)
    doi: str | None = None
    source_url: str | None = None
    data_license_spdx: str = Field(..., min_length=1)
    code_repo_license_spdx: str | None = None
    api_service_terms: str | None = None
    attribution_requirement: str = Field(..., min_length=1)
    redistribution_allowed: bool | None = None
    requires_registration: bool = False
    requires_kyc: bool = False
    zero_cost_compliant: bool = True


class DatasetAuditReport(BaseModel):
    """Independent structural, statistical, hash, and licence audit for a CSV dataset."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    file_name: str = Field(..., min_length=1)
    sha256: SHA256Str
    size_bytes: int = Field(..., ge=0)
    header_present: bool
    row_count: int = Field(..., ge=0)
    column_count: int = Field(..., ge=0)
    trailing_empty_columns: list[str] = Field(default_factory=list)
    columns: list[ColumnProfile] = Field(default_factory=list)
    missing_total: int = Field(..., ge=0)
    duplicate_row_count: int = Field(..., ge=0)
    id_column: str | None = None
    duplicate_id_count: int | None = None
    target_column: str | None = None
    target_distribution: dict[str, int] = Field(default_factory=dict)
    class_balance_ratio: float | None = None
    schema_consistent: bool = True
    row_length_mismatches: int = Field(default=0, ge=0)
    version_note: str | None = None
    license_metadata: DatasetLicenseMetadata | None = None
    is_valid: bool = True
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class DatasetComparisonReport(BaseModel):
    """Cell-by-cell comparison between a canonical dataset and a bundled repository copy."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    reference_name: str = Field(..., min_length=1)
    reference_sha256: SHA256Str
    candidate_name: str = Field(..., min_length=1)
    candidate_sha256: SHA256Str
    reference_rows: int = Field(..., ge=0)
    candidate_rows: int = Field(..., ge=0)
    comparable_columns: int = Field(..., ge=0)
    row_mismatches: int = Field(..., ge=0)
    cell_mismatches: int = Field(..., ge=0)
    max_abs_numeric_diff: float = Field(default=0.0, ge=0.0)
    structural_differences: list[str] = Field(default_factory=list)
    identical_substantive_data: bool
    notes: list[str] = Field(default_factory=list)
