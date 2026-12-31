# Scientist Bot

**Evidence-backed scientific research and reproducibility workbench.**

> **Project maturity:** Pre-Alpha (`v0.1.0`). Scientist Bot currently provides a
> tested, local-first foundation with typed contracts, SHA-256 provenance,
> deterministic validation, an independent metric evaluator, and an explicitly
> **synthetic** end-to-end demonstration. Real PDF paper parsing, LLM-assisted
> configuration reconciliation, untrusted repository execution, and remote GPU
> execution on AxonOS are **not yet implemented**.

Scientist Bot is *not* a generic research chatbot. Its goal is to turn paper
reproduction into an auditable, evidence-grounded engineering workflow where an
LLM is never the sole authority on whether a result is correct.

## What Currently Works (v0.1.0)

- **Installable Python package and CLI** (`scientist --help`, `scientist demo`,
  `scientist inspect-run <run-id>`, `scientist validate <run-id>`).
- **Typed Pydantic v2 contracts** covering paper/code evidence, target contracts,
  configuration reconciliation, dataset/licence audits, human approval records,
  execution manifests, execution results, independent evaluations, provenance
  ledgers, and final reports.
- **Security and path-safety primitives**: relative POSIX path validation,
  Windows drive/backslash rejection, symlink escape protection, strict run-ID
  validation, secret redaction in logs, scrubbed subprocess environments, and
  mandatory human approval policy for non-synthetic runs.
- **SHA-256 hashing and provenance ledger** for inputs, scripts, manifests, logs,
  outputs, evaluations, and reports.
- **Deterministic cross-artifact validator** (`validate_run_directory`) that
  detects missing artifacts, schema violations, hash-chain breaks, tampered files,
  missing approval records, and inconsistent report claims.
- **Independent OLS metric evaluator** that recomputes RMSE, MAE, and R² directly
  from raw input CSV and saved predictions, flagging disagreement if the runner
  misreports its metric.
- **Model-independent adapter interfaces** for LLMs (`ModelProvider`), paper
  parsers (`PaperParser`), literature retrieval (`LiteratureRetriever`), static
  repo inspection (`RepoInspector`), execution backends (`ExecutionBackend`),
  and domain workflow packs (`DomainWorkflowPack`).
- **Deterministic synthetic demonstration** requiring no paid API keys, no network
  access, and no GPU.

## What Is NOT Yet Implemented

- PDF paper ingestion (planned optional adapters: OpenDataLoader PDF, Docling, GROBID).
- Literature retrieval (planned optional adapter: PaperQA).
- LLM-backed claim extraction and code reconciliation (model-independent providers).
- Automatic cloning and AST/config tracing of external research repositories.
- Hardened Docker container execution backend (not yet wired; local machine currently
  has no Docker runtime configured).
- Remote NVIDIA GPU execution backend for AxonOS (intentionally stubbed so no GPU
  sessions can launch automatically).
- Real-paper benchmark suite comparing Scientist Bot against general-purpose chat
  interfaces. No superiority claims are made until objectively measured.

## Quick Start

Requires Python 3.10–3.13 (tested locally on Python 3.12).

```bash
git clone https://github.com/Messiboi/scientist-bot.git
cd scientist-bot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Run the synthetic demonstration (no API keys or GPU required):

```bash
scientist --help
scientist demo
```

The command prints a run ID (for example `synthetic-ols-20261231T080000Z`).
Inspect and validate it:

```bash
scientist inspect-run <run-id>
scientist validate <run-id>
```

> **Note:** `scientist demo` executes a **SYNTHETIC** ordinary least squares
> linear regression on deterministically generated local data (`seed=42`, `n=60`).
> It validates Scientist Bot's pipeline plumbing and is **never** presented as a
> real scientific paper reproduction.

To run the standalone example script:

```bash
python examples/synthetic_demo.py
```

To run the test suite and linter:

```bash
ruff check src tests examples
pytest
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Open-Source Reuse Register](docs/OPEN_SOURCE_REUSE_REGISTER.md)
- [Scientific Verification](docs/SCIENTIFIC_VERIFICATION.md)
- [Roadmap](docs/ROADMAP.md)
- [Development Guide](docs/DEVELOPMENT.md)
- [Security Policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)
- [Third-Party Notices](THIRD_PARTY_NOTICES.md)

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE),
[NOTICE](NOTICE), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
