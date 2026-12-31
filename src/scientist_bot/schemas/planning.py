"""Typed schemas for cross-disciplinary research briefs, DAG plans, and tool gaps."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import SHA256Str

TaskCategory = Literal[
    "literature_discovery",
    "evidence_extraction",
    "hypothesis_generation",
    "dataset_discovery_licensing",
    "data_quality_provenance",
    "methodology_selection",
    "tool_discovery",
    "tool_adapter_proposal",
    "experiment_preparation",
    "simulation_execution_planning",
    "independent_validation",
    "scientific_reporting",
]

TaskStatus = Literal[
    "ready",
    "blocked",
    "awaiting_approval",
    "pending_dependencies",
    "completed",
    "failed",
]

ExecutionTarget = Literal["local_cpu", "local_gpu", "docker_cpu", "axonos_gpu_planned"]
ToolSelectionStatus = Literal["approved_executable", "candidate_inactive", "tool_gap"]


class ResourceEstimate(BaseModel):
    """Estimated compute, memory, storage, and accelerator needs for a task or plan."""

    model_config = ConfigDict(extra="forbid")

    cpu_cores: float = Field(default=1.0, ge=0.0)
    memory_mb: int = Field(default=256, ge=0)
    storage_mb: int = Field(default=100, ge=0)
    gpu_required: bool = False
    gpu_memory_mb: int = Field(default=0, ge=0)
    estimated_minutes: float = Field(default=1.0, ge=0.0)
    execution_target: ExecutionTarget = "local_cpu"
    notes: str = ""


class ResearchTaskDependency(BaseModel):
    """Directed edge declaring that a task depends on an upstream task."""

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)


class ToolSelection(BaseModel):
    """Deterministic tool-selection decision for one research task."""

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(..., min_length=1)
    required_capability: str = Field(..., min_length=1)
    selected_tool_id: str | None = None
    candidate_tool_ids: list[str] = Field(default_factory=list)
    selection_status: ToolSelectionStatus
    rationale: str = Field(..., min_length=1)
    blocking_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    citation_requirement: str | None = None

    @model_validator(mode="after")
    def validate_selection_consistency(self) -> ToolSelection:
        if self.selection_status == "approved_executable" and not self.selected_tool_id:
            raise ValueError("approved_executable selection requires selected_tool_id")
        if self.selection_status == "tool_gap" and self.selected_tool_id is not None:
            raise ValueError("tool_gap selection cannot set selected_tool_id")
        return self


class ToolGapProposal(BaseModel):
    """Structured proposal when no approved tool satisfies a required capability."""

    model_config = ConfigDict(extra="forbid")

    gap_id: str = Field(..., min_length=1)
    task_id: str = Field(..., min_length=1)
    missing_capability: str = Field(..., min_length=1)
    why_existing_insufficient: str = Field(..., min_length=1)
    proposed_adapter_name: str = Field(..., min_length=1)
    suggested_interface: str = Field(..., min_length=1)
    suggested_contracts: list[str] = Field(default_factory=list)
    required_licence_checks: list[str] = Field(default_factory=list)
    required_security_checks: list[str] = Field(default_factory=list)
    test_and_benchmark_requirements: list[str] = Field(default_factory=list)
    estimated_resources: ResourceEstimate = Field(default_factory=ResourceEstimate)
    requires_human_approval: bool = True

    @model_validator(mode="after")
    def enforce_human_approval(self) -> ToolGapProposal:
        if not self.requires_human_approval:
            raise ValueError("ToolGapProposal must always require human approval")
        return self


class ResearchTask(BaseModel):
    """One atomic, dependency-aware step in a scientific research plan."""

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    category: TaskCategory
    description: str = Field(..., min_length=1)
    rationale: str = Field(..., min_length=1)
    dependencies: list[ResearchTaskDependency] = Field(default_factory=list)
    required_capability: str | None = None
    required_input_formats: list[str] = Field(default_factory=list)
    expected_output_formats: list[str] = Field(default_factory=list)
    input_artifacts: list[str] = Field(default_factory=list)
    expected_outputs: list[str] = Field(default_factory=list)
    requires_human_approval: bool = False
    requires_dataset: bool = False
    requires_network: bool = False
    tool_selection: ToolSelection | None = None
    resource_estimate: ResourceEstimate = Field(default_factory=ResourceEstimate)
    evidence_references: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    status: TaskStatus = "pending_dependencies"


class ResearchBrief(BaseModel):
    """Structured input describing a scientific research question and constraints."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    brief_id: str = Field(..., min_length=1)
    research_question: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    subdiscipline: str = Field(default="general", min_length=1)
    objective: str = Field(..., min_length=1)
    expected_contribution: str = Field(..., min_length=1)
    existing_knowledge: list[str] = Field(default_factory=list)
    supplied_references: list[str] = Field(default_factory=list)
    available_datasets: list[str] = Field(default_factory=list)
    available_resources: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    budget_usd: float = Field(default=0.0, ge=0.0)
    compute_limits: ResourceEstimate = Field(
        default_factory=lambda: ResourceEstimate(
            cpu_cores=4.0,
            memory_mb=8192,
            storage_mb=5120,
            gpu_required=False,
            estimated_minutes=60.0,
            execution_target="local_cpu",
        )
    )
    verification_standards: list[str] = Field(default_factory=list)
    user_preferences: list[str] = Field(default_factory=list)
    restrictions: list[str] = Field(default_factory=list)
    is_synthetic: bool = False
    unresolved_questions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_zero_budget(self) -> ResearchBrief:
        if self.budget_usd != 0.0:
            raise ValueError(
                "Scientist Bot enforces a strict zero-cost policy: budget_usd must be 0.0"
            )
        return self


