"""Structured capability manifest contracts for the Scientific Tool Intelligence Layer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ToolInterfaceType = Literal["cli", "python", "http_api", "mcp", "workflow", "library"]
ToolStatus = Literal["implemented", "optional_adapter", "planned", "evaluated_deferred", "rejected"]
OperatingSystem = Literal["linux", "macos", "windows"]


class ToolCapabilityManifest(BaseModel):
    """Machine-readable capability, licence, security, and zero-cost manifest for a tool."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    tool_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    purpose: str = Field(..., min_length=1)
    supported_tasks: list[str] = Field(..., min_length=1)
    upstream_repository: str = Field(..., min_length=1)
    license_spdx: str = Field(..., min_length=1)
    version: str = Field(..., min_length=1)
    installation_requirements: list[str] = Field(default_factory=list)
    os_compatibility: list[OperatingSystem] = Field(..., min_length=1)
    cpu_required: bool = True
    gpu_required: bool = False
    cuda_compatible: bool | None = None
    input_formats: list[str] = Field(default_factory=list)
    output_formats: list[str] = Field(default_factory=list)
    interfaces: list[ToolInterfaceType] = Field(..., min_length=1)
    required_permissions: list[str] = Field(default_factory=list)
    resource_requirements: str = Field(..., min_length=1)
    security_risks: list[str] = Field(default_factory=list)
    validation_tests: list[str] = Field(default_factory=list)
    citation_requirement: str = Field(..., min_length=1)
    provenance_notes: str = Field(..., min_length=1)

    # Zero-cost & access policy fields
    zero_cost_compliant: bool
    requires_paid_api: bool = False
    requires_payment_card: bool = False
    requires_kyc: bool = False
    requires_free_registration: bool = False
    offline_capable: bool = True
    telemetry_default: bool = False
    status: ToolStatus = "planned"

    @model_validator(mode="after")
    def validate_zero_cost_consistency(self) -> ToolCapabilityManifest:
        if self.zero_cost_compliant and (
            self.requires_paid_api or self.requires_payment_card or self.requires_kyc
        ):
            raise ValueError(
                "tool cannot be marked zero_cost_compliant when paid API, payment card, "
                "or KYC is required"
            )
        return self


class ToolEvaluationResult(BaseModel):
    """Deterministic policy-gate verdict for a candidate scientific tool."""

    model_config = ConfigDict(extra="forbid")

    tool_id: str = Field(..., min_length=1)
    eligible_for_core: bool
    eligible_as_optional: bool
    checks_passed: list[str] = Field(default_factory=list)
    blocking_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
