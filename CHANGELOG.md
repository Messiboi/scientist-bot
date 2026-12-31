# Changelog

All notable changes to Scientist Bot will be documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased] — Final Post-Build Evidence Gate Correction

### Fixed / Hardened
- Bound `verify_runtime_build_evidence()` directly to persisted
  `docker/case_a/build_authorization_manifest.json` and
  `build_authorization_record.json` on disk (blocking in-memory
  ready/approved overrides when persisted files are `proposal_unbuilt`/`pending`,
  rejecting symlinks, traversal, and stale hashes).
- Added mandatory `session_info_file` verification to
  `verify_runtime_build_evidence()` checking actual non-symlink, non-empty
  UTF-8 `sessionInfo.txt` bytes against `RuntimeBuildRecord.session_info_sha256`.
- Added regression tests covering in-memory override rejection and missing,
  symlinked, and altered `sessionInfo.txt` files; kept all approvals strictly
  `pending`, manifest `proposal_unbuilt`, runtime unapproved, and target unfrozen.

## [Unreleased] — Milestone 4D.11: Bind Post-Build Evidence & Stage Build Context

### Fixed / Hardened
- Bound `verify_runtime_build_evidence()` directly to
  `manifest.ppm_binary_manifest_path` inside `repo_root` (zero symlink
  components, raw file SHA-256 checked against
  `manifest.docker_build_context_files`, canonical SHA-256 checked against
  `manifest.ppm_binary_manifest_sha256`, single read with zero TOCTOU).
- Removed caller-overridable `expected_closure_count` parameter; locked
  immutable `CASE_A_EXPECTED_CLOSURE_COUNT = 118` across
  `RuntimeBuildRecord.validate_against_build()` and
  `verify_runtime_build_evidence()`.
- Updated `scripts/build_case_a_runtime.py` to stage hash-verified build
  context files into a read-only (`0o400`) temporary directory, re-verify
  staged hashes immediately before calling Docker, and renamed the network flag
  to `--acknowledge-unrestricted-build-network`.
- Added M4D.11 regression tests covering substituted PPM manifests, raw byte
  mismatches, symlinked parent directories, closure-count override attempts,
  and pre-invocation context mutations; kept all approvals strictly `pending`.

## [Unreleased] — Milestone 4D.10: Persisted Binding, Closure Strictness & Build Entrypoint

### Fixed / Added
- Bound `verify_build_authorization_preflight()` directly to persisted
  `docker/case_a/build_authorization_manifest.json` and
  `build_authorization_record.json` on disk (strict symlink-safe loading +
  canonical comparison), preventing in-memory `model_copy()` bypasses.
- Closed the package-closure gap in `RuntimeBuildRecord.validate_against_build()`
  to require exact integer `expected_total == 118`, `exact_matches == 118`,
  `missing == 0`, `version_mismatches == 0`, and `unexpected == 0`; added
  `verify_runtime_build_evidence()` recomputing SHA-256 and closure comparisons
  directly from actual `installed_packages.csv` and closure-report bytes.
- Reconciled PPM source/binary claims across `docker/case_a/Dockerfile`,
  `build_authorization_manifest.json`, `runtime_manifest.json`, and
  `docs/CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md` (Section 4 + Section 13).
- Added single fail-closed guarded build entrypoint
  `scripts/build_case_a_runtime.py` (check-only default, requires explicit
  `--execute-build` and `--acknowledge-undeclared-network-isolation` when
  network enforcement is `declaration_only_not_enforced`).
- Added M4D.10 regression tests; kept all approval statuses strictly `pending`,
  `manifest.status = proposal_unbuilt`, `target_frozen = false`,
  `runtime approved = false`, and `runtime_image_identity = null`.

## [Unreleased] — Milestone 4D.9: Build Authorization Gate Hardening

### Fixed / Added
- Fixed `BuildAuthorizationRecord.validate_build_readiness()` status bypass:
  build readiness now strictly requires
  `BuildAuthorizationManifest.status == "ready_for_build_approval"` and rejects
  `proposal_unbuilt`.
- Added `src/scientist_bot/core/build_preflight.py` with byte-level,
  symlink-safe repository verification (`verify_build_authorization_preflight`),
  default-deny `.dockerignore` validation, strict `installed_packages.csv`
  parsing, and deterministic 118-package closure comparison
  (`compare_installed_packages_to_manifest`).
