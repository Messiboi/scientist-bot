"""Deterministic dependency-aware research DAG planner, validator, and approval binding.

Key design guarantees:
- No heavy multi-agent frameworks (pure typed Python + Kahn's topological sort).
- Model outputs (from ``ModelProvider`` / ``OllamaModelProvider``) are treated as
  UNTRUSTED candidate content: validated against strict Pydantic schemas, stripped of
  any self-approval or unauthorized ``approved_executable`` tool selections, and
  re-evaluated deterministically against ``ToolRegistry``.
- Changing a brief or plan (question, methodology, deps, tools, inputs, or resources)
  changes its canonical SHA-256 and invalidates any previous approval.
"""

from __future__ import annotations

import json
from collections import defaultdict, deque
from datetime import datetime, timezone

from scientist_bot.adapters.model_provider import CompletionRequest, ModelProvider
from scientist_bot.core.hashing import sha256_canonical_json
from scientist_bot.schemas.planning import (
    PlanApprovalRecord,
    ResearchBrief,
    ResearchPlan,
    ResearchPlanValidation,
    ResearchTask,
    ResearchTaskDependency,
    ResourceEstimate,
    ToolGapProposal,
)
from scientist_bot.tools.registry import ToolRegistry, build_default_tool_registry
from scientist_bot.tools.selector import select_tool_for_task


def hash_research_brief(brief: ResearchBrief) -> str:
    """Return canonical SHA-256 digest of a ``ResearchBrief``."""
    return sha256_canonical_json(brief.model_dump())


def hash_research_plan(plan: ResearchPlan) -> str:
    """Return canonical SHA-256 digest of a ``ResearchPlan``."""
    return sha256_canonical_json(plan.model_dump())


def _aggregate_resources(tasks: list[ResearchTask]) -> ResourceEstimate:
    if not tasks:
        return ResourceEstimate()
    max_cpu = max(t.resource_estimate.cpu_cores for t in tasks)
    max_mem = max(t.resource_estimate.memory_mb for t in tasks)
    total_storage = sum(t.resource_estimate.storage_mb for t in tasks)
    gpu_req = any(t.resource_estimate.gpu_required for t in tasks)
    max_gpu_mem = max(t.resource_estimate.gpu_memory_mb for t in tasks)
    total_minutes = sum(t.resource_estimate.estimated_minutes for t in tasks)
    target = "axonos_gpu_planned" if gpu_req else "local_cpu"
    return ResourceEstimate(
        cpu_cores=max_cpu,
        memory_mb=max_mem,
        storage_mb=total_storage,
        gpu_required=gpu_req,
        gpu_memory_mb=max_gpu_mem,
        estimated_minutes=round(total_minutes, 2),
        execution_target=target,
        notes="Max concurrent CPU/RAM/VRAM across tasks; summed storage and duration.",
    )


def _find_cycle_nodes(
    task_ids: list[str], deps_map: dict[str, list[str]], remaining: set[str]
) -> list[list[str]]:
    """Return deterministic cycle description for nodes left after Kahn's sort."""
    if not remaining:
        return []
    # Find one concrete cycle using bounded DFS.
    visited: set[str] = set()
    stack: list[str] = []
    in_stack: set[str] = set()
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        in_stack.add(node)
        for nxt in deps_map.get(node, []):
            if nxt not in remaining:
                continue
            if nxt in in_stack:
                idx = stack.index(nxt)
                cycles.append([*stack[idx:], nxt])
                return
            if nxt not in visited:
                dfs(nxt)
                if cycles:
                    return
        stack.pop()
        in_stack.remove(node)

    for tid in sorted(remaining):
        if tid not in visited:
            dfs(tid)
            if cycles:
                break
    return cycles or [sorted(remaining)]


