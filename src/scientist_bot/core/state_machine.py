"""Deterministic orchestrator state machine for Scientist Bot runs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class WorkflowState(str, Enum):
    """Lifecycle states of a scientific reproduction or synthetic validation run."""

    CREATED = "created"
    PAPER_INGESTED = "paper_ingested"
    TARGET_FROZEN = "target_frozen"
    REPO_INSPECTED = "repo_inspected"
    CONFIG_AUDITED = "config_audited"
    DATASET_AUDITED = "dataset_audited"
    PLAN_READY = "plan_ready"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    EXECUTING = "executing"
    EXECUTED = "executed"
    VERIFIED = "verified"
    REPORTED = "reported"
    BLOCKED = "blocked"
    FAILED = "failed"


_ALLOWED_TRANSITIONS: dict[WorkflowState, frozenset[WorkflowState]] = {
    WorkflowState.CREATED: frozenset(
        {WorkflowState.PAPER_INGESTED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.PAPER_INGESTED: frozenset(
        {WorkflowState.TARGET_FROZEN, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.TARGET_FROZEN: frozenset(
        {WorkflowState.REPO_INSPECTED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.REPO_INSPECTED: frozenset(
        {WorkflowState.CONFIG_AUDITED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.CONFIG_AUDITED: frozenset(
        {WorkflowState.DATASET_AUDITED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.DATASET_AUDITED: frozenset(
        {WorkflowState.PLAN_READY, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.PLAN_READY: frozenset(
        {WorkflowState.AWAITING_APPROVAL, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.AWAITING_APPROVAL: frozenset(
        {WorkflowState.APPROVED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.APPROVED: frozenset(
        {WorkflowState.EXECUTING, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.EXECUTING: frozenset(
        {WorkflowState.EXECUTED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.EXECUTED: frozenset(
        {WorkflowState.VERIFIED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.VERIFIED: frozenset(
        {WorkflowState.REPORTED, WorkflowState.BLOCKED, WorkflowState.FAILED}
    ),
    WorkflowState.REPORTED: frozenset(),
    WorkflowState.BLOCKED: frozenset(),
    WorkflowState.FAILED: frozenset(),
}


class InvalidTransitionError(ValueError):
    """Raised when a workflow attempts a disallowed state transition."""


@dataclass(frozen=True)
class StateTransition:
    """Immutable audit entry for a state transition."""

    from_state: WorkflowState
    to_state: WorkflowState
    timestamp_utc: str
    reason: str


@dataclass
class RunStateMachine:
    """Enforces sequential, approval-gated workflow transitions."""

    current: WorkflowState = WorkflowState.CREATED
    history: list[StateTransition] = field(default_factory=list)

    def transition(self, target: WorkflowState, *, reason: str = "") -> StateTransition:
        """Advance to ``target`` if permitted, recording the transition."""
        allowed = _ALLOWED_TRANSITIONS[self.current]
        if target not in allowed:
            raise InvalidTransitionError(
                f"invalid transition from {self.current.value!r} to {target.value!r}"
            )
        entry = StateTransition(
            from_state=self.current,
            to_state=target,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            reason=reason,
        )
        self.history.append(entry)
        self.current = target
        return entry

    def to_history_dicts(self) -> list[dict[str, str]]:
        """Serialize transition history for inclusion in run manifests or reports."""
        return [
            {
                "from_state": item.from_state.value,
                "to_state": item.to_state.value,
                "timestamp_utc": item.timestamp_utc,
                "reason": item.reason,
            }
            for item in self.history
        ]
