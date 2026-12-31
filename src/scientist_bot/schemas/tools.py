"""Structured capability manifest and audit-evidence contracts for scientific tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ToolInterfaceType = Literal["cli", "python", "http_api", "mcp", "workflow", "library"]
ToolStatus = Literal["implemented", "optional_adapter", "planned", "evaluated_deferred", "rejected"]
OperatingSystem = Literal["linux", "macos", "windows"]

ToolLifecycleState = Literal[
    "discovered",
    "licence_identified",
    "licence_verified",
    "pricing_access_checked",
    "security_reviewed",
    "compatibility_checked",
    "installed",
    "integration_tested",
    "approved_for_use",
    "rejected",
]


class ToolAuditEvidence(BaseModel):
    """Concrete, dated audit evidence supporting a tool lifecycle claim."""

    model_config = ConfigDict(extra="forbid")

    stage: ToolLifecycleState
    verified_by: str = Field(..., min_length=1)
    audited_at_utc: str = Field(..., min_length=1)
    evidence_url: str | None = None
    notes: str = Field(..., min_length=1)


class ToolCapabilityManifest(BaseModel):
    """Machine-readable capability, licensing, security, and audit manifest for a tool.

    Code licence, hosted API/service terms, and dataset licences are tracked separately.
    Cost, payment-card, KYC, and compliance booleans default to ``None`` (unknown) and
    CANNOT silently pass the approval gate.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    tool_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    purpose: str = Field(..., min_length=1)
    supported_tasks: list[str] = Field(..., min_length=1)
    upstream_repository: str = Field(..., min_length=1)
    license_spdx: str = Field(..., min_length=1)
    data_license_spdx: str | None = None
    api_service_terms: str | None = None
    access_requirements: str = "unknown"
    known_limitations: list[str] = Field(default_factory=list)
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

    # Zero-cost & access policy fields (None = unknown/unverified; NEVER silently passes).
    zero_cost_compliant: bool | None = None
    requires_paid_api: bool | None = None
    requires_payment_card: bool | None = None
    requires_kyc: bool | None = None
    requires_free_registration: bool | None = None
    offline_capable: bool = True
    telemetry_default: bool | None = None

    # Explicit audit lifecycle flags and supporting evidence records.
    lifecycle_state: ToolLifecycleState = "discovered"
    licence_verified: bool = False
    pricing_access_checked: bool = False
    security_reviewed: bool = False
    compatibility_checked: bool = False
    installed: bool = False
    integration_tested: bool = False
    audit_evidence: list[ToolAuditEvidence] = Field(default_factory=list)

    status: ToolStatus = "planned"

    @model_validator(mode="after")
    def validate_zero_cost_and_lifecycle(self) -> ToolCapabilityManifest:
        if self.zero_cost_compliant is True and (
            self.requires_paid_api is not False
            or self.requires_payment_card is not False
            or self.requires_kyc is not False
        ):
            raise ValueError(
                "zero_cost_compliant=True requires requires_paid_api=False, "
                "requires_payment_card=False, and requires_kyc=False (unknown values rejected)"
            )
        if self.lifecycle_state == "approved_for_use":
            missing = []
            if not self.licence_verified:
                missing.append("licence_verified")
            if not self.pricing_access_checked:
                missing.append("pricing_access_checked")
            if not self.security_reviewed:
                missing.append("security_reviewed")
            if not self.compatibility_checked:
                missing.append("compatibility_checked")
            if not self.integration_tested:
                missing.append("integration_tested")
            if not self.audit_evidence:
                missing.append("audit_evidence")
            if self.zero_cost_compliant is not True:
                missing.append("zero_cost_compliant=True")
            if missing:
                raise ValueError(
                    "lifecycle_state='approved_for_use' requires verified audit gates: "
                    + ", ".join(missing)
                )
        return self


class ToolEvaluationResult(BaseModel):
    """Deterministic audit-gate verdict distinguishing listing from approved activation."""

    model_config = ConfigDict(extra="forbid")

    tool_id: str = Field(..., min_length=1)
    listed_in_registry: bool = True
    lifecycle_state: ToolLifecycleState
    recommended_lifecycle_state: ToolLifecycleState
    eligible_for_core: bool
    eligible_as_optional: bool
    approved_for_activation: bool
    checks_passed: list[str] = Field(default_factory=list)
    blocking_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