def validate_research_plan(
    plan: ResearchPlan,
    brief: ResearchBrief,
    registry: ToolRegistry | None = None,
) -> ResearchPlanValidation:
    """Deterministically validate a ``ResearchPlan`` DAG, contracts, tools, and gates."""
    reg = registry or build_default_tool_registry()
    plan_sha = hash_research_plan(plan)
    expected_brief_sha = hash_research_brief(brief)

    errors: list[str] = []
    warnings: list[str] = []
    checks_passed: list[str] = []
    missing_deps: list[str] = []
    output_conflicts: list[str] = []
    contract_issues: list[str] = []
    tool_blockers: list[str] = []
    missing_dataset_blockers: list[str] = []
    cycles: list[list[str]] = []

    if plan.brief_id != brief.brief_id:
        errors.append(f"plan.brief_id {plan.brief_id!r} != brief.brief_id {brief.brief_id!r}")
    if plan.brief_sha256 != expected_brief_sha:
        errors.append("plan.brief_sha256 does not match the supplied ResearchBrief")
    else:
        checks_passed.append("brief_hash_verified")

    # 1. Unique task IDs.
    raw_ids = [t.task_id for t in plan.tasks]
    if len(raw_ids) != len(set(raw_ids)):
        seen: set[str] = set()
        dups = sorted({tid for tid in raw_ids if tid in seen or seen.add(tid)})  # type: ignore[func-returns-value]
        errors.append(f"duplicate task_id values: {', '.join(dups)}")
    else:
        checks_passed.append("unique_task_ids")

    tasks_by_id: dict[str, ResearchTask] = {t.task_id: t for t in plan.tasks}
    task_id_set = set(tasks_by_id.keys())

    # 2. Dependency existence & topological sort with parallel wave grouping.
    in_degree: dict[str, int] = {tid: 0 for tid in tasks_by_id}
    dependents: dict[str, list[str]] = defaultdict(list)
    deps_map: dict[str, list[str]] = {}
    for task in plan.tasks:
        valid_deps: list[str] = []
        for dep in task.dependencies:
            if dep.task_id not in task_id_set:
                missing_deps.append(f"{task.task_id} -> {dep.task_id}")
                errors.append(f"task {task.task_id!r} depends on unknown task {dep.task_id!r}")
            elif dep.task_id == task.task_id:
                cycles.append([task.task_id, task.task_id])
                errors.append(f"task {task.task_id!r} has a self-dependency")
            else:
                valid_deps.append(dep.task_id)
                dependents[dep.task_id].append(task.task_id)
                in_degree[task.task_id] += 1
        deps_map[task.task_id] = valid_deps

    if not missing_deps:
        checks_passed.append("dependencies_exist")

    topo_order: list[str] = []
    parallel_stages: list[list[str]] = []
    current_layer = sorted(tid for tid, deg in in_degree.items() if deg == 0)
    queue = deque(current_layer)
    while queue:
        stage = sorted(queue)
        queue.clear()
        parallel_stages.append(stage)
        next_nodes: list[str] = []
        for tid in stage:
            topo_order.append(tid)
            for child in sorted(dependents.get(tid, [])):
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    next_nodes.append(child)
        queue.extend(sorted(set(next_nodes)))

    remaining = task_id_set - set(topo_order)
    if remaining:
        found = _find_cycle_nodes(raw_ids, deps_map, remaining)
        cycles.extend(found)
        errors.append(f"dependency cycle detected involving: {sorted(remaining)}")
    elif not cycles:
        checks_passed.append("acyclic_dag")

    # 3. Output ownership conflicts.
    output_owners: dict[str, list[str]] = defaultdict(list)
    for task in plan.tasks:
        for out in task.expected_outputs:
            output_owners[out].append(task.task_id)
    for out_path, owners in sorted(output_owners.items()):
        if len(owners) > 1:
            msg = f"conflicting output ownership for {out_path!r}: {sorted(owners)}"
            output_conflicts.append(msg)
            errors.append(msg)
    if not output_conflicts:
        checks_passed.append("unique_output_ownership")

    # 4. Input/output artifact contracts across DAG order (and any cyclic nodes).
    available_inputs = set(brief.available_datasets) | set(brief.supplied_references)
    produced_by_order: set[str] = set()
    for tid in topo_order:
        task = tasks_by_id[tid]
        for inp in task.input_artifacts:
            if inp not in available_inputs and inp not in produced_by_order:
                contract_issues.append(f"task {tid!r} requires undeclared input artifact {inp!r}")
        for out in task.expected_outputs:
            produced_by_order.add(out)
    all_outputs = {out for t in plan.tasks for out in t.expected_outputs}
    for tid in sorted(remaining):
        task = tasks_by_id[tid]
        for inp in task.input_artifacts:
            if inp not in available_inputs and inp not in all_outputs:
                contract_issues.append(f"task {tid!r} requires undeclared input artifact {inp!r}")
    if contract_issues:
        warnings.extend(contract_issues)
    else:
        checks_passed.append("artifact_contracts_satisfied")

    # 5. Tool gates, dataset blockers, and task readiness classification.
    ready_tasks: list[str] = []
    blocked_tasks: list[str] = []
    awaiting_approval_tasks: list[str] = []
    pending_tasks: list[str] = []

    for task in plan.tasks:
        task_blocked = False
        if task.requires_dataset and not brief.available_datasets:
            msg = f"task {task.task_id!r} requires a dataset, but brief.available_datasets is empty"
            missing_dataset_blockers.append(msg)
            warnings.append(msg)
            task_blocked = True

        if task.required_capability is not None:
            selection, _gap = select_tool_for_task(
                registry=reg,
                task_id=task.task_id,
                required_capability=task.required_capability,
                input_formats=task.required_input_formats,
                output_formats=task.expected_output_formats,
                gpu_allowed=brief.compute_limits.gpu_required,
                network_allowed=task.requires_network,
            )
            if selection.selection_status != "approved_executable":
                msg = (
                    f"task {task.task_id!r} capability {task.required_capability!r}: "
                    f"{selection.selection_status}"
                )
                tool_blockers.append(msg)
                warnings.append(msg)
                task_blocked = True
        elif task.tool_selection and task.tool_selection.selection_status == "approved_executable":
            # Verify claimed approved tool is genuinely approved in registry.
            tid_tool = task.tool_selection.selected_tool_id
            try:
                verdict = reg.evaluate(tid_tool or "")
                if not verdict.approved_for_activation:
                    msg = (
                        f"task {task.task_id!r} claims approved tool {tid_tool!r}, "
                        "which is NOT approved in ToolRegistry"
                    )
                    tool_blockers.append(msg)
                    errors.append(msg)
                    task_blocked = True
            except KeyError:
                msg = f"task {task.task_id!r} references unknown tool {tid_tool!r}"
                tool_blockers.append(msg)
                errors.append(msg)
                task_blocked = True

        has_deps = bool(task.dependencies)
        if task_blocked:
            blocked_tasks.append(task.task_id)
        elif task.requires_human_approval and not has_deps:
            awaiting_approval_tasks.append(task.task_id)
        elif not has_deps:
            ready_tasks.append(task.task_id)
        elif task.requires_human_approval:
            awaiting_approval_tasks.append(task.task_id)
        else:
            pending_tasks.append(task.task_id)

    if not errors:
        checks_passed.append("plan_structurally_valid")

    return ResearchPlanValidation(
        plan_id=plan.plan_id,
        plan_sha256=plan_sha,
        valid=not errors,
        topological_order=topo_order,
        parallel_stages=parallel_stages,
        ready_tasks=sorted(ready_tasks),
        blocked_tasks=sorted(blocked_tasks),
        awaiting_approval_tasks=sorted(awaiting_approval_tasks),
        pending_tasks=sorted(pending_tasks),
        cycles=cycles,
        missing_dependencies=missing_deps,
        output_conflicts=output_conflicts,
        contract_issues=contract_issues,
        tool_blockers=tool_blockers,
        missing_dataset_blockers=missing_dataset_blockers,
        checks_passed=checks_passed,
        errors=errors,
        warnings=warnings,
    )


