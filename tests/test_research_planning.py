"""Tests for research planning schemas, DAG validation, tool selection, approvals, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from scientist_bot.adapters.model_provider import CompletionRequest, CompletionResponse
from scientist_bot.cli import main
from scientist_bot.planning import (
    build_case_a_research_brief_and_plan,
    build_deterministic_research_plan,
    create_plan_approval,
    generate_candidate_plan_with_provider,
    hash_research_brief,
    validate_research_plan,
    verify_plan_approval,
)
from scientist_bot.schemas.planning import (
    ResearchBrief,
    ResearchPlan,
    ResearchTask,
    ResearchTaskDependency,
    ResourceEstimate,
    ToolGapProposal,
    ToolSelection,
)
from scientist_bot.tools import build_default_tool_registry, select_tool_for_task


class _MockModelProvider:
    name = "mock_local"

    def __init__(self, response_text: str) -> None:
        self._text = response_text

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        return CompletionResponse(
            provider_name=self.name,
            model_name="mock-model",
            text=self._text,
        )


def _sample_brief(**overrides: object) -> ResearchBrief:
    data: dict[str, object] = {
        "brief_id": "brief-syn-001",
        "research_question": "Does method A match baseline B on synthetic benchmark data?",
        "domain": "statistics",
        "subdiscipline": "regression",
        "objective": "Plan reproducible synthetic evaluation.",
        "expected_contribution": "Verify multi-tool research DAG planning.",
        "available_datasets": ["synthetic_obs.csv"],
        "supplied_references": ["paper.pdf"],
        "is_synthetic": True,
    }
    data.update(overrides)
    return ResearchBrief.model_validate(data)


def test_brief_enforces_zero_budget() -> None:
    with pytest.raises(ValidationError, match=r"budget_usd must be 0\.0"):
        _sample_brief(budget_usd=5.0)


def test_tool_gap_proposal_always_requires_human_approval() -> None:
    with pytest.raises(ValidationError, match="human approval"):
        ToolGapProposal(
            gap_id="g1",
            task_id="t1",
            missing_capability="quantum_sim",
            why_existing_insufficient="none",
            proposed_adapter_name="q_adapter",
            suggested_interface="python",
            requires_human_approval=False,
        )


def test_deterministic_plan_valid_parallel_stages_and_tool_gates() -> None:
    brief = _sample_brief()
    registry = build_default_tool_registry()
    plan = build_deterministic_research_plan(brief, registry=registry)
    validation = validate_research_plan(plan, brief, registry=registry)

    assert validation.valid is True
    assert not validation.cycles
    assert not validation.output_conflicts
    assert not validation.missing_dependencies
    # First wave runs lit_discovery, evidence_extraction, dataset_audit in parallel!
    assert len(validation.parallel_stages[0]) >= 3
    # evidence_extraction selects approved opendataloader-pdf!
    ev_task = next(t for t in plan.tasks if t.task_id == "evidence_extraction")
    assert ev_task.tool_selection is not None
    assert ev_task.tool_selection.selection_status == "approved_executable"
    assert ev_task.tool_selection.selected_tool_id == "opendataloader-pdf"
    # lit_discovery references unapproved OpenAlex/arXiv -> candidate_inactive (blocked)!
    lit_task = next(t for t in plan.tasks if t.task_id == "lit_discovery")
    assert lit_task.tool_selection is not None
    assert lit_task.tool_selection.selection_status == "candidate_inactive"
    assert "lit_discovery" in validation.blocked_tasks
    assert len(plan.tool_gaps) >= 1


def test_missing_dataset_and_missing_tool_create_blockers() -> None:
    brief = _sample_brief(available_datasets=[])
    registry = build_default_tool_registry()
    plan = build_deterministic_research_plan(brief, registry=registry)
    validation = validate_research_plan(plan, brief, registry=registry)
    assert any("dataset" in b for b in validation.missing_dataset_blockers)

    sel, gap = select_tool_for_task(
        registry=registry,
        task_id="t_missing",
        required_capability="nonexistent_quantum_solver",
    )
    assert sel.selection_status == "tool_gap"
    assert sel.selected_tool_id is None
    assert gap is not None
    assert gap.requires_human_approval is True


def test_dag_rejects_cycles_missing_deps_duplicate_ids_and_output_conflicts() -> None:
    brief = _sample_brief()
    b_sha = hash_research_brief(brief)
    cyclic_plan = ResearchPlan(
        plan_id="p-bad",
        brief_id=brief.brief_id,
        brief_sha256=b_sha,
        is_synthetic=True,
        title="Bad Plan",
        summary="Contains multiple DAG defects.",
        planner_source="deterministic_template",
        tasks=[
            ResearchTask(
                task_id="a",
                title="A",
                category="evidence_extraction",
                description="a",
                rationale="a",
                dependencies=[ResearchTaskDependency(task_id="b", reason="cycle")],
                expected_outputs=["shared.json"],
            ),
            ResearchTask(
                task_id="b",
                title="B",
                category="methodology_selection",
                description="b",
                rationale="b",
                dependencies=[
                    ResearchTaskDependency(task_id="a", reason="cycle"),
                    ResearchTaskDependency(task_id="ghost", reason="missing"),
                ],
                expected_outputs=["shared.json"],
                input_artifacts=["unproduced.csv"],
            ),
        ],
        created_at_utc="2026-12-31T00:00:00+00:00",
    )
    val = validate_research_plan(cyclic_plan, brief)
    assert val.valid is False
    assert val.cycles
    assert val.missing_dependencies
    assert val.output_conflicts
    assert val.contract_issues

    dup_plan = cyclic_plan.model_copy(
        update={
            "tasks": [
                ResearchTask(
                    task_id="dup",
                    title="1",
                    category="evidence_extraction",
                    description="1",
                    rationale="1",
                ),
                ResearchTask(
                    task_id="dup",
                    title="2",
                    category="scientific_reporting",
                    description="2",
                    rationale="2",
                ),
            ]
        }
    )
    assert any("duplicate" in e for e in validate_research_plan(dup_plan, brief).errors)


def test_plan_approval_invalidated_on_any_change() -> None:
    brief = _sample_brief()
    plan = build_deterministic_research_plan(brief)
    approval = create_plan_approval(
        plan=plan,
        brief=brief,
        approver="researcher",
        approved=True,
        rationale="Reviewed synthetic plan.",
        approval_mode="human",
    )
    ok, issues = verify_plan_approval(approval, plan=plan, brief=brief)
    assert ok is True and not issues

    changed_brief = _sample_brief(research_question="Different question?")
    ok2, issues2 = verify_plan_approval(approval, plan=plan, brief=changed_brief)
    assert ok2 is False and any("brief changed" in i for i in issues2)

    changed_plan = plan.model_copy(
        update={"total_resource_estimate": ResourceEstimate(cpu_cores=16)}
    )
    ok3, issues3 = verify_plan_approval(approval, plan=changed_plan, brief=brief)
    assert ok3 is False and any("plan changed" in i for i in issues3)

    real_brief = _sample_brief(is_synthetic=False)
    real_plan = build_deterministic_research_plan(real_brief)
    with pytest.raises(ValidationError, match="human approval"):
        create_plan_approval(
            plan=real_plan,
            brief=real_brief,
            approver="bot",
            approved=True,
            rationale="illegal auto approval",
            approval_mode="synthetic_auto_policy",
        )


def test_mock_provider_cannot_bypass_tool_registry() -> None:
    brief = _sample_brief()
    # Model tries to claim unapproved 'openalex' is approved_executable!
    raw_plan = ResearchPlan(
        plan_id="p-llm",
        brief_id=brief.brief_id,
        brief_sha256="0" * 64,
        is_synthetic=True,
        title="LLM Candidate",
        summary="Tries to self-approve unapproved tool.",
        planner_source="deterministic_template",
        tasks=[
            ResearchTask(
                task_id="t1",
                title="Lit",
                category="literature_discovery",
                description="Search",
                rationale="Lit",
                required_capability="literature_search",
                requires_network=True,
                tool_selection=ToolSelection(
                    task_id="t1",
                    required_capability="literature_search",
                    selected_tool_id="openalex",
                    selection_status="approved_executable",
                    rationale="LLM claimed approved.",
                ),
            )
        ],
        created_at_utc="2026-12-31T00:00:00+00:00",
    )
    provider = _MockModelProvider(json.dumps(raw_plan.model_dump()))
    sanitized, validation = generate_candidate_plan_with_provider(brief, provider)
    assert sanitized.planner_source == "ollama_candidate"
    assert sanitized.tasks[0].tool_selection is not None
    assert sanitized.tasks[0].tool_selection.selection_status == "candidate_inactive"
    assert "t1" in validation.blocked_tasks

    bad_provider = _MockModelProvider("{not valid json")
    with pytest.raises(ValueError, match="malformed JSON"):
        generate_candidate_plan_with_provider(brief, bad_provider)


def test_case_a_provisional_brief_and_plan_valid() -> None:
    brief, plan = build_case_a_research_brief_and_plan()
    assert brief.is_synthetic is False
    assert brief.budget_usd == 0.0
    val = validate_research_plan(plan, brief)
    assert val.valid is True
    r_task = next(t for t in plan.tasks if t.task_id == "case_a_r_static_audit")
    assert r_task.tool_selection is not None
    assert r_task.tool_selection.selected_tool_id == "r-static-analyzer"
    assert r_task.tool_selection.selection_status == "approved_executable"
    ds_task = next(t for t in plan.tasks if t.task_id == "case_a_dataset_verify")
    assert ds_task.tool_selection is not None
    assert ds_task.tool_selection.selected_tool_id == "dataset-auditor"
    assert ds_task.tool_selection.selection_status == "approved_executable"
    assert any(g.missing_capability == "r_isolated_execution" for g in plan.tool_gaps)


def test_cli_plan_research_inspect_and_validate(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(_sample_brief().model_dump(), indent=2), encoding="utf-8")

    assert (
        main(
            [
                "--runs-dir",
                str(runs_dir),
                "plan-research",
                "--brief",
                str(brief_path),
                "--run-id",
                "cli-plan-1",
                "--json",
            ]
        )
        == 0
    )
    run_dir = runs_dir / "cli-plan-1"
    for fname in (
        "research_brief.json",
        "candidate_plan.json",
        "validated_plan.json",
        "plan_validation.json",
        "tool_selections.json",
        "plan_provenance.json",
    ):
        assert (run_dir / fname).is_file()

    assert main(["--runs-dir", str(runs_dir), "inspect-plan", "cli-plan-1"]) == 0
    assert main(["--runs-dir", str(runs_dir), "validate-plan", "cli-plan-1"]) == 0
    # Refuses to overwrite existing run.
    assert (
        main(
            [
                "--runs-dir",
                str(runs_dir),
                "plan-research",
                "--brief",
                str(brief_path),
                "--run-id",
                "cli-plan-1",
            ]
        )
        == 2
    )
    # Rejects unsafe run-id.
    assert (
        main(
            [
                "--runs-dir",
                str(runs_dir),
                "plan-research",
                "--brief",
                str(brief_path),
                "--run-id",
                "../escape",
            ]
        )
        == 2
    )
