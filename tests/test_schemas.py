"""Tests for typed scientific contracts and schema rejection rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from scientist_bot.schemas import (
    ApprovalRecord,
    CodeEvidence,
    DatasetLicenseAudit,
    ExecutionManifest,
    FinalReport,
    MetricComparison,
    PaperEvidence,
    ScientificConfigurationItem,
    ScientificRequirement,
    TargetContract,
)


def _sample_evidence() -> PaperEvidence:
    return PaperEvidence(quote="RMSE equals 0.35 on synthetic test data", locator="Table 1")


def test_target_contract_rejects_mismatched_synthetic_flags() -> None:
    with pytest.raises(ValidationError):
        TargetContract(
            run_kind="synthetic_demo",
            is_synthetic=False,
            status="blocked",
            selected_experiment="exp",
            contribution="c",
            result_location="loc",
            metric_name="rmse",
            metric_value="0.1",
            metric_definition="def",
            aggregation="single",
            selection_reason="test",
            blocked_reason="missing data",
        )


def test_target_contract_requires_unique_requirement_ids() -> None:
    req = ScientificRequirement(
        id="dup",
        category="metric",
        name="RMSE",
        value="0.35",
        evidence=_sample_evidence(),
    )
    with pytest.raises(ValidationError):
        TargetContract(
            status="ready",
            selected_experiment="exp",
            contribution="c",
            result_location="Table 1",
            metric_name="rmse",
            metric_value="0.35",
            metric_definition="root mean squared error",
            aggregation="single run",
            selection_reason="primary result",
            requirements=[req, req],
        )


def test_code_evidence_rejects_traversal() -> None:
    with pytest.raises(ValidationError):
        CodeEvidence(path="../secrets.py")


def test_config_item_requires_evidence_for_paper_value() -> None:
    with pytest.raises(ValidationError):
        ScientificConfigurationItem(
            id="lr",
            category="optimization",
            name="learning_rate",
            paper_value="0.001",
            code_evidence=CodeEvidence(path="train.py"),
            chosen_value="0.001",
            finding="match",
        )


def test_dataset_requiring_credentials_cannot_be_auto_approved() -> None:
    with pytest.raises(ValidationError):
        DatasetLicenseAudit(
            dataset_name="private_clinical",
            source_type="restricted",
            license_spdx="NOASSERTION",
            redistribution_allowed=False,
            requires_credentials=True,
            status="approved",
        )


def test_real_execution_rejects_non_human_approval() -> None:
    with pytest.raises(ValidationError):
        ApprovalRecord(
            run_id="real-001",
            run_kind="real_reproduction",
            approved=True,
            approved_by="bot",
            approval_mode="synthetic_auto_policy",
            approved_at_utc="2026-12-31T00:00:00+00:00",
            manifest_sha256="a" * 64,
            rationale="should fail",
        )


def test_ready_manifest_rejects_missing_hashes() -> None:
    with pytest.raises(ValidationError):
        ExecutionManifest(
            run_id="r1",
            status="ready",
            selected_experiment="exp",
            script_path="workspace/repo/run.py",
        )


def test_metric_comparison_rejects_match_when_not_comparable() -> None:
    with pytest.raises(ValidationError):
        MetricComparison(
            comparable=False,
            calculation="n/a",
            verdict="match",
            explanation="invalid",
        )


def test_synthetic_report_requires_explicit_disclaimer() -> None:
    with pytest.raises(ValidationError):
        FinalReport(
            run_id="s1",
            run_kind="synthetic_demo",
            is_synthetic=True,
            disclaimer="Real paper reproduction complete.",
            selected_experiment="exp",
            metric_name="rmse",
            paper_target_value="0.3",
            execution_status="succeeded",
            result_location={"description": "Table S1"},
            comparison={
                "comparable": True,
                "calculation": "0",
                "verdict": "match",
                "explanation": "ok",
            },
            baseline={"applicable": False, "applicability_explanation": "none"},
            artifacts={
                "execution_log": "logs/executor.log",
                "metric_artifact": "artifacts/metrics.json",
                "script_sha256": "b" * 64,
            },
            generated_at_utc="2026-12-31T00:00:00+00:00",
        )