def create_plan_approval(
    *,
    plan: ResearchPlan,
    brief: ResearchBrief,
    approver: str,
    approved: bool,
    rationale: str,
    approval_mode: str = "human",
) -> PlanApprovalRecord:
    """Create a hash-bound approval record for a specific brief and plan revision."""
    if not approver.strip():
        raise ValueError("approver identity cannot be empty")
    return PlanApprovalRecord(
        plan_id=plan.plan_id,
        plan_sha256=hash_research_plan(plan),
        brief_sha256=hash_research_brief(brief),
        approved=approved,
        approved_by=approver.strip(),
        approval_mode=approval_mode,  # type: ignore[arg-type]
        approved_at_utc=datetime.now(timezone.utc).isoformat(),
        is_synthetic=brief.is_synthetic or plan.is_synthetic,
        rationale=rationale,
    )


def verify_plan_approval(
    approval: PlanApprovalRecord,
    *,
    plan: ResearchPlan,
    brief: ResearchBrief,
) -> tuple[bool, list[str]]:
    """Verify approval still matches the exact brief and plan hashes."""
    issues: list[str] = []
    if not approval.approved:
        issues.append("approval record is not approved (approved=False)")
    if approval.plan_id != plan.plan_id:
        issues.append("approval plan_id does not match plan")
    if approval.brief_sha256 != hash_research_brief(brief):
        issues.append("brief changed since approval (brief_sha256 mismatch)")
    if approval.plan_sha256 != hash_research_plan(plan):
        issues.append("plan changed since approval (plan_sha256 mismatch)")
    if not (brief.is_synthetic or plan.is_synthetic) and approval.approval_mode != "human":
        issues.append("non-synthetic plans require approval_mode='human'")
    return not issues, issues