- Strengthened `RuntimeBuildRecord` with `validate_against_build()` requiring
  verified `Matrix >= 1.0-6`, `session_info_sha256`,
  `installed_packages_sha256`, all 10 direct packages loaded, and verified
  118-package closure summary.
- Added default-deny repo-root `.dockerignore` (`93e3839bdb50...`), added
  `Priority` column to `docker/case_a/Dockerfile` (`1806ef599459...`), marked
  `network_enforcement_mode: "declaration_only_not_enforced"`, and documented
  the prefetch-and-offline-build enforcement design in
  `docs/CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md` (Section 12).
- Updated `docker/case_a/build_authorization_manifest.json` (`c21fdde3daba...`),
  `build_authorization_record.json` (still `pending`), and
  `runtime_manifest.json` (still unbuilt/unapproved); kept all 3 research
  approval decisions `pending` and `target_frozen = false`.

## [Unreleased] — Milestone 4D.8: Final Build Prep, Image Identity & Gate Separation

### Added / Updated
- Separated upstream `base_image_digest` from final `runtime_image_identity`
  (`approved_image_digest`) across `src/scientist_bot/schemas/execution.py` and
  `src/scientist_bot/adapters/docker_backend.py`; added support for local
  content-addressed Docker image IDs (`sha256:<64-hex>`) alongside registry
  `<repo>@sha256:<64-hex>` digests without weakening tag/short-ID rejection.
- Added separate typed build authorization contracts
  (`BuildAuthorizationManifest`, `BuildAuthorizationRecord` with `Literal[False]`
  execution/network/GPU/paid locks, `hash_build_manifest`, `RuntimeBuildRecord`).
- Finalized dataset comparison evidence
  `docs/evidence/case_a_dataset_comparison_uci_vs_author.json`
  (`2130fcbcc864a6992bf2ea446a95adef64a3abd19e02ec0ada507bf43a49bdd6`,
  `569` rows × `32` comparable columns, `0` mismatches).
- Created unapproved derived wrapper proposal
  `docker/case_a/R Script_derived_wrapper.R`
  (`5fc788efd40f01cfa0edbaee19cd9f900a11c2790f11f402b33f010de41f5cb9`) matching
  `evaluate_brier_predictions()` (`test_labels.csv` + `test_predictions_enet.csv`)
  while preserving all original author methodology.
- Updated unbuilt `docker/case_a/Dockerfile` (`fb0d77b9...`),
  `docker/case_a/runtime_manifest.json`,
  `docker/case_a/build_authorization_manifest.json` (`27867fec...`),
  `docker/case_a/build_authorization_record.json` (`pending`),
  `docs/CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md`, and
  `docs/CASE_A_APPROVAL_PACKET.md`.
- Kept all scientific approval decisions strictly `pending` and
  `target_frozen = false`.

## [Unreleased] — Milestone 4D.7: Reproducible ARM64 Platform Evidence Lock

### Added / Locked
- Added committed metadata-only verifier
  `scripts/query_case_a_platform_provenance.py` and offline tests
  `tests/test_case_a_platform_provenance.py` (strict `4.5-noble-arm64` PPM `HEAD`
  binary-tag validation, redirect recording preserving `HEAD`, non-HTTPS
  redirect rejection, dpkg version ordering, virtual `Provides` resolution, and
  `Release` `SHA256` index verification).
- Committed deterministic canonical manifests (zero volatile metadata, zero
  archives downloaded):
  - `docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json`
    (`canonical_sha256: 7c2749de553f4ad25f0bcdc2ac899757396aed4ad9a180556c19b5755b83902c`,
    `118/118` `confirmed_binary`).
  - `docs/evidence/case_a_ubuntu_arm64_apt_20260129T000000Z.json`
    (`canonical_sha256: aa6561897f949988a7dddf8103682135feba1b6ea39774500471c2c12489ff4a`,
    `8/8` `Release` hashes matched, `13` direct + `1` virtual `Provides`).
- Updated `docs/CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md` (Section 10) with the
  four separate evidence categories, official two-stanza Deb822 `Snapshot:`
  configuration, exact `Release` and `Packages.gz` SHA-256s, and
  `packageVersion("Matrix")` build-time check requirement.
- Kept all approval JSON decisions strictly `pending`, `target_frozen = false`,
  runtime `approved = false`, and `approved_image_digest = null`.

