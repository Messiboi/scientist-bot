"""Minimal standalone example: run Scientist Bot's SYNTHETIC OLS demo locally.

Requires no API keys, no GPU, and no network access.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from scientist_bot.core.run_store import RunStore
from scientist_bot.workflows.synthetic_demo import run_synthetic_demo


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="scientist-bot-example-") as tmpdir:
        store = RunStore(base_dir=Path(tmpdir))
        outcome = run_synthetic_demo(store=store, run_id="example-synthetic-run")
        print(f"Run ID: {outcome.run_id}")
        print(f"Synthetic Target RMSE: {outcome.target_rmse:.8f}")
        print(f"Independently Computed RMSE: {outcome.computed_rmse:.8f}")
        print(f"Verdict: {outcome.verdict}")
        print(f"Validation passed: {outcome.validation.valid}")
        print(f"Checks passed: {', '.join(outcome.validation.checks_passed)}")


if __name__ == "__main__":
    main()
