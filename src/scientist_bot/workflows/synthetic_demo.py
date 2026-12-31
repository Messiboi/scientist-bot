"""Deterministic SYNTHETIC scientific experiment demonstration.

IMPORTANT:
This workflow is explicitly SYNTHETIC and MUST NOT be presented as a real scientific
paper reproduction. It exists purely to verify Scientist Bot's end-to-end architecture:
contracts -> evidence verification -> reconciliation -> dataset/licence audit ->
frozen manifest -> policy approval -> controlled execution -> independent metric
recomputation -> SHA-256 provenance ledger -> transparent report.
"""

from __future__ import annotations

import csv
import io
import json
import math
import platform
import random
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from scientist_bot.adapters.execution_backend import LocalControlledBackend
from scientist_bot.adapters.paper_parser import LocalTextPaperParser
from scientist_bot.core.hashing import sha256_file
from scientist_bot.core.run_store import RunStore
from scientist_bot.core.state_machine import RunStateMachine, WorkflowState
from scientist_bot.schemas import (
    AssumptionRecord,
    BaselineComparison,
    CodeEvidence,
    ConfigurationAudit,
    DatasetLicenseAudit,
    ExecutionManifest,
    ExecutionPathStep,
    FinalReport,
    MetricExtractor,
    PaperEvidence,
    ProvenanceEntry,
    ProvenanceLedger,
    ReportArtifactReferences,
    ReportResultLocation,
    ResolvedInput,
    ScientificConfigurationItem,
    ScientificRequirement,
    TargetContract,
)
from scientist_bot.verification.evaluator import evaluate_ols_predictions
from scientist_bot.verification.validators import (
    ValidationReport,
    validate_run_directory,
    verify_code_evidence,
    verify_text_evidence,
)

from .approval import HumanApprovalManager
from .reporter import render_markdown_report

SYNTHETIC_DISCLAIMER = (
    "SYNTHETIC DEMONSTRATION ONLY — NOT A REAL SCIENTIFIC PAPER REPRODUCTION. "
    "Runs a deterministic ordinary least squares (OLS) linear regression on locally "
    "generated synthetic data to validate Scientist Bot's evidence, hashing, approval, "
    "independent evaluation, and provenance pipeline."
)

SYNTHETIC_SEED = 42
SYNTHETIC_N_SAMPLES = 60
SYNTHETIC_TRUE_SLOPE = 2.5
SYNTHETIC_TRUE_INTERCEPT = -1.2
SYNTHETIC_NOISE_STD = 0.35
SYNTHETIC_TOLERANCE = 1e-6