def _attach_tool_selection(
    task: ResearchTask,
    *,
    registry: ToolRegistry,
    brief: ResearchBrief,
    gaps: list[ToolGapProposal],
) -> ResearchTask:
    if task.required_capability is None:
        return task
    selection, gap = select_tool_for_task(
        registry=registry,
        task_id=task.task_id,
        required_capability=task.required_capability,
        input_formats=task.required_input_formats,
        output_formats=task.expected_output_formats,
        gpu_allowed=brief.compute_limits.gpu_required,
        network_allowed=task.requires_network,
    )
    if gap is not None:
        gaps.append(gap)
    new_status = task.status
    if selection.selection_status != "approved_executable":
        new_status = "blocked"
    elif task.requires_human_approval:
        new_status = "awaiting_approval"
    elif not task.dependencies:
        new_status = "ready"
    return task.model_copy(update={"tool_selection": selection, "status": new_status})


def build_deterministic_research_plan(
    brief: ResearchBrief,
    *,
    plan_id: str | None = None,
    registry: ToolRegistry | None = None,
) -> ResearchPlan:
    """Build a standard, dependency-aware multi-tool research plan for any ``ResearchBrief``."""
    reg = registry or build_default_tool_registry()
    effective_plan_id = plan_id or f"plan-{brief.brief_id}"
    gaps: list[ToolGapProposal] = []

    raw_tasks = [
        ResearchTask(
            task_id="lit_discovery",
            title="Literature discovery and scoping",
            category="literature_discovery",
            description=f"Search free open literature for: {brief.research_question}",
            rationale="Ground hypotheses and methods in published open-access works.",
            required_capability="literature_search",
            required_input_formats=["http_query"],
            expected_output_formats=["json"],
            expected_outputs=["artifacts/literature_candidates.json"],
            requires_network=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=5),
        ),
        ResearchTask(
            task_id="evidence_extraction",
            title="PDF parsing and quote-locator verification",
            category="evidence_extraction",
            description="Parse supplied PDFs offline and verify candidate quotes with locators.",
            rationale=(
                "Prevent unverified claims or hallucinated citations entering downstream work."
            ),
            required_capability="pdf_text_extraction",
            required_input_formats=["pdf"],
            expected_output_formats=["json"],
            expected_outputs=["paper/structured_paper.json"],
            resource_estimate=ResourceEstimate(cpu_cores=2, memory_mb=512, estimated_minutes=3),
        ),
        ResearchTask(
            task_id="dataset_audit",
            title="Dataset discovery and licence verification",
            category="dataset_discovery_licensing",
            description="Verify dataset availability, licence, zero-cost access, and SHA-256.",
            rationale="Enforce ZERO_COST_POLICY.md and separate code vs. data licences.",
            expected_outputs=["dataset_license_audit.json"],
            requires_dataset=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=3),
        ),
        ResearchTask(
            task_id="data_quality",
            title="Data quality and provenance check",
            category="data_quality_provenance",
            description="Check row counts, missingness, schema, target encoding, and hash.",
            rationale="Catch silent data drift or corrupt files before modelling.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="dataset_audit", reason="Dataset licence must clear before inspection."
                )
            ],
            input_artifacts=["dataset_license_audit.json"],
            expected_outputs=["artifacts/data_quality_report.json"],
            requires_dataset=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=512, estimated_minutes=2),
        ),
        ResearchTask(
            task_id="methodology_selection",
            title="Methodology and hypothesis formulation",
            category="methodology_selection",
            description="Formulate candidate methodology linking claims, methods, and metrics.",
            rationale="Keep hypotheses and tolerances explicit before execution.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="lit_discovery", reason="Requires prior literature context."
                ),
                ResearchTaskDependency(
                    task_id="evidence_extraction", reason="Requires verified source evidence."
                ),
            ],
            input_artifacts=[
                "artifacts/literature_candidates.json",
                "paper/structured_paper.json",
            ],
            expected_outputs=["artifacts/methodology_spec.json"],
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=5),
        ),
        ResearchTask(
            task_id="tool_discovery",
            title="Scientific tool discovery and gap audit",
            category="tool_discovery",
            description="Match methodology requirements against audited ToolRegistry manifests.",
            rationale="Ensure every tool passes licence, zero-cost, security, and test gates.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="methodology_selection", reason="Requires chosen methods."
                )
            ],
            input_artifacts=["artifacts/methodology_spec.json"],
            expected_outputs=["artifacts/tool_selection_audit.json"],
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=2),
        ),
        ResearchTask(
            task_id="experiment_prep",
            title="Freeze experiment specification and manifest",
            category="experiment_preparation",
            description="Construct frozen ExecutionManifest with pinned hashes and limits.",
            rationale="Guarantee human-inspectable reproducibility prior to execution.",
            dependencies=[
                ResearchTaskDependency(task_id="data_quality", reason="Requires audited data."),
                ResearchTaskDependency(
                    task_id="tool_discovery", reason="Requires verified tool selections."
                ),
            ],
            input_artifacts=[
                "artifacts/data_quality_report.json",
                "artifacts/tool_selection_audit.json",
            ],
            expected_outputs=["execution_manifest.json"],
            requires_human_approval=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=2),
        ),
        ResearchTask(
            task_id="independent_validation",
            title="Independent deterministic evaluation",
            category="independent_validation",
            description="Recompute target metrics independently from raw outputs and check hash.",
            rationale="LLM or runner self-reports are never the final correctness authority.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="experiment_prep", reason="Requires approved frozen manifest."
                )
            ],
            input_artifacts=["execution_manifest.json"],
            expected_outputs=["independent_evaluation.json"],
            requires_human_approval=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=512, estimated_minutes=2),
        ),
        ResearchTask(
            task_id="scientific_reporting",
            title="Generate transparent research report",
            category="scientific_reporting",
            description="Emit JSON/Markdown report preserving limitations and provenance.",
            rationale="Provide auditable documentation separating claims from verified results.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="independent_validation",
                    reason="Report must reflect independently verified outcomes.",
                )
            ],
            input_artifacts=["independent_evaluation.json"],
            expected_outputs=["reports/research_report.md"],
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=2),
        ),
    ]

    attached = [_attach_tool_selection(t, registry=reg, brief=brief, gaps=gaps) for t in raw_tasks]

    return ResearchPlan(
        plan_id=effective_plan_id,
        brief_id=brief.brief_id,
        brief_sha256=hash_research_brief(brief),
        is_synthetic=brief.is_synthetic,
        title=f"Research Plan: {brief.objective}",
        summary=(
            f"Dependency-aware {len(attached)}-task research plan for domain "
            f"{brief.domain}/{brief.subdiscipline} with {len(gaps)} tool gap(s) flagged."
        ),
        planner_source="deterministic_template",
        tasks=attached,
        tool_gaps=gaps,
        total_resource_estimate=_aggregate_resources(attached),
        assumptions=[
            "Zero-cost policy enforced (budget_usd=0.0).",
            "No tool is auto-installed or executed without human approval.",
        ],
        uncertainties=list(brief.unresolved_questions),
        unresolved_questions=list(brief.unresolved_questions),
        provenance_notes=[f"Generated deterministically from brief {brief.brief_id!r}."],
        created_at_utc=datetime.now(timezone.utc).isoformat(),
    )


