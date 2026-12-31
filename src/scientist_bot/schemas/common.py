"""Common schema types and validators.

Adapted from AMD-AGI/Repo2Reproduce (commit 6b767860b6fec56398142dea9458b6548294b2c8),
``repo2reproduce/schemas.py``.
Copyright 2026 Advanced Micro Devices, Inc.
Licensed under the Apache License, Version 2.0.

Modifications:
- Delegated relative-path checks to ``scientist_bot.core.security`` with stricter
  Windows/backslash and symlink-safety rules.
- Added ``RunKind`` to distinguish synthetic demos from real reproductions.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator

from scientist_bot.core.hashing import SHA256_PATTERN

ScientificCategory = Literal[
    "dataset",
    "preprocessing",
    "model",
    "checkpoint",
    "optimization",
    "training",
    "inference",
    "simulation",
    "evaluation",
    "metric",
    "aggregation",
    "seed",
    "sample_count",
    "threshold",
    "other",
]

RunKind = Literal["synthetic_demo", "real_reproduction", "benchmark_case"]


def validate_sha256(value: str) -> str:
    """Validate a lowercase 64-character hexadecimal SHA-256 digest."""
    if not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value):
        raise ValueError("value must be a lowercase 64-character SHA-256 hex digest")
    return value


SHA256Str = Annotated[str, AfterValidator(validate_sha256)]
