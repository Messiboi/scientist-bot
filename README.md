# Scientist Bot

**Evidence-backed scientific research and reproducibility workbench.**

> **Project maturity:** Pre-Alpha (Milestone 4D.2 complete — Approval Packet
> Integrity, Structured Dataset Evidence & Immutable Execution Input Snapshots). Scientist Bot provides a local-first,
> **zero-cost** foundation with typed contracts, SHA-256 provenance, deterministic
> validation, an independent metric evaluator, a Scientific Tool Intelligence
> Registry, Scientific Knowledge Graph schemas, an optional local **OpenDataLoader
> PDF** parser adapter, **safe static-only GitHub repository inspection**
> (Python, R lexical subset, JSON, TOML, YAML, INI, inert `.ipynb`),
> **independent CSV dataset auditing**, **bidirectional paper-vs-code
> reconciliation**, research DAG planning, and explicitly **synthetic**
> demonstrations. Real-paper execution, containerized execution, and approved
> AxonOS GPU execution are **not yet implemented**.

Scientist Bot is *not* a generic research chatbot. Its goal is to turn paper
reproduction into an auditable, evidence-grounded engineering workflow where an
LLM is never the sole authority on whether a result is correct.

## What Currently Works (v0.1.0)

- **Installable Python package and CLI** (`scientist --help`, `scientist demo`,
  `scientist inspect-run <run-id>`, `scientist validate <run-id>`,
  `scientist parse-paper <pdf-path>`, `scientist inspect-repo <url>`,
  `scientist audit-config <run-id>`, `scientist inspect-config <run-id>`,
  `scientist audit-report <run-id>`, `scientist plan-research`,
  `scientist inspect-plan <run-id>`, `scientist validate-plan <run-id>`,
  `scientist inspect-r <r-file>`, `scientist audit-dataset <csv-path>`).
- **Zero-execution R static analyzer (`r_lexical_static_v1`):** pure-Python
  lexical/structural subset scanner for `.R` scripts (extracts functions, calls,
  packages, dataset loaders, seeds, hardcoded paths, `install.packages()`,
  security risks, and methodology findings like Youden `y_test` leakage and
  missing `cv.glmnet` `foldid`), plus unfabricated `RDependencyManifest` and
  `RRuntimeSpec`. Never runs `Rscript` or invents package versions.
- **Independent CSV dataset auditor & comparator:** verifies SHA-256, schema
  consistency, trailing empty columns, missingness, duplicate rows/IDs, target
  class balance, separate data/code/API license metadata, and cell-by-cell
  substantive comparison (`scientist audit-dataset`).
- **Research planning & DAG orchestration core:** typed `ResearchBrief`
  (`budget_usd == 0.0`), dependency-aware `ResearchPlan` DAG validator with
  parallel stages, cycle/output-conflict detection, task-oriented tool selection,
  `ToolGapProposal` emission, and hash-bound `PlanApprovalRecord` invalidation.
- **Optional local-only `OllamaModelProvider`:** loopback-only (`127.0.0.1:11434`),
  checks installed models without ever pulling weights; outputs are untrusted
  candidate content re-validated deterministically.
- **Safe public GitHub repository intelligence:** no-checkout, blob-filtered
  HTTPS acquisition pinned to an immutable 40-char commit SHA with symlink,
  submodule, LFS pointer, and size-limit protections. Pure static analysis via
  Python AST, JSON, TOML, optional safe YAML (`.[yaml]`), INI/CFG, and inert
  Jupyter notebook parsing — **never executes untrusted repository code**.
- **Bidirectional configuration reconciliation:** compares frozen paper
  `TargetContract` against static repository findings (Direction A: paper → code;
  Direction B: code → paper) with **independent `StructuredPaper` verification**
  (caller-supplied `verified: true` flags are ignored) and strict
  `declared` / `referenced` / `confirmed_consumed` resolution semantics,
  emitting `configuration_audit.json`, `reconciliation_report.json`, and
  `knowledge_graph.json`.