def build_case_a_research_brief_and_plan(
    *,
    registry: ToolRegistry | None = None,
) -> tuple[ResearchBrief, ResearchPlan]:
    """Create the provisional (unfrozen, unexecuted) Case A brief and candidate plan.

    Grounded strictly in ``docs/CASE_A_PREFLIGHT_REPORT.md`` for PLOS ONE
    ``10.1371/journal.pone.0353489`` without altering its findings or running R.
    """
    reg = registry or build_default_tool_registry()
    brief = ResearchBrief(
        brief_id="case-a-plos-0353489",
        research_question=(
            "Can the reported penalized logistic regression findings (provisional primary "
            "metric: elastic-net Brier score = 0.012) in PLOS ONE 10.1371/journal.pone.0353489 "
            "be independently reproduced under documented zero-cost, leakage-transparent rules?"
        ),
        domain="biomedical_statistics",
        subdiscipline="clinical_risk_prediction",
        objective=(
            "Complete pre-execution audit, isolated R environment preparation, independent "
            "Brier-score verification, and leakage-free supplementary threshold analysis."
        ),
        expected_contribution=(
            "Transparent reproducibility audit separating original reported findings from "
            "a leakage-free supplementary evaluation."
        ),
        existing_knowledge=[
            "Preflight report: docs/CASE_A_PREFLIGHT_REPORT.md",
            "Approval packet: docs/CASE_A_APPROVAL_PACKET.md (all decisions pending).",
            "Youden threshold is optimized on y_test in author script L176-L179 & L228-L249.",
            "cv.glmnet omits foldid (L189-L195, L335; defaults to unstratified random folds).",
            "Stability threshold uses >= pi_star (0.70) at L445-L447 vs paper 'exceeds' (>).",
            "R Script.R hard-codes Windows ROOT path (L67) and calls install.packages() (L32).",
            "UCI WDBC and author data.csv match on 569x32 cells; "
            "data.csv has trailing <empty_col_32>.",
        ],
        supplied_references=[
            "doi:10.1371/journal.pone.0353489",
            "https://github.com/francisokyeregh/breast-cancer-penalized-logistic-regression@788f6280c2bc823d55885b0044ba18a564e24ef1",
        ],
        available_datasets=["doi:10.24432/C5DW2B"],
        available_resources=[
            "local_cpu",
            "openjdk_21",
            "opendataloader_pdf_2.7.0",
            "r_static_analyzer_builtin",
            "dataset_auditor_builtin",
        ],
        constraints=[
            "Zero paid APIs, no KYC, no cloud billing.",
            "Do not modify original author script silently.",
            "Do not execute R until isolated environment and human approval are ready.",
        ],
        budget_usd=0.0,
        verification_standards=[
            "Original PDF SHA-256 bound to StructuredPaper.",
            "Independent Python/evaluator Brier score recomputation from raw predictions.",
        ],
        is_synthetic=False,
        unresolved_questions=[
            "Confirm acceptance of provisional target (Elastic-Net Brier = 0.012 ± 0.0005).",
            "Decide whether to report nested-CV Youden threshold alongside original results.",
            "Pin exact R 4.5.x and glmnet/rsample/pROC versions without auto-install.",
        ],
    )
    gaps: list[ToolGapProposal] = []
    tasks = [
        ResearchTask(
            task_id="case_a_paper_verify",
            title="Paper PDF & evidence verification",
            category="evidence_extraction",
            description=(
                "Parse official PLOS ONE PDF (SHA-256 acab478ab5...) offline and verify "
                "Table 1 (Brier=0.012) and Table 2 (stable count=22) locators."
            ),
            rationale="Anchor every requirement to immutable original PDF bytes.",
            required_capability="pdf_text_extraction",
            required_input_formats=["pdf"],
            expected_output_formats=["json"],
            expected_outputs=["paper/case_a_structured.json"],
            evidence_references=["doi:10.1371/journal.pone.0353489"],
            resource_estimate=ResourceEstimate(cpu_cores=2, memory_mb=512, estimated_minutes=2),
        ),
        ResearchTask(
            task_id="case_a_dataset_verify",
            title="UCI WDBC dataset provenance & schema audit",
            category="dataset_discovery_licensing",
            description=(
                "Independently audit official UCI WDBC (CC BY 4.0) and compare cell-by-cell "
                "against author data.csv (flagging trailing empty column without hiding it)."
            ),
            rationale="Keep dataset licence and provenance distinct from code licence.",
            required_capability="dataset_audit",
            required_input_formats=["csv"],
            expected_output_formats=["json"],
            input_artifacts=["doi:10.24432/C5DW2B"],
            expected_outputs=["dataset_license_audit.json"],
            requires_dataset=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=1),
        ),
        ResearchTask(
            task_id="case_a_r_static_audit",
            title="Static R code & dependency inspection",
            category="evidence_extraction",
            description=(
                "Run r_lexical_static_v1 on pinned R Script.R (no Rscript execution) to extract "
                "packages, seeds, CV calls, Youden y_test refs, hardcoded paths, and auto-install."
            ),
            rationale=(
                "Statically understand untrusted R research code and produce an unfabricated "
                "RDependencyManifest before preparing any execution environment."
            ),
            required_capability="r_static_analysis",
            required_input_formats=["r"],
            expected_output_formats=["json"],
            expected_outputs=["artifacts/r_static_audit.json"],
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=2),
        ),
        ResearchTask(
            task_id="case_a_method_review",
            title="Methodology & paper-to-R discrepancy review",
            category="methodology_selection",
            description=(
                "Reconcile verified paper quotes against static R findings: Youden y_test "
                "leakage, missing shared foldid, undocumented set.seed(42), >= vs > stability "
                "boundary, hardcoded Windows path, auto-install, unpinned versions, README diffs."
            ),
            rationale="Separate original author procedure from any corrected supplementary run.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="case_a_paper_verify", reason="Requires verified paper quotes."
                ),
                ResearchTaskDependency(
                    task_id="case_a_dataset_verify", reason="Requires verified dataset schema."
                ),
                ResearchTaskDependency(
                    task_id="case_a_r_static_audit",
                    reason="Requires static R findings and dependency manifest.",
                ),
            ],
            input_artifacts=[
                "paper/case_a_structured.json",
                "dataset_license_audit.json",
                "artifacts/r_static_audit.json",
            ],
            expected_outputs=["artifacts/case_a_methodology_review.json"],
            requires_human_approval=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=10),
        ),
        ResearchTask(
            task_id="case_a_r_env_prep",
            title="Isolated R 4.5.x environment preparation",
            category="experiment_preparation",
            description=(
                "Design pinned, offline-reproducible R environment (no install.packages()) "
                "with controlled ROOT path wrapper."
            ),
            rationale="Avoid mutating host R installation or running untrusted auto-installs.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="case_a_method_review",
                    reason="Requires human sign-off on wrapper boundaries.",
                )
            ],
            required_capability="r_isolated_execution",
            input_artifacts=["artifacts/case_a_methodology_review.json"],
            expected_outputs=["artifacts/r_environment_manifest.json"],
            requires_human_approval=True,
            resource_estimate=ResourceEstimate(
                cpu_cores=2, memory_mb=2048, storage_mb=1500, estimated_minutes=15
            ),
        ),
        ResearchTask(
            task_id="case_a_brier_eval",
            title="Independent Brier-score verification",
            category="independent_validation",
            description=(
                "Independently recompute Elastic-Net Brier score from raw test predictions and "
                "compare against provisional target 0.012 ± 0.0005."
            ),
            rationale="Threshold-independent metric unaffected by Youden y_test leakage.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="case_a_r_env_prep",
                    reason="Requires approved isolated execution outputs.",
                )
            ],
            input_artifacts=["artifacts/r_environment_manifest.json"],
            expected_outputs=["artifacts/case_a_brier_evaluation.json"],
            requires_human_approval=True,
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=512, estimated_minutes=2),
        ),
        ResearchTask(
            task_id="case_a_leakage_free_supp",
            title="Leakage-free supplementary threshold analysis",
            category="simulation_execution_planning",
            description=(
                "Plan separate supplementary evaluation choosing Youden threshold via training "
                "CV / nested split, reported alongside (never replacing) original outputs."
            ),
            rationale="Quantify optimistic bias caused by y_test threshold selection.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="case_a_brier_eval",
                    reason="Run only after baseline reproduction evaluation.",
                )
            ],
            input_artifacts=["artifacts/case_a_brier_evaluation.json"],
            expected_outputs=["artifacts/case_a_supplementary_eval.json"],
            requires_human_approval=True,
            resource_estimate=ResourceEstimate(cpu_cores=2, memory_mb=1024, estimated_minutes=10),
        ),
        ResearchTask(
            task_id="case_a_report",
            title="Transparent Case A audit & reproduction report",
            category="scientific_reporting",
            description=(
                "Publish final report clearly distinguishing original vs supplementary runs, "
                "all discrepancies, source hashes, and limitations."
            ),
            rationale="Maintain full scientific transparency and provenance.",
            dependencies=[
                ResearchTaskDependency(
                    task_id="case_a_leakage_free_supp",
                    reason="Wait for both baseline and supplementary evaluations.",
                )
            ],
            input_artifacts=["artifacts/case_a_supplementary_eval.json"],
            expected_outputs=["reports/case_a_final_report.md"],
            resource_estimate=ResourceEstimate(cpu_cores=1, memory_mb=256, estimated_minutes=3),
        ),
    ]

    attached = [_attach_tool_selection(t, registry=reg, brief=brief, gaps=gaps) for t in tasks]
    plan = ResearchPlan(
        plan_id="plan-case-a-plos-0353489-provisional",
        brief_id=brief.brief_id,
        brief_sha256=hash_research_brief(brief),
        is_synthetic=False,
        title="Provisional Case A Workflow: PLOS ONE 10.1371/journal.pone.0353489",
        summary=(
            "Provisional pre-execution plan anchored to docs/CASE_A_PREFLIGHT_REPORT.md. "
            "Target NOT frozen; no R code executed."
        ),
        planner_source="deterministic_template",
        tasks=attached,
        tool_gaps=gaps,
        total_resource_estimate=_aggregate_resources(attached),
        assumptions=[
            "Findings preserved verbatim from docs/CASE_A_PREFLIGHT_REPORT.md.",
            "No target frozen until human review approves provisional Brier = 0.012 ± 0.0005.",
        ],
        uncertainties=list(brief.unresolved_questions),
        unresolved_questions=list(brief.unresolved_questions),
        provenance_notes=[
            "PDF SHA-256: acab478ab5f567ca00bef434d6af7a7b1d28384e01877d5bf51cde7289485f3d",
            "Repo SHA: 788f6280c2bc823d55885b0044ba18a564e24ef1",
            "UCI WDBC SHA-256: d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a",
        ],
        created_at_utc=datetime.now(timezone.utc).isoformat(),
    )
    return brief, plan


