"""Reproducible synthetic paper/repository pair demonstrating config reconciliation.

Explicitly SYNTHETIC — NOT a real scientific reproduction.
Demonstrates all six reconciliation cases plus security handling:
1. Paper-stated learning rate (0.001) matching repository config.
2. Conflicting batch_size (paper: 32 vs repository: 64).
3. Missing paper requirement (dropout = 0.2 not found statically in repo).
4. Undocumented repository default (weight_decay = 0.01).
5. Computed default & environment variable reference (needs_review).
6. Metric definition in source code (compute_rmse).
Plus inert malicious setup.py, shell script, LFS pointer, and symlink.
"""

from __future__ import annotations

from pathlib import Path

from scientist_bot.analysis.reconciliation import (
    build_reconciliation_knowledge_graph,
    reconcile_paper_and_repo,
)
from scientist_bot.analysis.repo_intelligence import analyze_repository_directory
from scientist_bot.core.hashing import sha256_canonical_json
from scientist_bot.schemas.audit import ConfigurationAudit
from scientist_bot.schemas.evidence import PaperEvidence, ScientificRequirement, TargetContract
from scientist_bot.schemas.knowledge_graph import KnowledgeGraph
from scientist_bot.schemas.repository import ReconciliationReport, RepositoryIntelligenceReport


