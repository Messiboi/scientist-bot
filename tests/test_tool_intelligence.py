"""Tests for the Scientific Tool Intelligence Layer and zero-cost policy gates."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from scientist_bot.schemas.tools import ToolCapabilityManifest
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
        "zero_cost_compliant": True,
    }
    data.update(overrides)
    return ToolCapabilityManifest.model_validate(data)


def test_default_tool_registry_passes_zero_cost_policy() -> None:
    registry = build_default_tool_registry()
    tools = registry.list_tools()
    assert len(tools) >= 7
    for manifest in tools:
        verdict = evaluate_tool_manifest(manifest)
        assert verdict.eligible_as_optional is True, (
            f"{manifest.tool_id} blocked unexpectedly: {verdict.blocking_reasons}"
        )


def test_manifest_rejects_inconsistent_zero_cost_with_paid_api() -> None:
    with pytest.raises(ValidationError, match="zero_cost_compliant"):
        _base_manifest(zero_cost_compliant=True, requires_paid_api=True)


def test_manifest_rejects_inconsistent_zero_cost_with_kyc() -> None:
    with pytest.raises(ValidationError, match="zero_cost_compliant"):
        _base_manifest(zero_cost_compliant=True, requires_kyc=True)


def test_evaluator_blocks_non_compliant_or_unlicensed_tools() -> None:
    paid = _base_manifest(zero_cost_compliant=False, requires_paid_api=True)
    verdict = evaluate_tool_manifest(paid)
    assert verdict.eligible_as_optional is False
    assert verdict.eligible_for_core is False
    assert any("paid API" in r for r in verdict.blocking_reasons)

    unlicensed = _base_manifest(license_spdx="UNKNOWN")
    u_verdict = evaluate_tool_manifest(unlicensed)
    assert u_verdict.eligible_as_optional is False
    assert any("license" in r for r in u_verdict.blocking_reasons)


def test_free_registration_tool_allowed_only_as_optional() -> None:
    reg_tool = _base_manifest(requires_free_registration=True)
    verdict = evaluate_tool_manifest(reg_tool)
    assert verdict.eligible_as_optional is True
    assert verdict.eligible_for_core is False
    assert any("free registration" in w for w in verdict.warnings)
