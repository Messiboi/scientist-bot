# Roadmap

Scientist Bot is developed incrementally. No feature is claimed complete until
implemented and verified with automated tests.

## Milestone 1 — Foundation & Synthetic Verification (Complete, v0.1.0)
- Standalone Python package and `scientist` CLI (`--help`, `demo`, `inspect-run`, `validate`).
- Typed contracts adapted from `AMD-AGI/Repo2Reproduce` (Apache-2.0) and extended.
- Security helpers, SHA-256 provenance ledger, state machine, human approval gate.
- Deterministic synthetic OLS demo and independent metric evaluator.
- Automated tests, CI workflow, secret pattern scan, and legal/audit documentation.

## Milestone 2 — Local Paper Parsing & Evidence Extraction (Next)
- Implement optional `OpenDataLoaderPaperParser` (Apache-2.0) behind `PaperParser`,
  with locator/bounding-box preservation and graceful fallback when Java 11+ is absent.
- Add optional `DoclingPaperParser` (MIT) adapter.
- Implement deterministic claim/table quote verification against parsed JSON output.
- Build a small curated fixture of open-access papers (CC-BY/arXiv) for regression tests.

## Milestone 3 — Read-Only Repository Intelligence & Reconciliation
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
