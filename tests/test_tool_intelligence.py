"""Tests for strengthened Scientific Tool Intelligence audit and lifecycle gates."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from scientist_bot.schemas.tools import ToolAuditEvidence, ToolCapabilityManifest
from scientist_bot.tools import build_default_tool_registry, evaluate_tool_manifest


def _base_manifest(**overrides: object) -> ToolCapabilityManifest:
    data: dict[str, object] = {
        "tool_id": "test-tool",
        "name": "Test Scientific Tool",
        "domain": "chemistry",
        "purpose": "Molecular property calculation.",
        "supported_tasks": ["descriptor_calc"],
        "upstream_repository": "https://github.com/example/test-tool",
        "license_spdx": "BSD-3-Clause",
        "version": "1.0.0",
        "os_compatibility": ["linux", "macos"],
        "interfaces": ["python"],
        "resource_requirements": "CPU only",
        "citation_requirement": "Cite upstream repo.",
        "provenance_notes": "Audited test fixture.",
    }
    data.update(overrides)
    return ToolCapabilityManifest.model_validate(data)


def _verified_manifest(**overrides: object) -> ToolCapabilityManifest:
    data: dict[str, object] = {
        "zero_cost_compliant": True,
        "requires_paid_api": False,
        "requires_payment_card": False,
        "requires_kyc": False,
        "requires_free_registration": False,
        "telemetry_default": False,
        "licence_verified": True,
        "pricing_access_checked": True,
        "security_reviewed": True,
        "compatibility_checked": True,
        "installed": True,
        "integration_tested": True,
        "lifecycle_state": "approved_for_use",
        "audit_evidence": [
            ToolAuditEvidence(
                stage="licence_verified",
                verified_by="upstream_inspection",
                audited_at_utc="2026-12-31",
                evidence_url="https://github.com/example/test-tool/blob/main/LICENSE",
                notes="Verified BSD-3-Clause license.",
            )
        ],
    }
    data.update(overrides)
    return _base_manifest(**data)


def test_default_tool_registry_distinguishes_approved_from_planned() -> None:
    registry = build_default_tool_registry()
    tools = registry.list_tools()
    assert len(tools) >= 7

    # Only opendataloader-pdf is genuinely audited, installed, and integration-tested.
    odl_verdict = registry.evaluate("opendataloader-pdf")
    assert odl_verdict.listed_in_registry is True
    assert odl_verdict.lifecycle_state == "approved_for_use"
    assert odl_verdict.approved_for_activation is True
    assert odl_verdict.eligible_as_optional is True

    # Planned/deferred tools listed in the registry must NOT silently pass approval.
    for tool_id in ("docling", "openalex", "crossref", "europe-pmc", "arxiv", "ro-crate"):
        verdict = registry.evaluate(tool_id)
        assert verdict.listed_in_registry is True
        assert verdict.approved_for_activation is False
        assert verdict.blocking_reasons, f"{tool_id} should have explicit audit blockers"


def test_unknown_pricing_payment_kyc_cannot_pass_silently() -> None:
    unknown_tool = _base_manifest()  # all cost/KYC/audit booleans default to None/False
    verdict = evaluate_tool_manifest(unknown_tool)
    assert verdict.eligible_as_optional is False
    assert verdict.eligible_for_core is False
    assert verdict.approved_for_activation is False
    assert any("requires_paid_api is unknown" in r for r in verdict.blocking_reasons)
    assert any("requires_payment_card is unknown" in r for r in verdict.blocking_reasons)
    assert any("requires_kyc is unknown" in r for r in verdict.blocking_reasons)
    assert any("code license has not been verified" in r for r in verdict.blocking_reasons)


def test_manifest_rejects_zero_cost_true_with_unknown_or_paid_fields() -> None:
    with pytest.raises(ValidationError, match="zero_cost_compliant=True"):
        _base_manifest(zero_cost_compliant=True)  # paid/card/kyc are still None

    with pytest.raises(ValidationError, match="zero_cost_compliant=True"):
        _base_manifest(
            zero_cost_compliant=True,
            requires_paid_api=True,
            requires_payment_card=False,
            requires_kyc=False,
        )

    with pytest.raises(ValidationError, match="zero_cost_compliant=True"):
        _base_manifest(
            zero_cost_compliant=True,
            requires_paid_api=False,
            requires_payment_card=False,
            requires_kyc=True,
        )


def test_manifest_rejects_approved_for_use_without_full_audit() -> None:
    with pytest.raises(ValidationError, match="approved_for_use"):
        _base_manifest(lifecycle_state="approved_for_use")


def test_evaluator_blocks_paid_unlicensed_and_unreviewed_security_risks() -> None:
    paid = _base_manifest(
        zero_cost_compliant=False,
        requires_paid_api=True,
        requires_payment_card=True,
        requires_kyc=False,
        pricing_access_checked=True,
    )
    paid_verdict = evaluate_tool_manifest(paid)
    assert paid_verdict.eligible_as_optional is False
    assert paid_verdict.recommended_lifecycle_state == "rejected"
    assert any("paid API" in r for r in paid_verdict.blocking_reasons)

    unlicensed = _verified_manifest(
        license_spdx="UNKNOWN",
        licence_verified=False,
        lifecycle_state="discovered",
    )
    u_verdict = evaluate_tool_manifest(unlicensed)
    assert u_verdict.approved_for_activation is False
    assert any("code license" in r for r in u_verdict.blocking_reasons)

    risky = _verified_manifest(
        security_risks=["Executes external binary on untrusted input"],
        security_reviewed=False,
        lifecycle_state="pricing_access_checked",
    )
    r_verdict = evaluate_tool_manifest(risky)
    assert r_verdict.approved_for_activation is False
    assert r_verdict.eligible_as_optional is False
    assert any("security review" in r for r in r_verdict.blocking_reasons)


def test_free_registration_tool_allowed_only_as_optional() -> None:
    reg_tool = _verified_manifest(requires_free_registration=True)
    verdict = evaluate_tool_manifest(reg_tool)
    assert verdict.eligible_as_optional is True
    assert verdict.eligible_for_core is False
    assert verdict.approved_for_activation is True
    assert any("free registration" in w for w in verdict.warnings)