- **Local, zero-cost PDF parsing (`OpenDataLoaderPaperParser`):** optional
  extra (`pip install -e ".[pdf-opendataloader]"`) powered by OpenDataLoader PDF
  (`Apache-2.0`, zero Python deps, Java 11+, strictly offline `hybrid=None`).
  Preserves PDF SHA-256, page numbers, bounding boxes, tables, figure captions,
  and quote-locator verification.
- **Scientific Tool Intelligence Layer:** `ToolCapabilityManifest` schema,
  deterministic zero-cost/KYC/license evaluator, and initial `ToolRegistry`.
- **Scientific Knowledge Graph schemas:** strict Pydantic v2 contracts linking
  `paper -> claim -> hypothesis -> method -> dataset -> software -> configuration
  -> experiment -> output -> metric -> conclusion` with explicit epistemic
  categories.
- **Zero-cost policy enforcement:** `ModelProviderDescriptor` and tool gates
  reject paid APIs, payment cards, KYC, and automatic model-weight downloads.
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
- **Independent OLS & Brier metric evaluators** that recompute RMSE, MAE, R², and
  binary Brier score directly from raw input CSV and saved predictions, flagging
  disagreement if the runner misreports its metric.
- **Hardened `DockerIsolatedBackend` (mock-tested, unlaunched) & 3-decision
  `ScientificApprovalPacket`:** enforces immutable `@sha256:...` image digests,
  non-root, read-only rootfs, `--network none`, `--cap-drop ALL`, SHA-256 input
  binding, and explicit human sign-off (`pending` by default for Case A).
- **Model-independent adapter interfaces** for LLMs (`ModelProvider`), paper
  parsers (`PaperParser`), literature retrieval (`LiteratureRetriever`), static
  repo inspection (`RepoInspector`), execution backends (`ExecutionBackend`),
  and domain workflow packs (`DomainWorkflowPack`).
- **Deterministic synthetic demonstration** requiring no paid API keys, no network
  access, and no GPU.

## What Is NOT Yet Implemented

- **Optional secondary PDF parsers** (Docling, GROBID) and literature retrieval
  connectors (OpenAlex, Crossref, Europe PMC, PubMed, arXiv, PaperQA2).
- **Automatic knowledge-graph population** from parsed papers and repositories.
- **LLM-backed claim extraction and code reconciliation** (model-independent,
  zero-cost/local providers only).
- Automatic cloning and AST/config tracing of external research repositories.
- Hardened Docker container execution backend (not yet wired; Docker `29.8.2` is
  installed locally but unused).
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

Parse a local PDF offline with OpenDataLoader PDF (requires optional extra and Java 11+):

```bash
python -m pip install -e ".[pdf-opendataloader]"
scientist parse-paper tests/fixtures/synthetic_paper.pdf --verify-quote "RMSE = 0.295258"
```

## Documentation

- [Zero-Cost Policy](ZERO_COST_POLICY.md)
- [Scientific Tool Registry](SCIENTIFIC_TOOL_REGISTRY.md)
- [Domain Integration Roadmap](DOMAIN_INTEGRATION_ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Research Planning & Orchestration](docs/RESEARCH_PLANNING.md)
- [AxonOS Backend Design](docs/AXONOS_BACKEND_DESIGN.md)
- [Case A Preflight Report](docs/CASE_A_PREFLIGHT_REPORT.md)
- [Repository Intelligence](docs/REPOSITORY_INTELLIGENCE.md)
- [Configuration Reconciliation](docs/CONFIGURATION_RECONCILIATION.md)
- [Untrusted Repository Security](docs/UNTRUSTED_REPOSITORY_SECURITY.md)
- [Scientific Knowledge Graph](docs/SCIENTIFIC_KNOWLEDGE_GRAPH.md)
- [Integration Policy](docs/INTEGRATION_POLICY.md)
- [Research Cases (Case A / Case B)](docs/RESEARCH_CASES.md)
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