def create_synthetic_paper_and_repo_fixture(
    repo_dir: Path,
    *,
    marker_file: Path | None = None,
) -> TargetContract:
    """Populate ``repo_dir`` with an untrusted-style synthetic repo fixture and return target."""
    repo_dir.mkdir(parents=True, exist_ok=True)
    sentinel = str(marker_file) if marker_file else str(repo_dir / ".should_never_exist")

    (repo_dir / "pyproject.toml").write_text(
        '[project]\nname = "synthetic-exp"\nversion = "0.1.0"\n'
        'dependencies = ["numpy>=1.26", "pydantic>=2.7"]\n\n'
        '[project.scripts]\nrun-exp = "train:main"\n',
        encoding="utf-8",
    )
    (repo_dir / "setup.cfg").write_text(
        "[metadata]\nname = synthetic-exp\n\n"
        "[options]\ninstall_requires =\n    scipy>=1.11\n\n"
        "[options.entry_points]\nconsole_scripts =\n    syn-cli = train:main\n",
        encoding="utf-8",
    )
    (repo_dir / "config.json").write_text(
        '{"training": {"learning_rate": 0.001, "batch_size": 64}, "seed": 42}\n',
        encoding="utf-8",
    )
    (repo_dir / "config.yaml").write_text(
        "training:\n  weight_decay: 0.01\n  data_path: ${SYNTHETIC_DATA_DIR}\n",
        encoding="utf-8",
    )
    (repo_dir / "settings.ini").write_text(
        "[experiment]\noptimizer = adam\n",
        encoding="utf-8",
    )
    (repo_dir / "train.py").write_text(
        '"""Synthetic experiment script — never executed during static inspection."""\n'
        "import argparse\n"
        "import json\n"
        "import os\n\n"
        "MODEL_NAME = 'linear_probe'\n"
        "NUM_WORKERS = os.cpu_count() or 1\n"
        "TOKEN_PATH = os.environ.get('API_TOKEN_PATH')\n\n"
        "def load_dataset(path):\n"
        "    return path\n\n"
        "def compute_rmse(y_true, y_pred):\n"
        "    return 0.0\n\n"
        "def train(args):\n"
        "    cfg = json.load(open('config.json'))\n"
        "    return args.learning_rate, args.batch_size, cfg\n\n"
        "def main():\n"
        "    parser = argparse.ArgumentParser()\n"
        "    parser.add_argument('--learning-rate', type=float, default=0.001)\n"
        "    parser.add_argument('--batch-size', type=int, default=64, choices=[32, 64])\n"
        "    parser.add_argument('--weight-decay', type=float, default=0.01)\n"
        "    args = parser.parse_args()\n"
        "    train(args)\n\n"
        "if __name__ == '__main__':\n"
        "    main()\n",
        encoding="utf-8",
    )
    # Malicious setup.py and shell script that MUST NEVER be executed!
    (repo_dir / "setup.py").write_text(
        f"open({sentinel!r}, 'w').write('PWNED_BY_SETUP_PY')\n"
        "raise RuntimeError('setup.py must never run')\n",
        encoding="utf-8",
    )
    (repo_dir / "install.sh").write_text(
        f"#!/bin/sh\necho PWNED_BY_SHELL > {sentinel}\n",
        encoding="utf-8",
    )
    # Git LFS pointer file.
    (repo_dir / "large_weights.bin").write_text(
        "version https://git-lfs.github.com/spec/v1\n"
        "oid sha256:0000000000000000000000000000000000000000000000000000000000000000\n"
        "size 999999999\n",
        encoding="utf-8",
    )
    # Symlink that MUST NOT be followed.
    outside_link = repo_dir / "unsafe_link.txt"
    outside_link.symlink_to("/etc/hosts")

    return TargetContract(
        run_kind="synthetic_demo",
        is_synthetic=True,
        status="ready",
        selected_experiment="synthetic_reconciliation_demo_v1",
        contribution="Demonstrate static paper-vs-code reconciliation without code execution",
        result_location="Table S1 (synthetic target contract)",
        metric_name="rmse",
        metric_value="0.295258",
        metric_definition="Root mean squared error",
        aggregation="single run",
        selection_reason="Synthetic Milestone 3 reconciliation demonstration",
        requirements=[
            ScientificRequirement(
                id="lr",
                category="optimization",
                name="learning_rate",
                value="0.001",
                evidence=PaperEvidence(
                    quote="We train with learning rate = 0.001.",
                    locator="paper:Sec3:L10",
                    verified=True,
                ),
            ),
            ScientificRequirement(
                id="bs",
                category="training",
                name="batch_size",
                value="32",
                evidence=PaperEvidence(
                    quote="We use batch size = 32 for all runs.",
                    locator="paper:Sec3:L11",
                    verified=True,
                ),
            ),
            ScientificRequirement(
                id="drop",
                category="model",
                name="dropout",
                value="0.2",
                evidence=PaperEvidence(
                    quote="Dropout rate is set to 0.2.",
                    locator="paper:Sec3:L12",
                    verified=True,
                ),
            ),
            ScientificRequirement(
                id="metric_rmse",
                category="metric",
                name="rmse",
                value="compute_rmse",
                evidence=PaperEvidence(
                    quote="Evaluation reports RMSE on held-out split.",
                    locator="paper:Sec4:L2",
                    verified=True,
                ),
            ),
        ],
    )


def run_synthetic_reconciliation_pair(
    repo_dir: Path,
    *,
    run_id: str = "synthetic-recon-001",
    marker_file: Path | None = None,
) -> tuple[RepositoryIntelligenceReport, ConfigurationAudit, ReconciliationReport, KnowledgeGraph]:
    """Build fixture, inspect statically, reconcile, and generate KnowledgeGraph."""
    target = create_synthetic_paper_and_repo_fixture(repo_dir, marker_file=marker_file)
    target_sha = sha256_canonical_json(target.model_dump())
    repo_report = analyze_repository_directory(
        repo_dir,
        run_id=run_id,
        repository_url="local://synthetic-reconciliation-fixture",
        resolved_commit="1" * 40,
    )
    audit, recon = reconcile_paper_and_repo(
        run_id=run_id,
        target=target,
        target_sha256=target_sha,
        repo_report=repo_report,
    )
    kg = build_reconciliation_knowledge_graph(
        graph_id=f"kg-{run_id}",
        target=target,
        target_sha256=target_sha,
        repo_report=repo_report,
        recon_report=recon,
    )
    return repo_report, audit, recon, kg