def generate_candidate_plan_with_provider(
    brief: ResearchBrief,
    provider: ModelProvider,
    *,
    registry: ToolRegistry | None = None,
) -> tuple[ResearchPlan, ResearchPlanValidation]:
    """Request an untrusted candidate plan from a ``ModelProvider`` and validate it strictly.

    The model cannot self-approve plans, mark tools ``approved_executable`` without
    registry verification, or bypass DAG/zero-cost validation.
    """
    reg = registry or build_default_tool_registry()
    prompt = (
        "Produce a JSON ResearchPlan matching the Scientist Bot schema for this brief.\n"
        "Do NOT approve execution or invent citations.\n"
        f"BRIEF:\n{json.dumps(brief.model_dump(), indent=2, sort_keys=True)}"
    )
    response = provider.complete(
        CompletionRequest(
            prompt=prompt,
            system_prompt=(
                "You are a scientific planning assistant. Output JSON only. "
                "Your output is untrusted candidate content subject to deterministic validation."
            ),
            json_schema=ResearchPlan.model_json_schema(),
            temperature=0.0,
        )
    )
    try:
        raw_payload = json.loads(response.text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model provider returned malformed JSON plan: {exc}") from exc

    candidate = ResearchPlan.model_validate(raw_payload)
    # Force untrusted planner attribution and re-evaluate every tool against ToolRegistry.
    gaps = list(candidate.tool_gaps)
    sanitized_tasks: list[ResearchTask] = []
    for task in candidate.tasks:
        # Strip any model-supplied approved_executable claim and verify via ToolRegistry.
        clean_task = task.model_copy(
            update={"tool_selection": None, "status": "pending_dependencies"}
        )
        clean_task = _attach_tool_selection(clean_task, registry=reg, brief=brief, gaps=gaps)
        sanitized_tasks.append(clean_task)

    sanitized_plan = candidate.model_copy(
        update={
            "planner_source": "ollama_candidate",
            "brief_id": brief.brief_id,
            "brief_sha256": hash_research_brief(brief),
            "tasks": sanitized_tasks,
            "tool_gaps": gaps,
            "total_resource_estimate": _aggregate_resources(sanitized_tasks),
        }
    )
    validation = validate_research_plan(sanitized_plan, brief, registry=reg)
    return sanitized_plan, validation