class ResearchPlan(BaseModel):
    """Frozen, inspectable DAG of research tasks, tool selections, and gaps."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    plan_id: str = Field(..., min_length=1)
    brief_id: str = Field(..., min_length=1)
    brief_sha256: SHA256Str
    is_synthetic: bool = False
    title: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    planner_source: Literal["deterministic_template", "ollama_candidate", "human_authored"]
    tasks: list[ResearchTask] = Field(..., min_length=1)
    tool_gaps: list[ToolGapProposal] = Field(default_factory=list)
    total_resource_estimate: ResourceEstimate = Field(default_factory=ResourceEstimate)
    assumptions: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    provenance_notes: list[str] = Field(default_factory=list)
    created_at_utc: str = Field(..., min_length=1)


class ResearchPlanValidation(BaseModel):
    """Deterministic validation result for a ``ResearchPlan`` DAG and tool gates."""

    model_config = ConfigDict(extra="forbid")

    plan_id: str = Field(..., min_length=1)
    plan_sha256: SHA256Str
    valid: bool
    topological_order: list[str] = Field(default_factory=list)
    parallel_stages: list[list[str]] = Field(default_factory=list)
    ready_tasks: list[str] = Field(default_factory=list)
    blocked_tasks: list[str] = Field(default_factory=list)
    awaiting_approval_tasks: list[str] = Field(default_factory=list)
    pending_tasks: list[str] = Field(default_factory=list)
    cycles: list[list[str]] = Field(default_factory=list)
    missing_dependencies: list[str] = Field(default_factory=list)
    output_conflicts: list[str] = Field(default_factory=list)
    contract_issues: list[str] = Field(default_factory=list)
    tool_blockers: list[str] = Field(default_factory=list)
    missing_dataset_blockers: list[str] = Field(default_factory=list)
    checks_passed: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PlanApprovalRecord(BaseModel):
    """Hash-bound approval record invalidated whenever brief or plan changes."""

    model_config = ConfigDict(extra="forbid")

    plan_id: str = Field(..., min_length=1)
    plan_sha256: SHA256Str
    brief_sha256: SHA256Str
    approved: bool
    approved_by: str = Field(..., min_length=1)
    approval_mode: Literal["human", "synthetic_auto_policy"]
    approved_at_utc: str = Field(..., min_length=1)
    is_synthetic: bool = False
    rationale: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def enforce_human_for_real_plans(self) -> PlanApprovalRecord:
        if not self.is_synthetic and self.approval_mode != "human":
            raise ValueError("non-synthetic research plans require explicit human approval")
        return self
