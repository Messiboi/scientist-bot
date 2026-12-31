"""Transparent Markdown report renderer for Scientist Bot final reports."""

from __future__ import annotations

from scientist_bot.schemas.report import FinalReport, IndependentEvaluation


def render_markdown_report(
    report: FinalReport,
    evaluation: IndependentEvaluation,
) -> str:
    """Render a concise, auditable Markdown summary from verified JSON contracts."""
    banner = (
        f"> **SYNTHETIC DEMONSTRATION** — {report.disclaimer}\n"
        if report.is_synthetic
        else f"> **NOTE** — {report.disclaimer}\n"
    )
    lines = [
        f"# Scientist Bot Run Report: `{report.run_id}`",
        "",
        banner.strip(),
        "",
        "## Summary",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Run ID | `{report.run_id}` |",
        f"| Run Kind | `{report.run_kind}` |",
        f"| Synthetic | `{report.is_synthetic}` |",
        f"| Experiment | `{report.selected_experiment}` |",
        f"| Execution Status | `{report.execution_status}` |",
        f"| Target Metric | `{report.metric_name}` |",
        f"| Frozen Target Value | `{report.paper_target_value}` |",
        f"| Runner-Reported Value | `{report.achieved_value}` |",
        f"| Independently Computed Value | `{report.independently_computed_value}` |",
        f"| Verdict | **`{report.comparison.verdict}`** |",
        f"| Calculation | `{report.comparison.calculation}` |",
        "",
        "## Independent Evaluation",
        "",
        f"- Evaluator: `{evaluation.evaluator_name}`",
        f"- Runner matches independent recomputation: `{evaluation.runner_matches_independent}`",
        f"- Explanation: {evaluation.comparison.explanation}",
    ]
    if evaluation.additional_metrics:
        lines.append("- Additional independently computed metrics:")
        for key in sorted(evaluation.additional_metrics):
            lines.append(f"  - `{key}`: `{evaluation.additional_metrics[key]:.8f}`")

    lines.extend(
        [
            "",
            "## Evidence & Provenance Artifacts",
            "",
            f"- Target contract: `{report.artifacts.target_contract}`",
            f"- Configuration audit: `{report.artifacts.configuration_audit}`",
            f"- Dataset/licence audit: `{report.artifacts.dataset_license_audit}`",
            f"- Execution manifest: `{report.artifacts.execution_manifest}`",
            f"- Approval record: `{report.artifacts.approval_record}`",
            f"- Execution result: `{report.artifacts.execution_result}`",
            f"- Execution log: `{report.artifacts.execution_log}`",
            f"- Metric artifact: `{report.artifacts.metric_artifact}`",
            f"- Independent evaluation: `{report.artifacts.independent_evaluation}`",
            f"- Provenance ledger: `{report.artifacts.provenance_ledger}`",
            f"- Script SHA-256: `{report.artifacts.script_sha256}`",
        ]
    )

    if report.assumptions:
        lines.extend(["", "## Recorded Assumptions", ""])
        for item in report.assumptions:
            lines.append(
                f"- **{item.setting}** (`{item.value_used}`): {item.rationale} "
                f"(impact: {item.impact})"
            )

    if report.warnings:
        lines.extend(["", "## Warnings", ""])
        for warning in report.warnings:
            lines.append(f"- {warning}")

    lines.extend(["", f"_Generated at {report.generated_at_utc}_", ""])
    return "\n".join(lines)