## [Unreleased] — Milestone 4D.6: Compatibility & Binary Availability Verification

### Added / Updated
- Upgraded `scripts/query_ppm_provenance.py` with structured dependency
  constraint parsing (`Depends`/`Imports`/`LinkingTo`, R `4.5.0` validation,
  honest `unverified_base_constraints` tracking), HTTP `HEAD` binary-header
  classification, and separate deterministic `canonical_data` / `canonical_sha256`
  vs. volatile `retrieval_metadata`.
- Verified `2026-01-29` (`346/346` satisfied, `0` conflicts/missing/R-incompat;
  `1` unverified base constraint `glmnet -> Matrix >= 1.0-6`) and `2026-07-28`
  (`345/345` satisfied).
- Confirmed via `HTTP HEAD` (zero archives downloaded) that all `118/118`
  packages in the `2026-01-29` closure return `X-Package-Type: binary` and
  `X-Package-Binary-Tag: 4.5-noble-arm64`.
- Verified Ubuntu Noble `20260129T000000Z` ARM64 metadata (`4/4` suites,
  `14/14` requested OS packages resolvable; `libfreetype6-dev` provided by
  `libfreetype-dev 2.13.2+dfsg-1build3`) and documented proposed Deb822 config.
- Expanded offline unit tests in `tests/test_ppm_provenance.py`; kept all
  approval JSON statuses strictly `pending`.

## [Unreleased] — Milestone 4D.5: Exact Snapshot Resolution & Reproducible Evidence

### Added / Updated
- Added reusable stdlib metadata-only resolver `scripts/query_ppm_provenance.py`
  and offline unit tests `tests/test_ppm_provenance.py` (DCF parsing, hard
  runtime closure excluding `Suggests`, nearest-earlier snapshot resolution,
  SHA-256 hashing of raw `PACKAGES` bytes).
- Resolved exact PPM snapshot dates (`2025-12-15`, `2026-01-29`, `2026-07-28`)
  via `__api__/repos/cran/transaction-dates` (`exact_match=True` for all three)
  and generated independent complete closures (`118` packages at `2026-01-29`,
  `119` packages at `2026-07-28`, raw SHA-256s recorded).
- Proven `linux/arm64` PPM `PACKAGES` URLs return source fallback bytes
  (`has_Built=False`); corrected `libtiff5-dev` transitional-package note on
  Ubuntu Noble and verified `snapshot.ubuntu.com` `HTTP 200`.
- Refreshed `docs/CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md`,
  `docs/CASE_A_APPROVAL_PACKET.md`, and `docs/CASE_A_R_DEPENDENCY_PROVENANCE.md`
  while keeping all approval JSON statuses strictly `pending`.

## [Unreleased] — Milestone 4D.4: Case A Runtime Provenance Preflight

### Added
- Added `docs/CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md` (metadata-only; zero
  installs, zero layer pulls, zero execution, zero approval changes):
  - Verified `rocker/r-ver:4.5.0` OCI index digest
    (`sha256:f97b4944...`) and `linux/arm64` child-manifest digest
    (`sha256:ae8a036c...`) via Docker Hub API & Registry v2.
  - Queried Posit Package Manager `PACKAGES` metadata at `2025-12-15`,
    `2026-01-29`, and `2026-07-28`, flagging the major `glmnet 4.1-10 -> 5.0`
    bump and resolving the complete 119-package closure (`2026-07-28`).
  - Documented minimal proposed derived R wrapper diff preserving original
    methodology and keeping all approvals `pending`.

## [Unreleased] — Milestone 4D.3: Snapshot-Only Workspace Isolation

### Changed / Hardened
- Removed the original repository working-directory mount from
  `DockerIsolatedBackend.execute()` for all real executions; containers now
  mount only the clean verified snapshot workspace (`/workspace:ro`), script,
  dataset, and explicitly declared additional inputs (`artifacts/:rw` only
  writable mount).
- Added `AdditionalInputDeclaration`, `SnapshotInputFile`, snapshot-root
  containment checks, parent-symlink checks (`snapshots/`), unexpected-file
  rejection, and `additional_input_hashes` bindings across manifest, approval
  packet, snapshot, and `ExecutionResult`.
- Hardened `verify_dataset_comparison_report()` with `max_bytes`, strict UTF-8,
  `schema_version`, `max_abs_numeric_diff` finiteness, and
  `structural_differences` list consistency checks.
