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

## Milestone 3 — Read-Only Repository Intelligence & Reconciliation (Complete)
- Safe public GitHub HTTPS no-checkout acquisition (`GitHubRepoAcquirer`) with
  immutable commit pinning, hook/filter/LFS/symlink/submodule disabling, and
  configurable size/file limits.
- Static-only parsers for Python AST, JSON, TOML, optional safe YAML (`PyYAML`),
  INI/CFG (`interpolation=None`), and inert Jupyter notebooks.
- Bidirectional paper-vs-code reconciliation (`reconcile_paper_and_repo`)
  emitting `ConfigurationAudit`, `ReconciliationReport`, and `KnowledgeGraph`.
- CLI commands: `inspect-repo`, `audit-config`, `inspect-config`, `audit-report`.
- Reproducible synthetic paper/repo fixture proving malicious `setup.py` /
  `install.sh` remain unexecuted.
- Security/architecture docs: `docs/REPOSITORY_INTELLIGENCE.md`,
  `docs/CONFIGURATION_RECONCILIATION.md`, `docs/UNTRUSTED_REPOSITORY_SECURITY.md`.

## Milestone 3.1 — Evidence Trust Boundaries & Offline Git Tests (Complete)
- Enforced independent `StructuredPaper` verification (`source_sha256`, verbatim
  quote, locator match) ignoring caller-supplied `verified: true` flags, and
  blocking synthetic papers on real-reproduction targets.
- Enforced strict `declared` / `referenced` / `confirmed_consumed` resolution
  semantics so static declarations/references remain `needs_review`.
- Added offline local bare-Git repository fixture tests exercising
  `GitHubRepoAcquirer`'s internal no-checkout acquisition path safely.

## Milestone 4A — Case A Real-Paper Candidate Preflight (Complete)
- Hardened `_locator_matches()` (rejects page-only and bbox-only locators) and
  bound `StructuredPaper` to actual original PDF bytes via `original_pdf_path`
  / `original_pdf_sha256`.
- Acquired & statically audited PLOS ONE `10.1371/journal.pone.0353489` (CC BY),
  UCI WDBC `10.24432/C5DW2B` (CC BY 4.0; verified 0 mismatches vs GitHub
  `data.csv`), and author repo at `788f6280c2bc823d55885b0044ba18a564e24ef1` (MIT).
- Produced [docs/CASE_A_PREFLIGHT_REPORT.md](CASE_A_PREFLIGHT_REPORT.md) with
  provisional target proposal (`Elastic-Net Brier = 0.012 ± 0.0005`), documented
  Youden `y_test` leakage, unstratified `cv.glmnet` discrepancy, and blockers.
- Zero experiment execution performed.

## Milestone 4B — Research Intelligence & Multi-Tool Orchestration Core (Complete)
- Typed planning schemas (`ResearchBrief`, `ResearchPlan`, `ResearchTask`,
  `ResearchTaskDependency`, `ToolSelection`, `ToolGapProposal`,
  `ResourceEstimate`, `ResearchPlanValidation`, `PlanApprovalRecord`) enforcing
  `budget_usd == 0.0` and human approval for non-synthetic plans.
- Deterministic DAG planner & validator (unique IDs, missing deps, cycle
  detection, parallel stages, output ownership, artifact contracts, tool/dataset
  blockers, canonical SHA-256 approval invalidation).
- Local-only `OllamaModelProvider` (loopback-only, checks `/api/tags`, never
  pulls weights, strict JSON validation; no paid/commercial API dependencies or
  default fallbacks).
- Task-oriented `select_tool_for_task()` & `ToolGapProposal` generation.
- CLI commands: `plan-research`, `inspect-plan`, `validate-plan`.
- Provisional Case A brief (`examples/case_a_research_brief.json`) and candidate
  plan anchored to `docs/CASE_A_PREFLIGHT_REPORT.md` (unfrozen, unexecuted).
- AxonOS backend design contracts (`AxonOSResourceProfile`, `AxonOSJobSpec`,
  `AxonOSAccountingRecord`); execution remains disabled (`NotImplementedError`).

## Milestone 4C — R Scientific Intelligence & Dataset Audit Engine (Complete)
- Zero-execution pure-Python R static analyzer (`r_lexical_static_v1`,
  `src/scientist_bot/adapters/r_analyzer.py`) with `RStaticAnalysisReport`,
  `RDependencyManifest`, and `RRuntimeSpec` (no guessed versions, no fabricated
  `renv.lock`, symlink/size guards, security-risk & Case A finding detectors).
- Independent CSV dataset auditor and cell-by-cell comparator
  (`src/scientist_bot/analysis/dataset_audit.py`) with explicit trailing-empty
  column reporting and separated data/code/API licence records.
- Integrated R static records into `repo_intelligence.py`, language-independent
  reconciliation, `KnowledgeGraph`, `ToolRegistry` (`r-static-analyzer`,
  `dataset-auditor`), and `build_case_a_research_brief_and_plan()`.
- CLI commands: `scientist inspect-r`, `scientist audit-dataset`.
- Revalidated Case A artifacts statically (no R execution; target unfrozen).

## Milestone 4D — Execution Safety, Human Approval & Isolated R Runtime Prep (Complete)
- Hardened `compare_csv_datasets()` (`max_bytes` on both files), strict UTF-8
  decoding, and single-read SHA-256 hashing across CSV and R analyzers.
- Added `ScientificApprovalDecision` & 3-decision `ScientificApprovalPacket`
  (strictly defaulting to `pending`) and published
  [docs/CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md) +
  `examples/case_a_approval_packet.json`.
- Investigated all 10 Case A R packages via primary sources without installing
  or guessing versions ([docs/CASE_A_R_DEPENDENCY_PROVENANCE.md](CASE_A_R_DEPENDENCY_PROVENANCE.md)).
- Designed proposed unbuilt Docker R 4.5.0 ARM64 runtime
  (`docker/case_a/Dockerfile`, `docker/case_a/runtime_manifest.json`,
  [docs/DOCKER_ISOLATION_DESIGN.md](DOCKER_ISOLATION_DESIGN.md)).
- Implemented & mock-tested `DockerIsolatedBackend` (pinned `@sha256:...` digest,
  non-root, read-only, `--network none`, `--cap-drop ALL`, approval/hash gates).
- Added independent binary Brier-score evaluator (`compute_brier_score`,
  `evaluate_brier_predictions`).
- No R script, Docker build/container, or GPU session executed.

## Milestone 4E — First Human-Approved Controlled Reproduction (Next, Gated)
- Blocked until all 3 human decisions in `CASE_A_APPROVAL_PACKET.md` are
  explicitly approved, page-9 Brier equation glyphs are visually confirmed, and
  the `rocker/r-ver:4.5.0` ARM64 manifest digest is pinned.

## Milestone 5 — Hardened Docker Execution Backend
- Implement `DockerIsolatedBackend` (non-root, read-only rootfs, dropped caps,
  no network by default, CPU/RAM/PID limits, explicit read-only dataset mounts).
- Require human approval and dataset/licence clearance before any run.

## Milestone 6 — Controlled AxonOS NVIDIA GPU Backend & Benchmark Suite
- Validate GPU execution explicitly on AxonOS with per-job approval.
- Execute a transparent, reproducible benchmark comparing Scientist Bot against
  general-purpose chat interfaces on real paper-reproduction tasks.
