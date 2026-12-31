"""Deterministic verification gates and independent scientific metric evaluation."""

from .evaluator import (
    compare_numeric_metric,
    compute_brier_score,
    evaluate_brier_predictions,
    evaluate_ols_predictions,
)
from .validators import (
    ValidationError,
    ValidationReport,
    validate_provenance_ledger,
    validate_run_directory,
    verify_code_evidence,
    verify_text_evidence,
)

__all__ = [
    "ValidationError",
    "ValidationReport",
    "compare_numeric_metric",
    "compute_brier_score",
    "evaluate_brier_predictions",
    "evaluate_ols_predictions",
    "validate_provenance_ledger",
    "validate_run_directory",
    "verify_code_evidence",
    "verify_text_evidence",
]