- Extended `ExecutionResult` provenance with `approval_packet_sha256`,
  `snapshot_id`, `script_sha256`, `dataset_sha256`, `additional_input_hashes`,
  `image_digest`, and `comparison_report_sha256`.
- Added `tests/test_snapshot_workspace_isolation.py`.

## [Unreleased] — Milestone 4D.2: Packet Hashing, Comparison Evidence & Snapshots

### Added / Hardened
- Implemented acyclic `hash_scientific_approval_packet(packet)` and bound
  `approval_packet_sha256` on `ApprovalRecord` + `approved_image_digest` on
  `ScientificApprovalPacket`.
- Replaced free-form `dataset_comparison_evidence` string with typed,
  hash-bound `DatasetComparisonEvidence` and disk-verifying
  `verify_dataset_comparison_report()` (`src/scientist_bot/core/input_snapshot.py`).
- Added single-write read-only `ExecutionInputSnapshot` preparation &
  pre-launch re-verification (`prepare_execution_input_snapshot`,
  `verify_execution_input_snapshot`), refusing symlinks and overwrites.
- Updated `DockerIsolatedBackend.execute()` to enforce the full 13-point
  approval/hash/comparison/snapshot/image-digest chain before invoking Docker.
- Added adversarial regression tests proving every rejection leaves the mocked
  Docker runner uninvoked.

## [Unreleased] — Milestone 4D.1: Authorization Binding & Evaluation Hardening

### Changed / Hardened
- Strengthened `ScientificApprovalPacket.all_approved()` to require
  `target_frozen=True`, zero `unresolved_blockers`, and non-empty approver +
  timestamp on all 3 decisions; added `validate_execution_readiness()` comparing
  actual immutable run ID, run kind, study DOI, PDF SHA-256, repo URL/commit,
  dataset DOI/SHA-256, execution dataset SHA-256 (requiring transformation note
  + comparison evidence when derived), target/audit/script hashes, and canonical
  manifest SHA-256.
- Added `hash_execution_manifest()` and made `DockerIsolatedBackend.execute()`
  recompute canonical manifest hashes internally, enforce `approval.run_id` /
  `approval.run_kind`, and require explicit mounted dataset SHA-256 verification
  for all non-synthetic executions.
- Explicitly documented that approval records are human attestations only (not
  cryptographic digital signatures or verified identities).
- Hardened `evaluate_brier_predictions()` with single-read byte snapshots,
  configurable `max_bytes`/`max_rows`, strict UTF-8 decoding, duplicate-header
  rejection, and malformed-row rejection.
- Added independent PMC-hosted Eq. 12 corroboration
  (`https://pmc.ncbi.nlm.nih.gov/articles/PMC13412056/pdf/`, Section 4.4.1, p. 9)
  to `docs/CASE_A_APPROVAL_PACKET.md`, `examples/case_a_approval_packet.json`,
  and `docs/CASE_A_PREFLIGHT_REPORT.md` without asserting byte-identity to the
  PLOS PDF and keeping all decisions `pending`.

## [Unreleased] — Milestone 4D: Execution Safety, Human Approval & Isolated R Prep

### Added / Changed
- Hardened `compare_csv_datasets()` with `max_bytes` on both inputs, strict UTF-8
  decoding (no silent replacement), and single-read SHA-256 hashing across CSV
  and R static analyzers.
- Added `ScientificApprovalDecision` and 3-decision `ScientificApprovalPacket`
  (`src/scientist_bot/schemas/execution.py`) plus
  `build_pending_case_a_approval_packet()`, `docs/CASE_A_APPROVAL_PACKET.md`,
  and `examples/case_a_approval_packet.json` (all decisions strictly `pending`).
- Documented primary-source R package provenance (licenses verified; all 10
  versions honestly `unresolved`) in `docs/CASE_A_R_DEPENDENCY_PROVENANCE.md`.
- Added proposed unbuilt Docker R 4.5.0 ARM64 runtime files
  (`docker/case_a/Dockerfile`, `docker/case_a/runtime_manifest.json`,
  `docs/DOCKER_ISOLATION_DESIGN.md`) and implemented mock-tested
  `DockerIsolatedBackend` (`src/scientist_bot/adapters/docker_backend.py`).
