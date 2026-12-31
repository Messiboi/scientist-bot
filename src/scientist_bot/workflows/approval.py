"""Human-approval manager enforcing explicit gating before real research execution."""

from __future__ import annotations

from datetime import datetime, timezone

from scientist_bot.schemas.common import RunKind
from scientist_bot.schemas.execution import (
    ApprovalRecord,
    ScientificApprovalDecision,
    ScientificApprovalPacket,
)


def build_pending_case_a_approval_packet() -> ScientificApprovalPacket:
    """Return the Case A approval packet with all three human decisions strictly ``pending``."""
    return ScientificApprovalPacket(
        packet_id="case-a-plos-0353489-approval-v1",
        study_doi="10.1371/journal.pone.0353489",
        paper_pdf_sha256="acab478ab5f567ca00bef434d6af7a7b1d28384e01877d5bf51cde7289485f3d",
        repository_url="https://github.com/francisokyeregh/breast-cancer-penalized-logistic-regression",
        repository_commit="788f6280c2bc823d55885b0044ba18a564e24ef1",
        dataset_doi="10.24432/C5DW2B",
        dataset_sha256="d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a",
        target_frozen=False,
        decisions=[
            ScientificApprovalDecision(
                decision_id="paper_reproduction_scope",
                title="Accept Case A PLOS ONE 10.1371/journal.pone.0353489 for reproduction audit",
                status="pending",
                evidence_references=[
                    "docs/CASE_A_PREFLIGHT_REPORT.md",
                    "docs/CASE_A_APPROVAL_PACKET.md",
                    "doi:10.1371/journal.pone.0353489",
                ],
                notes=(
                    "Keep original author procedure separate from any leakage-free supplementary "
                    "Youden threshold analysis."
                ),
            ),
            ScientificApprovalDecision(
                decision_id="primary_metric_and_tolerance",
                title=("Accept provisional primary metric (Elastic-Net Brier = 0.012 +- 0.0005)"),
                status="pending",
                evidence_references=[
                    "page:10:el:338:bbox:36.0,610.3,576.0,674.9",
                    "page:9:el:306:bbox:36.0,442.0,546.7,469.3",
                    "page:9:el:299:bbox:258.8,495.6,288.4,506.9 (PLOS parse: glyphs missing)",
                    "https://pmc.ncbi.nlm.nih.gov/articles/PMC13412056/pdf/ "
                    "(Section 4.4.1, Eq. 12, p. 9: Brier = (1/n) * sum((p_hat_i - y_i)^2))",
                    "R Script.R:L148",
                ],
                notes=(
                    "PMC-hosted copy corroborates Eq. 12 (not proven byte-identical to PLOS PDF). "
                    "Kept PENDING until explicit human visual confirmation and target freeze."
                ),
            ),
            ScientificApprovalDecision(
                decision_id="controlled_execution_scope",
                title="Approve isolated Docker R 4.5.x run (no auto-install, no network)",
                status="pending",
                evidence_references=[
                    "docs/DOCKER_ISOLATION_DESIGN.md",
                    "docker/case_a/runtime_manifest.json",
                    "R Script.R:L32 (auto install.packages must be disabled in derived copy)",
                    "R Script.R:L67 (hardcoded Windows ROOT must be overridden in derived copy)",
                ],
                notes=(
                    "Requires pinned rocker/r-ver:4.5.0@sha256:<digest> and explicit human review "
                    "of unresolved R package versions and derived-script diff."
                ),
            ),
        ],
        unresolved_blockers=[
            "Visual verification of Brier equation image on page 9 (el:299 extracted 'Brier =').",
            "All 10 R package versions unresolved (no renv.lock or sessionInfo.txt in repo).",
            "Docker image manifest digest for rocker/r-ver:4.5.0 (linux/arm64) not yet pinned.",
            "Derived execution wrapper diff (disable install.packages, override ROOT) unapproved.",
        ],
        created_at_utc="2026-12-31T09:25:00+00:00",
    )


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
