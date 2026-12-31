# Roadmap

Scientist Bot is developed incrementally. No feature is claimed complete until
implemented and verified with automated tests.

## Milestone 1 — Foundation & Synthetic Verification (Complete, v0.1.0)
- Standalone Python package and `scientist` CLI (`--help`, `demo`, `inspect-run`, `validate`).
- Typed contracts adapted from `AMD-AGI/Repo2Reproduce` (Apache-2.0) and extended.
- Security helpers, SHA-256 provenance ledger, state machine, human approval gate.
- Deterministic synthetic OLS demo and independent metric evaluator.
- Automated tests, CI workflow, secret pattern scan, and legal/audit documentation.

## Milestone 2 — Paper Intelligence, Zero-Cost Governance & Tool/KG Foundations (Complete)
- Optional offline `OpenDataLoaderPaperParser` (Apache-2.0, zero Python deps,
  Java 11+, `hybrid=None`) behind `PaperParser`, preserving PDF SHA-256, page
  numbers, bounding boxes, tables, and honest figure caption detection.
- Deterministic quote-locator verification (`verify_quote_in_structured_paper`)
  and `scientist parse-paper` CLI command.
- CC0 synthetic 2-page PDF test fixture (`tests/fixtures/synthetic_paper.pdf`)
  with unit and integration tests (plus graceful missing-Java handling).
- Scientific Tool Intelligence Layer (`ToolCapabilityManifest`, `ToolRegistry`,
  deterministic zero-cost/KYC/license gate).
- Scientific Knowledge Graph schemas with mandatory epistemic separation.
- Governance docs: `ZERO_COST_POLICY.md`, `SCIENTIFIC_TOOL_REGISTRY.md`,
  `DOMAIN_INTEGRATION_ROADMAP.md`, `docs/SCIENTIFIC_KNOWLEDGE_GRAPH.md`,
  `docs/INTEGRATION_POLICY.md`, `docs/RESEARCH_CASES.md`.

## Milestone 3 — Read-Only Repository Intelligence & Reconciliation (Next)
- Safe shallow cloning of pinned commits (never executes repo code).
- Static AST + config parser (`.yaml`, `.toml`, `.json`, `argparse`) to extract
  defaults and entry points.
- Bidirectional paper-vs-code reconciliation producing `ConfigurationAudit` with
  detected conflicts and missing hyperparameters.

## Milestone 4 — Model-Independent Reasoning Adapters
- Plug in vendor-neutral `ModelProvider` implementations (local Ollama/vLLM,
  optional commercial APIs) strictly behind typed schemas and deterministic gates.

## Milestone 5 — Hardened Docker Execution Backend
- Implement `DockerIsolatedBackend` (non-root, read-only rootfs, dropped caps,
  no network by default, CPU/RAM/PID limits, explicit read-only dataset mounts).
- Require human approval and dataset/licence clearance before any run.

## Milestone 6 — Controlled AxonOS NVIDIA GPU Backend & Benchmark Suite
- Validate GPU execution explicitly on AxonOS with per-job approval.
- Execute a transparent, reproducible benchmark comparing Scientist Bot against
  general-purpose chat interfaces on real paper-reproduction tasks.
