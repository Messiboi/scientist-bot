"""Task-oriented scientific tool selection and ToolGapProposal generation.

Rules:
- Only tools with ``lifecycle_state == 'approved_for_use'`` AND passing
  ``evaluate_tool_manifest()`` may be marked ``approved_executable``.
- Unverified, planned, or deferred tools may appear only as ``candidate_inactive``.
- When no suitable tool exists, emit a ``ToolGapProposal`` requiring human approval.
"""

from __future__ import annotations

import platform as _platform

from scientist_bot.schemas.planning import ResourceEstimate, ToolGapProposal, ToolSelection
from scientist_bot.schemas.tools import OperatingSystem, ToolCapabilityManifest

from .registry import ToolRegistry, evaluate_tool_manifest


def _current_os() -> OperatingSystem:
    sys_name = _platform.system().lower()
    if "darwin" in sys_name or "mac" in sys_name:
        return "macos"
    if "win" in sys_name:
        return "windows"
    return "linux"


def _format_matches(required: list[str], supported: list[str]) -> bool:
    if not required:
        return True
    sup_norm = {fmt.lower().strip() for fmt in supported}
    return all(fmt.lower().strip() in sup_norm for fmt in required)


def select_tool_for_task(
    *,
    registry: ToolRegistry,
    task_id: str,
    required_capability: str,
    input_formats: list[str] | None = None,
    output_formats: list[str] | None = None,
    target_os: OperatingSystem | None = None,
    gpu_allowed: bool = False,
    network_allowed: bool = False,
) -> tuple[ToolSelection, ToolGapProposal | None]:
    """Select an approved executable tool or emit a candidate/gap proposal."""
    os_name = target_os or _current_os()
    in_fmts = input_formats or []
    out_fmts = output_formats or []

    approved_matches: list[ToolCapabilityManifest] = []
    inactive_candidates: list[tuple[ToolCapabilityManifest, list[str]]] = []

    for manifest in registry.list_tools():
        if required_capability not in manifest.supported_tasks:
            continue
        verdict = evaluate_tool_manifest(manifest)
        reasons = list(verdict.blocking_reasons)

        if not _format_matches(in_fmts, manifest.input_formats):
            reasons.append(f"incompatible input format(s): required {in_fmts}")
        if not _format_matches(out_fmts, manifest.output_formats):
            reasons.append(f"incompatible output format(s): required {out_fmts}")
        if os_name not in manifest.os_compatibility:
            reasons.append(f"OS {os_name!r} not in {manifest.os_compatibility}")
        if manifest.gpu_required and not gpu_allowed:
            reasons.append("tool requires GPU but GPU execution is not enabled")
        if not manifest.offline_capable and not network_allowed:
            reasons.append("tool requires network access which is disabled")

        if (
            manifest.lifecycle_state == "approved_for_use"
            and verdict.approved_for_activation
            and not reasons
        ):
            approved_matches.append(manifest)
        else:
            inactive_candidates.append((manifest, reasons or ["not approved_for_use"]))

    if approved_matches:
        chosen = sorted(approved_matches, key=lambda m: m.tool_id)[0]
        verdict = evaluate_tool_manifest(chosen)
        selection = ToolSelection(
            task_id=task_id,
            required_capability=required_capability,
            selected_tool_id=chosen.tool_id,
            candidate_tool_ids=[m.tool_id for m in approved_matches]
            + [m.tool_id for m, _ in inactive_candidates],
            selection_status="approved_executable",
            rationale=(
                f"Selected {chosen.tool_id!r} ({chosen.license_spdx}, v{chosen.version}): "
                "lifecycle_state='approved_for_use', zero-cost verified, compatible."
            ),
            blocking_reasons=[],
            warnings=verdict.warnings,
            citation_requirement=chosen.citation_requirement,
        )
        return selection, None

    if inactive_candidates:
        all_reasons = [f"{m.tool_id}: {'; '.join(rs)}" for m, rs in inactive_candidates]
        selection = ToolSelection(
            task_id=task_id,
            required_capability=required_capability,
            selected_tool_id=None,
            candidate_tool_ids=[m.tool_id for m, _ in inactive_candidates],
            selection_status="candidate_inactive",
            rationale=(
                f"Found candidate tool(s) for {required_capability!r}, but none are "
                "approved_for_use and passing all compatibility/zero-cost/security gates."
            ),
            blocking_reasons=all_reasons,
        )
        gap = ToolGapProposal(
            gap_id=f"gap_{task_id}_{required_capability}",
            task_id=task_id,
            missing_capability=required_capability,
            why_existing_insufficient=(
                "Candidate tool(s) exist in registry but are unverified, unapproved, "
                "or blocked: " + "; ".join(all_reasons)
            ),
            proposed_adapter_name=f"adapter_{required_capability}",
            suggested_interface="python_protocol_adapter",
            suggested_contracts=["ToolCapabilityManifest", "ToolAuditEvidence"],
            required_licence_checks=["Verify SPDX code licence, data licence, and API terms."],
            required_security_checks=[
                "Audit telemetry, network calls, subprocess execution, and untrusted input."
            ],
            test_and_benchmark_requirements=[
                "Unit tests with mocks and deterministic fixture integration test."
            ],
            estimated_resources=ResourceEstimate(cpu_cores=1.0, memory_mb=512, storage_mb=256),
            requires_human_approval=True,
        )
        return selection, gap

    selection = ToolSelection(
        task_id=task_id,
        required_capability=required_capability,
        selected_tool_id=None,
        candidate_tool_ids=[],
        selection_status="tool_gap",
        rationale=f"No registered tool declares supported task {required_capability!r}.",
        blocking_reasons=[f"missing capability in ToolRegistry: {required_capability!r}"],
    )
    gap = ToolGapProposal(
        gap_id=f"gap_{task_id}_{required_capability}",
        task_id=task_id,
        missing_capability=required_capability,
        why_existing_insufficient=f"No tool in ToolRegistry supports {required_capability!r}.",
        proposed_adapter_name=f"adapter_{required_capability}",
        suggested_interface="python_protocol_adapter",
        suggested_contracts=["ToolCapabilityManifest", "ToolAuditEvidence"],
        required_licence_checks=["Confirm free/open licence, zero cost, no payment card, no KYC."],
        required_security_checks=[
            "Static review of permissions, telemetry, and untrusted-input handling."
        ],
        test_and_benchmark_requirements=[
            "Add capability manifest, unit tests, and deterministic integration fixture."
        ],
        estimated_resources=ResourceEstimate(cpu_cores=1.0, memory_mb=512, storage_mb=512),
        requires_human_approval=True,
    )
    return selection, gap