- Added independent binary Brier-score evaluator (`compute_brier_score`,
  `evaluate_brier_predictions`) in `src/scientist_bot/verification/evaluator.py`.
- Added tests: `tests/test_docker_backend_and_approval.py`,
  `tests/test_brier_evaluator.py`, and encoding/size-limit tests in
  `tests/test_dataset_audit.py` and `tests/test_r_analyzer.py`.
- Updated Case A planner context with `r-static-analyzer` and `dataset-auditor`.

## [Unreleased] — Milestone 4C: R Scientific Intelligence & Dataset Audit Engine

### Added
- Typed R static analysis and runtime/dependency contracts
  (`src/scientist_bot/schemas/r_analysis.py`) and dataset audit contracts
  (`src/scientist_bot/schemas/dataset_audit.py`). Added `"r_static"` to
  `ParserType`.
- Zero-execution pure-Python R static analyzer (`r_lexical_static_v1`,
  `src/scientist_bot/adapters/r_analyzer.py`) with `analyze_r_source`,
  `analyze_r_file`, `build_r_dependency_manifest`, and `build_r_runtime_spec`
  (never executes `Rscript`, never guesses package versions or creates a fake
  `renv.lock`).
- Independent CSV dataset auditor and cell-by-cell comparator
  (`src/scientist_bot/analysis/dataset_audit.py`) detecting trailing empty
  columns, row-length mismatches, duplicates, missingness, class balance, hash
  mismatches, and separate data/code/API license metadata.
- Integrated R static records into `repo_intelligence.py`, extended
  `build_reconciliation_knowledge_graph()` with script, dataset-loader, and
  metric-definition nodes, registered built-in approved `r-static-analyzer` and
  `dataset-auditor` tools in `ToolRegistry`, and updated Case A brief/plan.
- CLI commands: `scientist inspect-r` and `scientist audit-dataset`.
- Tests: `tests/test_r_analyzer.py` and `tests/test_dataset_audit.py` (including
  malicious R payload inertness tests and trailing-column/hash/duplicate tests).
- Revalidated Case A artifacts statically in `docs/CASE_A_PREFLIGHT_REPORT.md`
  (no R execution performed).

## [Unreleased] — Milestone 4B: Research Planning, Local Ollama & Tool Selection

### Added
- Typed planning contracts (`src/scientist_bot/schemas/planning.py`),
  deterministic DAG planner/validator (`src/scientist_bot/planning/planner.py`),
  and task-oriented tool selector / `ToolGapProposal` generator
  (`src/scientist_bot/tools/selector.py`).
- Optional local loopback-only `OllamaModelProvider` (stdlib `urllib.request`,
  checks `/api/tags`, never pulls weights, zero new deps).
- AxonOS backend design dataclasses (`AxonOSResourceProfile`, `AxonOSJobSpec`,
  `AxonOSAccountingRecord`); execution remains disabled (`NotImplementedError`).
- CLI commands: `plan-research`, `inspect-plan`, `validate-plan`.
- Provisional Case A brief (`examples/case_a_research_brief.json`) and docs
  (`docs/RESEARCH_PLANNING.md`, `docs/AXONOS_BACKEND_DESIGN.md`).
- Fixed roadmap wording to remove reference to optional commercial APIs.

## [Unreleased] — Milestone 4A: Case A Preflight & PDF Binding Hardening

### Changed / Added
- Bound `StructuredPaper` verification directly to actual original PDF bytes via
  `original_pdf_path` / `ReconciliationReport.original_pdf_sha256` and CLI
  `audit-config --paper-pdf`. Missing or mismatched original PDFs fail
  verification for real-reproduction targets.
- Tightened `_locator_matches()` to require an explicit matching element ID
  (rejecting page-only and bbox-only locators).
- Added 8+ unit/CLI tests covering exact locator, wrong element, wrong page,
  page-only, bbox-only, missing original PDF, and tampered PDF hash binding.
- Added [docs/CASE_A_PREFLIGHT_REPORT.md](docs/CASE_A_PREFLIGHT_REPORT.md) for
  provisional Case A candidate `10.1371/journal.pone.0353489` (static audit
  only; no experiment executed, no target frozen).

## [Unreleased] — Milestone 3.1: Evidence Trust Boundaries & Git Tests

