# Changelog

All notable changes to Scientist Bot will be documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-31

### Added
- Standalone Python package (`scientist-bot`) and installable `scientist` CLI
  supporting `--help`, `demo`, `inspect-run <run-id>`, and `validate <run-id>`.
- Typed Pydantic v2 contracts adapted from `AMD-AGI/Repo2Reproduce` (Apache-2.0,
  commit `6b767860b6fec56398142dea9458b6548294b2c8`) and extended for
  model-independence, dataset/licence auditing, human approval gating, SHA-256
  provenance ledgers, independent evaluation, and synthetic labeling.
- Core runtime primitives: path-traversal/symlink protection, run-ID validation,
  secret redaction, SHA-256 hashing, workflow state machine, and persistent
  per-run storage.
- Model-independent adapter interfaces (`ModelProvider`, `PaperParser`,
  `LiteratureRetriever`, `RepoInspector`, `ExecutionBackend`,
  `DomainWorkflowPack`) with safe local/stub implementations.
- Deterministic synthetic OLS demonstration (`synthetic_ols_calibration_v1`),
  explicitly labelled synthetic and requiring no API keys or GPU.
- Independent OLS metric evaluator recomputing RMSE, MAE, and R² from raw CSV
  inputs and predictions.
- Automated test suite covering schemas, security/hashing, state machine,
  approval gates, validators, evaluator, synthetic demo determinism, tampering
  detection, and CLI behaviour.
- Lightweight GitHub Actions CI workflow (lint, pytest, CLI smoke test, secret
  pattern scan).
- Full legal notices (`LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`) and core
  documentation under `docs/`.