# Standalone deterministic OLS script run via LocalControlledBackend.
_SYNTHETIC_SCRIPT_SOURCE = '''"""Deterministic SYNTHETIC OLS fitting script (stdlib only)."""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path


def fit_ols(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Fit y = slope * x + intercept via closed-form ordinary least squares."""
    n = len(xs)
    x_mean = sum(xs) / n
    y_mean = sum(ys) / n
    sxx = sum((x - x_mean) ** 2 for x in xs)
    sxy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    slope = sxy / sxx
    intercept = y_mean - slope * x_mean
    return slope, intercept


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic SYNTHETIC OLS experiment.")
    parser.add_argument("--run-dir", required=True, help="Path to the run directory.")
    args = parser.parse_args()

    run_dir = Path(args.run_dir).resolve()
    input_csv = run_dir / "inputs" / "synthetic_observations.csv"
    predictions_csv = run_dir / "artifacts" / "predictions.csv"
    metrics_json = run_dir / "artifacts" / "metrics.json"
    predictions_csv.parent.mkdir(parents=True, exist_ok=True)

    ids: list[str] = []
    xs: list[float] = []
    ys: list[float] = []
    with input_csv.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            ids.append(row["id"])
            xs.append(float(row["x"]))
            ys.append(float(row["y"]))

    slope, intercept = fit_ols(xs, ys)
    preds = [slope * x + intercept for x in xs]

    with predictions_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "y_pred"])
        for row_id, y_pred in zip(ids, preds):
            writer.writerow([row_id, f"{y_pred:.12f}"])

    sse = sum((yt - yp) ** 2 for yt, yp in zip(ys, preds))
    rmse = math.sqrt(sse / len(ys))
    y_mean = sum(ys) / len(ys)
    sst = sum((yt - y_mean) ** 2 for yt in ys)
    r2 = 1.0 - (sse / sst) if sst > 0.0 else 0.0

    payload = {
        "is_synthetic": True,
        "model": "ordinary_least_squares",
        "seed": 42,
        "n_samples": len(ys),
        "slope": round(slope, 12),
        "intercept": round(intercept, 12),
        "rmse": round(rmse, 12),
        "r2": round(r2, 12),
    }
    metrics_json.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\\n",
        encoding="utf-8",
    )
    print(f"SYNTHETIC OLS complete: n={len(ys)} rmse={rmse:.8f} r2={r2:.8f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _generate_synthetic_dataset_csv() -> str:
    """Deterministically generate synthetic linear observations CSV."""
    rng = random.Random(SYNTHETIC_SEED)  # noqa: S311 - deterministic synthetic demo seed
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["id", "x", "y"])
    for idx in range(SYNTHETIC_N_SAMPLES):
        x = -3.0 + (6.0 * idx / (SYNTHETIC_N_SAMPLES - 1))
        noise = rng.gauss(0.0, SYNTHETIC_NOISE_STD)
        y = SYNTHETIC_TRUE_SLOPE * x + SYNTHETIC_TRUE_INTERCEPT + noise
        writer.writerow([f"obs_{idx:03d}", f"{x:.8f}", f"{y:.8f}"])
    return buffer.getvalue()


def _compute_reference_ols_rmse(dataset_csv_text: str) -> tuple[float, float, float]:
    """Compute the analytical OLS reference (slope, intercept, rmse) for the synthetic spec."""
    reader = csv.DictReader(io.StringIO(dataset_csv_text))
    xs: list[float] = []
    ys: list[float] = []
    for row in reader:
        xs.append(float(row["x"]))
        ys.append(float(row["y"]))
    n = len(xs)
    x_mean = sum(xs) / n
    y_mean = sum(ys) / n
    sxx = sum((x - x_mean) ** 2 for x in xs)
    sxy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True))
    slope = sxy / sxx
    intercept = y_mean - slope * x_mean
    sse = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys, strict=True))
    return slope, intercept, math.sqrt(sse / n)


def _synthetic_protocol_text(reference_rmse: float) -> str:
    return (
        "# SYNTHETIC PROTOCOL: OLS Calibration Demo v1\n\n"
        "NOTICE: This document is a synthetic test protocol generated locally by Scientist Bot.\n"
        "It is NOT a scientific paper and MUST NOT be reported as a real paper reproduction.\n\n"
        "## Method\n\n"
        "We fit a single-variable ordinary least squares model y = slope * x + intercept\n"
        f"on n = {SYNTHETIC_N_SAMPLES} deterministically generated observations with seed = "
        f"{SYNTHETIC_SEED}.\n"
        f"True generating parameters: slope = {SYNTHETIC_TRUE_SLOPE}, "
        f"intercept = {SYNTHETIC_TRUE_INTERCEPT}, noise_std = {SYNTHETIC_NOISE_STD}.\n\n"
        "## Reference Result (Table S1, synthetic baseline)\n\n"
        f"The analytical ordinary least squares reference achieves RMSE = {reference_rmse:.8f} "
        f"(tolerance = {SYNTHETIC_TOLERANCE:.6f}).\n"
    )


@dataclass(frozen=True)
class SyntheticDemoOutcome:
    """Summary returned after running the synthetic demonstration."""

    run_id: str
    run_dir: Path
    target_rmse: float
    computed_rmse: float
    verdict: str
    validation: ValidationReport


def _default_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"synthetic-ols-{stamp}"


def run_synthetic_demo(
    *,
    store: RunStore | None = None,
    run_id: str | None = None,
) -> SyntheticDemoOutcome:
    """Execute the complete synthetic demonstration pipeline and persist all artifacts."""
    run_store = store or RunStore()
    effective_run_id = run_id or _default_run_id()
    run_dir = run_store.create_run(effective_run_id)
    sm = RunStateMachine()

    # 1. Generate synthetic dataset and protocol document.
    dataset_text = _generate_synthetic_dataset_csv()
    dataset_path, dataset_sha = run_store.write_text(
        effective_run_id, "inputs/synthetic_observations.csv", dataset_text
    )
    _, _, reference_rmse = _compute_reference_ols_rmse(dataset_text)
    target_rmse_str = f"{reference_rmse:.8f}"

    protocol_text = _synthetic_protocol_text(reference_rmse)
    protocol_path, protocol_sha = run_store.write_text(
        effective_run_id, "paper/synthetic_protocol.md", protocol_text
    )
    parsed = LocalTextPaperParser().parse(protocol_path)
    sm.transition(WorkflowState.PAPER_INGESTED, reason="Synthetic protocol ingested locally.")

    # 2. Freeze target contract with verifiable quotes.
    seed_quote = (
        f"n = {SYNTHETIC_N_SAMPLES} deterministically generated observations "
        f"with seed = {SYNTHETIC_SEED}"
    )
    metric_quote = f"analytical ordinary least squares reference achieves RMSE = {target_rmse_str}"
    target = TargetContract(
        run_kind="synthetic_demo",
        is_synthetic=True,
        status="ready",
        selected_experiment="synthetic_ols_calibration_v1",
        contribution="Verify Scientist Bot contracts and independent evaluation end-to-end",
        result_location="Table S1 (synthetic baseline in paper/synthetic_protocol.md)",
        metric_name="rmse",
        metric_value=target_rmse_str,
        metric_units="y-units",
        metric_definition="Root mean squared error between synthetic y and OLS y_pred",
        metric_direction="lower_is_better",
        tolerance=SYNTHETIC_TOLERANCE,
        aggregation="single deterministic run",
        selection_reason="Built-in zero-dependency synthetic pipeline demonstration",
        requirements=[
            ScientificRequirement(
                id="req_dataset",
                category="dataset",
                name="Synthetic linear observations",
                value=f"n={SYNTHETIC_N_SAMPLES}, seed={SYNTHETIC_SEED}",
                evidence=PaperEvidence(
                    quote=seed_quote,
                    locator="paper/synthetic_protocol.md:Method",
                    source_sha256=protocol_sha,
                    verified=verify_text_evidence(
                        parsed.text,
                        PaperEvidence(quote=seed_quote, locator="Method"),
                    ),
                ),
            ),
            ScientificRequirement(
                id="req_metric",
                category="metric",
                name="RMSE",
                value=target_rmse_str,
                evidence=PaperEvidence(
                    quote=metric_quote,
                    locator="paper/synthetic_protocol.md:Table S1",
                    source_sha256=protocol_sha,
                    verified=verify_text_evidence(
                        parsed.text,
                        PaperEvidence(quote=metric_quote, locator="Table S1"),
                    ),
                ),
            ),
        ],
        warnings=["SYNTHETIC DEMO: not a real scientific reproduction."],
    )
    _, target_sha = run_store.write_json(effective_run_id, "target.json", target.model_dump())
    sm.transition(WorkflowState.TARGET_FROZEN, reason="Synthetic target contract frozen.")

    # 3. Stage the deterministic experiment script inside workspace/synthetic_repo.
    script_rel = "workspace/synthetic_repo/run_ols.py"
    _, script_sha = run_store.write_text(effective_run_id, script_rel, _SYNTHETIC_SCRIPT_SOURCE)
    repo_root = run_dir / "workspace" / "synthetic_repo"
    entry_evidence = CodeEvidence(
        path="run_ols.py",
        locator="fit_ols",
        snippet="def fit_ols(xs: list[float], ys: list[float]) -> tuple[float, float]:",
    )
    code_errors = verify_code_evidence(repo_root, entry_evidence)
    if code_errors:
        raise RuntimeError("synthetic code evidence failed verification: " + "; ".join(code_errors))
    sm.transition(WorkflowState.REPO_INSPECTED, reason="Synthetic workspace script verified.")

    # 4. Reconcile synthetic protocol requirements against code.
    audit = ConfigurationAudit(
        target_sha256=target_sha,
        repository_path="workspace/synthetic_repo",
        repository_commit="synthetic-builtin-v0.1.0",
        experiment_kind="ordinary_least_squares",
        entry_points=[entry_evidence],
        execution_path=[
            ExecutionPathStep(
                order=1,
                role="load_observations_and_fit_ols",
                evidence=entry_evidence,
                inputs=["inputs/synthetic_observations.csv"],
                outputs=["artifacts/predictions.csv", "artifacts/metrics.json"],
            )
        ],
        configuration=[
            ScientificConfigurationItem(
                id="cfg_seed",
                category="seed",
                name="rng_seed",
                requirement_ids=["req_dataset"],
                paper_value=str(SYNTHETIC_SEED),
                paper_evidence=target.requirements[0].evidence,
                code_default=str(SYNTHETIC_SEED),
                code_experiment_value=str(SYNTHETIC_SEED),
                code_evidence=CodeEvidence(
                    path="run_ols.py",
                    locator="payload.seed",
                    snippet=f'"seed": {SYNTHETIC_SEED},',
                ),
                chosen_value=str(SYNTHETIC_SEED),
                finding="match",
                notes="Synthetic generator and script metadata use matching seed=42.",
            ),
            ScientificConfigurationItem(
                id="cfg_model",
                category="model",
                name="regression_model",
                requirement_ids=["req_metric"],
                paper_value="ordinary_least_squares",
                paper_evidence=target.requirements[1].evidence,
                code_default="ordinary_least_squares",
                code_experiment_value="ordinary_least_squares",
                code_evidence=entry_evidence,
                chosen_value="ordinary_least_squares",
                finding="match",
                notes="Closed-form OLS matches the synthetic protocol.",
            ),
        ],
    )
    _, audit_sha = run_store.write_json(
        effective_run_id, "configuration_audit.json", audit.model_dump()
    )
    sm.transition(WorkflowState.CONFIG_AUDITED, reason="Synthetic configuration reconciled.")

    # 5. Record dataset & licence audit.
    dataset_audit = DatasetLicenseAudit(
        dataset_name="synthetic_observations_ols_v1",
        source_type="synthetic_local",
        license_spdx="CC0-1.0",
        redistribution_allowed=True,
        commercial_use_allowed=True,
        requires_credentials=False,
        dataset_sha256=dataset_sha,
        dataset_path="inputs/synthetic_observations.csv",
        status="approved",
        notes="Generated deterministically in-process; contains no real or restricted data.",
    )
    _, dataset_audit_sha = run_store.write_json(
        effective_run_id, "dataset_license_audit.json", dataset_audit.model_dump()
    )
    sm.transition(WorkflowState.DATASET_AUDITED, reason="Synthetic dataset audit approved.")

    # 6. Build frozen execution manifest.
    sm.transition(WorkflowState.PLAN_READY, reason="Execution manifest ready to freeze.")
    sm.transition(WorkflowState.AWAITING_APPROVAL, reason="Awaiting policy approval.")
    manifest = ExecutionManifest(
        run_id=effective_run_id,
        run_kind="synthetic_demo",
        is_synthetic=True,
        status="ready",
        selected_experiment=target.selected_experiment,
        backend="local_controlled",
        script_path=script_rel,
        script_sha256=script_sha,
        working_subdir="workspace/synthetic_repo",
        timeout_seconds=30,
        memory_limit_mb=512,
        network_enabled=False,
        gpu_required=False,
        expected_outputs=["artifacts/predictions.csv", "artifacts/metrics.json"],
        target_sha256=target_sha,
        audit_sha256=audit_sha,
        dataset_audit_sha256=dataset_audit_sha,
        repository_commit="synthetic-builtin-v0.1.0",
        entrypoint=entry_evidence,
        scientific_configuration=[
            ResolvedInput(
                audit_item_id="cfg_seed",
                name="rng_seed",
                value=str(SYNTHETIC_SEED),
                delivery="data",
            ),
            ResolvedInput(
                audit_item_id="cfg_model",
                name="regression_model",
                value="ordinary_least_squares",
                delivery="hardcoded",
            ),
        ],
        metric_name="rmse",
        metric_artifact="artifacts/metrics.json",
        paper_target_value=target_rmse_str,
        metric_extractor=MetricExtractor(
            source="artifacts/metrics.json",
            format="json",
            selector="rmse",
        ),
        state_history=sm.to_history_dicts(),
    )
    _, manifest_sha = run_store.write_json(
        effective_run_id, "execution_manifest.json", manifest.model_dump()
    )

    # 7. Policy approval (strictly synthetic_demo only).
    approval = HumanApprovalManager().record_synthetic_demo_approval(
        run_id=effective_run_id,
        manifest_sha256=manifest_sha,
    )
    _, approval_sha = run_store.write_json(
        effective_run_id, "approval_record.json", approval.model_dump()
    )
    sm.transition(WorkflowState.APPROVED, reason="Synthetic demo policy approval recorded.")

    # 8. Controlled execution.
    sm.transition(WorkflowState.EXECUTING, reason="Launching LocalControlledBackend.")
    exec_result = LocalControlledBackend().execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=manifest_sha,
    )

    runner_reported_rmse: float | None = None
    metrics_path = run_dir / "artifacts" / "metrics.json"
    if exec_result.status == "succeeded" and metrics_path.is_file():
        metrics_data = json.loads(metrics_path.read_text(encoding="utf-8"))
        runner_reported_rmse = float(metrics_data["rmse"])
        exec_result = exec_result.model_copy(
            update={"reported_metric": f"{runner_reported_rmse:.8f}"}
        )

    _, exec_result_sha = run_store.write_json(
        effective_run_id, "execution_result.json", exec_result.model_dump()
    )
    sm.transition(WorkflowState.EXECUTED, reason=f"Execution finished: {exec_result.status}.")

    # 9. Independent scientific evaluation (recomputes RMSE from raw CSV inputs & predictions).
    evaluation = evaluate_ols_predictions(
        run_id=effective_run_id,
        dataset_csv=dataset_path,
        predictions_csv=run_dir / "artifacts" / "predictions.csv",
        target_rmse=float(target_rmse_str),
        tolerance=SYNTHETIC_TOLERANCE,
        runner_reported_rmse=runner_reported_rmse,
    )
    _, eval_sha = run_store.write_json(
        effective_run_id, "independent_evaluation.json", evaluation.model_dump()
    )
    sm.transition(
        WorkflowState.VERIFIED,
        reason=f"Independent evaluation verdict: {evaluation.comparison.verdict}.",
    )

    # 10. Generate final report (JSON + Markdown).
    report = FinalReport(
        run_id=effective_run_id,
        run_kind="synthetic_demo",
        is_synthetic=True,
        disclaimer=SYNTHETIC_DISCLAIMER,
        selected_experiment=target.selected_experiment,
        metric_name=target.metric_name,
        paper_target_value=target.metric_value,
        achieved_value=exec_result.reported_metric,
        independently_computed_value=(
            f"{evaluation.independently_computed_value:.8f}"
            if evaluation.independently_computed_value is not None
            else None
        ),
        execution_status=exec_result.status,
        result_location=ReportResultLocation(
            description=target.result_location,
            table_or_figure="Table S1 (synthetic)",
        ),
        comparison=evaluation.comparison,
        baseline=BaselineComparison(
            applicable=False,
            metric_direction="lower_is_better",
            applicability_explanation="No external paper baseline applies to the synthetic demo.",
        ),
        assumptions=[
            AssumptionRecord(
                id="asm_synthetic",
                category="synthetic_design",
                setting="data_generation",
                value_used=(
                    f"seed={SYNTHETIC_SEED}, n={SYNTHETIC_N_SAMPLES}, sigma={SYNTHETIC_NOISE_STD}"
                ),
                paper_status="not_applicable",
                source_type="synthetic_spec",
                source_path="paper/synthetic_protocol.md",
                audit_item_ids=["cfg_seed"],
                rationale="Deterministic synthetic linear data used for pipeline validation.",
                impact="Demonstrates infrastructure only; proves no scientific claim.",
            )
        ],
        artifacts=ReportArtifactReferences(
            execution_log=exec_result.log_path,
            metric_artifact="artifacts/metrics.json",
            script_sha256=script_sha,
        ),
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        warnings=["This run is SYNTHETIC and is NOT a real paper reproduction."],
    )
    report_json_path, report_json_sha = run_store.write_json(
        effective_run_id, "final_report.json", report.model_dump()
    )
    md_text = render_markdown_report(report, evaluation)
    report_md_path, report_md_sha = run_store.write_text(
        effective_run_id, "reports/final_report.md", md_text
    )

    # 11. Build and persist complete SHA-256 provenance ledger.
    def _entry(rel_path: str, role: str, sha: str, producer: str) -> ProvenanceEntry:
        file_path = run_dir / rel_path
        return ProvenanceEntry(
            path=rel_path,
            role=role,  # type: ignore[arg-type]
            sha256=sha,
            size_bytes=file_path.stat().st_size,
            producer=producer,
        )

    pred_path = run_dir / "artifacts" / "predictions.csv"
    log_path = run_dir / exec_result.log_path
    ledger = ProvenanceLedger(
        run_id=effective_run_id,
        run_kind="synthetic_demo",
        is_synthetic=True,
        python_version=sys.version.split()[0],
        platform=platform.platform(),
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        entries=[
            _entry(
                "inputs/synthetic_observations.csv",
                "input_dataset",
                dataset_sha,
                "synthetic_generator",
            ),
            _entry(
                "paper/synthetic_protocol.md", "paper_source", protocol_sha, "synthetic_generator"
            ),
            _entry(
                "target.json",
                "target_contract",
                target_sha,
                "scientist_bot.workflows.synthetic_demo",
            ),
            _entry(
                "configuration_audit.json",
                "configuration_audit",
                audit_sha,
                "scientist_bot.workflows.synthetic_demo",
            ),
            _entry(
                "dataset_license_audit.json",
                "dataset_license_audit",
                dataset_audit_sha,
                "scientist_bot.workflows.synthetic_demo",
            ),
            _entry(
                script_rel,
                "experiment_script",
                script_sha,
                "scientist_bot.workflows.synthetic_demo",
            ),
            _entry(
                "execution_manifest.json",
                "execution_manifest",
                manifest_sha,
                "scientist_bot.workflows.synthetic_demo",
            ),
            _entry(
                "approval_record.json",
                "approval_record",
                approval_sha,
                "scientist_bot.workflows.approval",
            ),
            _entry(
                "execution_result.json",
                "execution_result",
                exec_result_sha,
                "scientist_bot.adapters.execution_backend",
            ),
            _entry(
                exec_result.log_path,
                "execution_log",
                sha256_file(log_path),
                "scientist_bot.adapters.execution_backend",
            ),
            _entry(
                "artifacts/predictions.csv",
                "output_artifact",
                sha256_file(pred_path),
                "workspace/synthetic_repo/run_ols.py",
            ),
            _entry(
                "artifacts/metrics.json",
                "output_artifact",
                sha256_file(metrics_path),
                "workspace/synthetic_repo/run_ols.py",
            ),
            _entry(
                "independent_evaluation.json",
                "evaluation",
                eval_sha,
                "scientist_bot.verification.evaluator",
            ),
            _entry(
                "final_report.json", "report", report_json_sha, "scientist_bot.workflows.reporter"
            ),
            _entry(
                "reports/final_report.md",
                "report",
                report_md_sha,
                "scientist_bot.workflows.reporter",
            ),
        ],
    )
    run_store.write_json(effective_run_id, "provenance.json", ledger.model_dump())
    sm.transition(WorkflowState.REPORTED, reason="Final report and provenance ledger persisted.")

    validation = validate_run_directory(run_dir)
    assert report_json_path.is_file() and report_md_path.is_file()
    assert evaluation.independently_computed_value is not None

    return SyntheticDemoOutcome(
        run_id=effective_run_id,
        run_dir=run_dir,
        target_rmse=float(target_rmse_str),
        computed_rmse=evaluation.independently_computed_value,
        verdict=evaluation.comparison.verdict,
        validation=validation,
    )