### Changed / Fixed
- `reconcile_paper_and_repo()` now requires and independently verifies every
  requirement against a parsed `StructuredPaper` (`source_sha256`, verbatim
  quote via `verify_quote_in_structured_paper`, and locator match). Caller
  `verified: true` flags are ignored, and synthetic papers are rejected for
  real-reproduction targets.
- Unverified paper requirements are never counted as verified matches and never
  produce `match` or `published_claim`/`supports` KG nodes.
- Only `confirmed_consumed` literals with verified paper evidence and no
  cross-file conflicts qualify as `resolved`; `declared` and `referenced`
  settings remain `needs_review`.
- CLI `audit-config` now accepts `--paper` (or auto-loads
  `<run_dir>/paper/structured_paper.json`) and performs verification itself.
- Added private `_acquire_from_remote(..., allow_local_protocol=...)` test seam
  and real offline bare-Git fixture tests verifying pinned commits, no-checkout
  snapshots, disabled hooks, symlink/submodule skipping, LFS pointer detection,
  and file-count/size limits while keeping public `acquire()` HTTPS-GitHub-only.

## [Unreleased] — Milestone 3: Repository Intelligence & Reconciliation

### Added
- `GitHubRepoAcquirer`: safe public GitHub HTTPS no-checkout acquisition with
  immutable commit pinning, hook/filter/LFS/symlink/submodule disabling, and
  configurable size/file limits (`subprocess`, `shell=False`).
- Safe static parsers: Python AST (`ast.parse` + `ast.literal_eval`), JSON,
  TOML (`tomllib` / optional `tomli`), optional safe YAML (`PyYAML`,
  `safe_load` only), INI/CFG (`interpolation=None`), and inert `.ipynb` cells.
- `analyze_repository_directory`, `reconcile_paper_and_repo`, and
  `build_reconciliation_knowledge_graph` under `scientist_bot.analysis`.
- Synthetic paper/repository reconciliation pair demonstrating matches,
  conflicts, missing requirements, undocumented defaults, computed/env-var
  ambiguities, metric candidates, LFS pointers, symlinks, and unexecuted
  malicious `setup.py`/`.sh` files.
- CLI commands: `inspect-repo`, `audit-config`, `inspect-config`, `audit-report`.
- Security & architecture docs: `docs/REPOSITORY_INTELLIGENCE.md`,
  `docs/CONFIGURATION_RECONCILIATION.md`, `docs/UNTRUSTED_REPOSITORY_SECURITY.md`.
- Upgraded CI `actions/setup-java` from `v4` to `v5` and added optional `yaml`
  extra verification to the `pdf-integration` job.

## [Unreleased] — Milestone 2: Paper Intelligence & Zero-Cost Governance

### Added
- `OpenDataLoaderPaperParser` optional offline PDF parser adapter (`pdf-opendataloader`
  extra, `opendataloader-pdf==2.7.0`, Apache-2.0, zero Python deps, Java 11+,
  `hybrid=None`) with page numbers, bounding boxes, table rows, honest
  caption-only figure reporting, completeness warnings, and PDF SHA-256 hashing.
- `StructuredPaper`, `PaperElement`, `PaperTable`, `PaperFigure`,
  `PaperParseMetadata`, and `QuoteVerificationResult` contracts plus
  `verify_quote_in_structured_paper()`.
- `scientist parse-paper <pdf-path> [--output] [--verify-quote] [--json]` CLI command.
- Scientific Tool Intelligence Layer (`ToolCapabilityManifest`,
  `ToolEvaluationResult`, `evaluate_tool_manifest`, `ToolRegistry`, and initial
  audited tool catalog).
- Scientific Knowledge Graph contracts (`KGNode`, `KGEdge`,
  `ProvenanceMetadata`, `KnowledgeGraph`) enforcing epistemic separation and
  provenance anchors on verified conclusions.
- `ModelProviderDescriptor` zero-cost/KYC/no-auto-download policy validator.
- CC0 synthetic 2-page PDF test fixture (`tests/fixtures/synthetic_paper.pdf`).
- Governance documentation: `ZERO_COST_POLICY.md`, `SCIENTIFIC_TOOL_REGISTRY.md`,
  `DOMAIN_INTEGRATION_ROADMAP.md`, `docs/SCIENTIFIC_KNOWLEDGE_GRAPH.md`,
  `docs/INTEGRATION_POLICY.md`, `docs/RESEARCH_CASES.md`.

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
