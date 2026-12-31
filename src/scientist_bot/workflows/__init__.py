"""Workflow orchestration helpers, approval manager, reporting, and synthetic demo."""

from .approval import HumanApprovalManager
from .base import DomainWorkflowPack, WorkflowRegistry
from .benchmark import BenchmarkCase, BenchmarkResult
from .reporter import render_markdown_report
from .synthetic_demo import SYNTHETIC_DISCLAIMER, run_synthetic_demo

__all__ = [
    "SYNTHETIC_DISCLAIMER",
    "BenchmarkCase",
    "BenchmarkResult",
    "DomainWorkflowPack",
    "HumanApprovalManager",
    "WorkflowRegistry",
    "render_markdown_report",
    "run_synthetic_demo",
]
