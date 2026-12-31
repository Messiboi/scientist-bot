"""Human-approval manager enforcing explicit gating before real research execution."""

from __future__ import annotations

from datetime import datetime, timezone

from scientist_bot.schemas.common import RunKind
from scientist_bot.schemas.execution import ApprovalRecord


class HumanApprovalManager:
    """Creates and verifies approval records for experiment executions.

    Policy:
    - Real reproductions and benchmark cases ALWAYS require explicit human approval.
    - Only Scientist Bot's built-in ``synthetic_demo`` may use ``synthetic_auto_policy``.
    """

    def record_human_approval(
        self,
        *,
        run_id: str,
        run_kind: RunKind,
        manifest_sha256: str,
        approver: str,
        approved: bool,
        rationale: str,
    ) -> ApprovalRecord:
        if not approver.strip():
            raise ValueError("approver identity cannot be empty")
        return ApprovalRecord(
            run_id=run_id,
            run_kind=run_kind,
            approved=approved,
            approved_by=approver.strip(),
            approval_mode="human",
            approved_at_utc=datetime.now(timezone.utc).isoformat(),
            manifest_sha256=manifest_sha256,
            rationale=rationale,
        )

    def record_synthetic_demo_approval(
        self,
        *,
        run_id: str,
        manifest_sha256: str,
    ) -> ApprovalRecord:
        """Issue an automatic policy record strictly for the built-in synthetic demo."""
        return ApprovalRecord(
            run_id=run_id,
            run_kind="synthetic_demo",
            approved=True,
            approved_by="scientist-bot-synthetic-policy",
            approval_mode="synthetic_auto_policy",
            approved_at_utc=datetime.now(timezone.utc).isoformat(),
            manifest_sha256=manifest_sha256,
            rationale=(
                "Built-in deterministic synthetic demonstration only; "
                "no untrusted repository code, network access, or GPU resources used."
            ),
        )
