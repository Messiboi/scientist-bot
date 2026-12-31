"""Benchmark framework interfaces for objective scientific reproduction evaluation.

No benchmark claim is made in v0.1. These contracts define how future evaluations
will compare Scientist Bot against general-purpose chat interfaces on reproducible,
machine-checkable tasks.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BenchmarkCase:
    """Single objectively scored reproduction benchmark task."""

    case_id: str
    domain: str
    paper_identifier: str
    target_metric: str
    target_value: float
    tolerance: float
    requires_gpu: bool = False
    notes: str = ""


@dataclass(frozen=True)
class BenchmarkResult:
    """Scored outcome of one system on one benchmark case."""

    case_id: str
    system_name: str
    run_id: str
    reproduced_value: float | None
    verdict: str
    evidence_verified: bool
    provenance_complete: bool
    wall_time_seconds: float
    notes: list[str] = field(default_factory=list)
