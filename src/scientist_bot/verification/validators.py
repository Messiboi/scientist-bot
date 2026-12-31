"""Deterministic cross-artifact, evidence, hash, and provenance validators.

Adapted from AMD-AGI/Repo2Reproduce (commit 6b767860b6fec56398142dea9458b6548294b2c8),
``repo2reproduce/validators.py``.
Copyright 2026 Advanced Micro Devices, Inc.
Licensed under the Apache License, Version 2.0.

Modifications:
- Generalised to validate Scientist Bot's standalone per-run directory layout,
  ``DatasetLicenseAudit``, ``ApprovalRecord``, ``IndependentEvaluation``, and
  ``ProvenanceLedger`` SHA-256 digests.
- Added strict symlink-safe path checks via ``scientist_bot.core.security``.
- Returns structured ``ValidationReport`` objects instead of relying solely on exceptions,
  making CLI inspection and CI gating transparent.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from scientist_bot.core.hashing import sha256_file
from scientist_bot.core.security import PathValidationError, resolve_safe_path
from scientist_bot.schemas import (
    ApprovalRecord,
    CodeEvidence,
    ConfigurationAudit,
    DatasetLicenseAudit,
    ExecutionManifest,
    ExecutionResult,
    FinalReport,
    IndependentEvaluation,
    PaperEvidence,
    ProvenanceLedger,
    TargetContract,
)


class ValidationError(ValueError):
    """Raised when a Scientist Bot artifact fails deterministic verification."""


@dataclass
class ValidationReport:
    """Structured result of validating a persisted run directory."""

    run_id: str
    valid: bool
    checks_passed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "valid": self.valid,
            "checks_passed": self.checks_passed,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def _normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def verify_text_evidence(source_text: str, evidence: PaperEvidence) -> bool:
    """Check whether ``evidence.quote`` appears in ``source_text`` modulo whitespace."""
    return _normalize_whitespace(evidence.quote) in _normalize_whitespace(source_text)


def verify_code_evidence(repo_root: Path, evidence: CodeEvidence) -> list[str]:
    """Verify a code evidence reference points inside ``repo_root`` and matches snippet."""
    try:
        candidate = resolve_safe_path(repo_root, evidence.path, field_name="code_evidence.path")
    except PathValidationError as exc:
        return [str(exc)]
    if not candidate.is_file():
        return [f"code evidence file does not exist: {evidence.path}"]
    if evidence.snippet:
        content = candidate.read_text(encoding="utf-8", errors="replace")
        if _normalize_whitespace(evidence.snippet) not in _normalize_whitespace(content):
            return [f"code evidence snippet not found in {evidence.path}"]
    return []


def validate_provenance_ledger(run_dir: Path, ledger: ProvenanceLedger) -> list[str]:
    """Verify every file recorded in ``ledger`` exists, stays in bounds, and matches SHA-256."""
    errors: list[str] = []
    if not ledger.entries:
        return ["provenance ledger has no entries"]
    for entry in ledger.entries:
        try:
            path = resolve_safe_path(run_dir, entry.path, field_name="provenance.path")
        except PathValidationError as exc:
            errors.append(str(exc))
            continue
        if not path.is_file():
            errors.append(f"provenance artifact missing: {entry.path}")
            continue
        actual_size = path.stat().st_size
        if actual_size != entry.size_bytes:
            errors.append(
                f"provenance size mismatch for {entry.path}: "
                f"expected {entry.size_bytes}, got {actual_size}"
            )
        actual_hash = sha256_file(path)
        if actual_hash != entry.sha256:
            errors.append(
                f"provenance SHA-256 mismatch for {entry.path}: "
                f"expected {entry.sha256}, got {actual_hash}"
            )
    return errors


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_run_directory(run_dir: Path) -> ValidationReport:
    """Perform end-to-end deterministic validation of a persisted run directory."""
    run_id = run_dir.name
    passed: list[str] = []
    errors: list[str] = []
    warnings: list[str] = []

    if not run_dir.is_dir():
        return ValidationReport(
            run_id=run_id,
            valid=False,
            errors=[f"run directory does not exist: {run_dir}"],
        )

    required_files = [
        "target.json",
        "configuration_audit.json",
        "dataset_license_audit.json",
        "execution_manifest.json",
        "approval_record.json",
        "execution_result.json",
        "independent_evaluation.json",
        "provenance.json",
        "final_report.json",
    ]
    missing = [name for name in required_files if not (run_dir / name).is_file()]
    if missing:
        errors.append("missing required run artifacts: " + ", ".join(missing))
        return ValidationReport(run_id=run_id, valid=False, errors=errors)
    passed.append("required_artifacts_present")

    try:
        target = TargetContract.model_validate(_load_json(run_dir / "target.json"))
        audit = ConfigurationAudit.model_validate(_load_json(run_dir / "configuration_audit.json"))
        dataset_audit = DatasetLicenseAudit.model_validate(
            _load_json(run_dir / "dataset_license_audit.json")
        )
        manifest = ExecutionManifest.model_validate(_load_json(run_dir / "execution_manifest.json"))
        approval = ApprovalRecord.model_validate(_load_json(run_dir / "approval_record.json"))
        exec_result = ExecutionResult.model_validate(_load_json(run_dir / "execution_result.json"))
        evaluation = IndependentEvaluation.model_validate(
            _load_json(run_dir / "independent_evaluation.json")
        )
        provenance = ProvenanceLedger.model_validate(_load_json(run_dir / "provenance.json"))
        report = FinalReport.model_validate(_load_json(run_dir / "final_report.json"))
    except Exception as exc:
        errors.append(f"schema validation failed: {exc}")
        return ValidationReport(run_id=run_id, valid=False, checks_passed=passed, errors=errors)
    passed.append("schemas_valid")

    # Cross-artifact SHA-256 chain checks.
    target_hash = sha256_file(run_dir / "target.json")
    audit_hash = sha256_file(run_dir / "configuration_audit.json")
    dataset_audit_hash = sha256_file(run_dir / "dataset_license_audit.json")
    manifest_hash = sha256_file(run_dir / "execution_manifest.json")

    if audit.target_sha256 != target_hash:
        errors.append("configuration_audit.target_sha256 does not match target.json")
    if manifest.target_sha256 != target_hash:
        errors.append("execution_manifest.target_sha256 does not match target.json")
    if manifest.audit_sha256 != audit_hash:
        errors.append("execution_manifest.audit_sha256 does not match configuration_audit.json")
    if manifest.dataset_audit_sha256 != dataset_audit_hash:
        errors.append(
            "execution_manifest.dataset_audit_sha256 does not match dataset_license_audit.json"
        )
    if approval.manifest_sha256 != manifest_hash:
        errors.append("approval_record.manifest_sha256 does not match execution_manifest.json")
    if exec_result.manifest_sha256 != manifest_hash:
        errors.append("execution_result.manifest_sha256 does not match execution_manifest.json")
    if manifest.script_path and manifest.script_sha256:
        try:
            script_file = resolve_safe_path(run_dir, manifest.script_path, field_name="script_path")
            if not script_file.is_file():
                errors.append(f"experiment script missing: {manifest.script_path}")
            elif sha256_file(script_file) != manifest.script_sha256:
                errors.append("experiment script SHA-256 does not match execution manifest")
        except PathValidationError as exc:
            errors.append(str(exc))
    if not any("SHA-256" in e or "target_sha256" in e or "manifest_sha256" in e for e in errors):
        passed.append("hash_chain_verified")

    # Approval & synthetic labeling checks.
    if not approval.approved:
        errors.append("approval_record.approved is False")
    if target.run_kind != manifest.run_kind or manifest.run_kind != report.run_kind:
        errors.append("run_kind is inconsistent across target, manifest, and final report")
    if target.is_synthetic != report.is_synthetic:
        errors.append("is_synthetic flag is inconsistent between target and final report")
    if target.is_synthetic and "synthetic" not in report.disclaimer.lower():
        errors.append("synthetic run report must clearly disclose synthetic status")
    if not any("approval_record" in e or "run_kind" in e or "synthetic" in e for e in errors):
        passed.append("approval_and_labeling_verified")

    # Dataset audit check.
    if dataset_audit.dataset_path and dataset_audit.dataset_sha256:
        try:
            ds_path = resolve_safe_path(run_dir, dataset_audit.dataset_path, field_name="dataset")
            if not ds_path.is_file():
                errors.append(f"dataset file missing: {dataset_audit.dataset_path}")
            elif sha256_file(ds_path) != dataset_audit.dataset_sha256:
                errors.append("dataset SHA-256 does not match dataset_license_audit.json")
        except PathValidationError as exc:
            errors.append(str(exc))
    if dataset_audit.status == "blocked":
        errors.append("dataset_license_audit status is blocked")
    if not any("dataset" in e for e in errors):
        passed.append("dataset_integrity_verified")

    # Report consistency checks (prevent substituting targets or misrepresenting metrics).
    if report.selected_experiment != target.selected_experiment:
        errors.append("final_report.selected_experiment differs from target.json")
    if report.metric_name != target.metric_name:
        errors.append("final_report.metric_name differs from target.json")
    if report.paper_target_value != target.metric_value:
        errors.append("final_report.paper_target_value differs from target.json")
    if report.execution_status != exec_result.status:
        errors.append("final_report.execution_status differs from execution_result.json")
    if evaluation.metric_name != target.metric_name:
        errors.append("independent_evaluation.metric_name differs from target.json")
    if report.comparison.verdict != evaluation.comparison.verdict:
        errors.append("final_report verdict differs from independent_evaluation verdict")
    if exec_result.status != "succeeded" and report.comparison.verdict in {"match", "miss"}:
        errors.append("final_report claims match/miss even though execution did not succeed")
    if report.comparison.verdict in {"match", "miss"} and (
        evaluation.independently_computed_value is None
    ):
        errors.append("final_report claims match/miss without an independently computed metric")
    if not any("final_report" in e or "independent_evaluation" in e for e in errors):
        passed.append("report_consistency_verified")

    # Full provenance ledger check.
    prov_errors = validate_provenance_ledger(run_dir, provenance)
    if prov_errors:
        errors.extend(prov_errors)
    else:
        recorded_paths = {entry.path for entry in provenance.entries}
        untracked_core = sorted(
            name
            for name in required_files
            if name != "provenance.json" and name not in recorded_paths
        )
        if untracked_core:
            errors.append("provenance ledger omits core artifacts: " + ", ".join(untracked_core))
        else:
            passed.append("provenance_complete")

    if target.is_synthetic:
        warnings.append("This run is a SYNTHETIC demonstration, not a real paper reproduction.")

    return ValidationReport(
        run_id=run_id,
        valid=not errors,
        checks_passed=passed,
        errors=errors,
        warnings=warnings,
    )
