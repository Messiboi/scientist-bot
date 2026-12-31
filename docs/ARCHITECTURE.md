# Architecture

Scientist Bot is built around a **deterministic, model-independent core**. Language
models may later assist with extraction and reasoning, but schemas, hashes,
approval gates, and independent metric calculators remain the authoritative
verification layer.

## Pipeline Lifecycle

```text
created
  -> paper_ingested
  -> target_frozen          (TargetContract + verified quotes + SHA-256)
  -> repo_inspected         (static read-only inventory, never executes code)
  -> config_audited         (ConfigurationAudit linked to target_sha256)
  -> dataset_audited        (DatasetLicenseAudit linked to dataset_sha256)
  -> plan_ready
  -> awaiting_approval      (ExecutionManifest frozen + SHA-256)
  -> approved               (ApprovalRecord; human required for real runs)
  -> executing              (ExecutionBackend, scrubbed env, timeout, no shell)
  -> executed               (ExecutionResult + redacted executor log)
  -> verified               (IndependentEvaluation recomputed from raw outputs)
  -> reported               (FinalReport JSON/MD + complete ProvenanceLedger)
```

Any stage may transition to `blocked` or `failed`, and failures are persisted
rather than silently swallowed.

## Package Layout

| Module | Responsibility | Status (v0.1.0) |
| --- | --- | --- |
| `scientist_bot.core.security` | Path-traversal, Windows drive, symlink escape, run-ID validation, secret redaction | Implemented & tested |
| `scientist_bot.core.hashing` | SHA-256 for bytes, files, canonical JSON | Implemented & tested |
| `scientist_bot.core.state_machine` | Sequential, approval-gated lifecycle state machine | Implemented & tested |
| `scientist_bot.core.run_store` | Persistent per-run directory storage (`~/.scientist-bot/runs`) | Implemented & tested |
| `scientist_bot.schemas.*` | Strict Pydantic v2 contracts (`extra="forbid"`), including `paper.py`, `tools.py`, and `knowledge_graph.py` | Implemented & tested |
| `scientist_bot.tools.registry` | Scientific Tool Intelligence Layer & deterministic zero-cost/KYC/license gate | Implemented & tested |
| `scientist_bot.tools.selector` | Task-oriented tool selection (`approved_executable` / `candidate_inactive` / `tool_gap`) & `ToolGapProposal` | Implemented & tested |
| `scientist_bot.planning.planner` | Deterministic DAG planner, cycle/conflict/contract validator, hash-bound `PlanApprovalRecord`, Case A brief/plan | Implemented & tested |
| `scientist_bot.adapters.ollama_provider` | Optional local loopback-only `OllamaModelProvider` (no weight pulls, zero paid APIs) | Implemented & tested (mocked) |
| `scientist_bot.adapters.model_provider` | Vendor-neutral `ModelProvider` protocol + `ModelProviderDescriptor` zero-cost checks | Interface + policy + stub |
| `scientist_bot.adapters.paper_parser` | `LocalTextPaperParser` + optional offline `OpenDataLoaderPaperParser` + quote-locator verifier | Implemented & tested |
| `scientist_bot.adapters.literature` | `LiteratureRetriever` protocol (future PaperQA) | Interface + stub |
| `scientist_bot.adapters.repo_acquisition` | Safe public GitHub HTTPS no-checkout acquisition with commit pinning & size/LFS/symlink guards | Implemented & tested |
| `scientist_bot.adapters.config_parsers` | Safe static Python AST, JSON, TOML, optional YAML (`safe_load`), INI/CFG, inert notebook parsers | Implemented & tested |
| `scientist_bot.adapters.r_analyzer` | Zero-execution pure-Python R lexical/structural analyzer (`r_lexical_static_v1`), `RDependencyManifest`, `RRuntimeSpec` | Implemented & tested |
| `scientist_bot.analysis.dataset_audit` | Independent read-only CSV dataset schema, hash, trailing-column, balance auditor & cell-by-cell comparator | Implemented & tested |
| `scientist_bot.analysis.repo_intelligence` | Read-only static scientific repository intelligence analyzer (Python, R, JSON, TOML, YAML, INI, inert `.ipynb`) | Implemented & tested |
| `scientist_bot.analysis.reconciliation` | Trust-bounded bidirectional reconciliation (language-independent across Python/R/config) + `KnowledgeGraph` builder (scripts, dataset loaders, metric defs, deps, configs) | Implemented & tested |
| `scientist_bot.adapters.repo_inspector` | `RepoInspector` protocol + `StaticSafeRepoInspector` | Implemented |
| `scientist_bot.adapters.execution_backend` | `LocalControlledBackend` + `AxonOSNvidiaBackendStub` | Local implemented; GPU stubbed |
| `scientist_bot.core.input_snapshot` | Snapshot-only workspace isolation (`ExecutionInputSnapshot`, `AdditionalInputDeclaration`), symlink-free containment, no-extra-file checks, and bounded `DatasetComparisonReport` verification | Implemented & tested |
| `scientist_bot.adapters.docker_backend` | `DockerExecutionPolicy` + hardened `DockerIsolatedBackend` (13-point chain, NO original repo mount, snapshot-only `/workspace:ro`, full provenance in `ExecutionResult`) | Implemented & mock-tested (unlaunched) |
| `scientist_bot.verification.validators` | Deterministic cross-artifact, hash-chain, and provenance checks | Implemented & tested |
| `scientist_bot.verification.evaluator` | Independent OLS (RMSE/MAE/R²) & binary Brier-score recomputation (single-read byte snapshot, strict UTF-8, header/row/bound checks) | Implemented & tested |
| `scientist_bot.workflows.approval` | `HumanApprovalManager` + `build_pending_case_a_approval_packet()` (human attestation records only; not cryptographic signatures) | Implemented & tested |
| `scientist_bot.workflows.benchmark` | Objective benchmark case/result contracts | Contracts only |
| `scientist_bot.workflows.base` | Extensible `DomainWorkflowPack` protocol & registry | Contracts + registry |
| `scientist_bot.workflows.reporter` | Transparent Markdown final report renderer | Implemented & tested |
| `scientist_bot.workflows.synthetic_demo` | End-to-end deterministic SYNTHETIC OLS demo | Implemented & tested |

## Execution Separation (Local vs. Future AxonOS NVIDIA)

- **v0.1 local-first backend (`local_controlled`):** executes only approved
  local Python scripts with `shell=False`, scrubbed environment variables,
  explicit timeout, and output existence checks.
- **Planned container backend (`docker_isolated`):** hardened Docker execution
  with non-root user, read-only rootfs, dropped capabilities, network disabled
  by default, and strict resource caps. Not yet implemented.
- **Planned remote GPU backend (`axonos_nvidia_stub`):** intentionally raises
  `NotImplementedError` in v0.1. It will be implemented and tested only after
  local validation and explicit human approval.

## Multi-Agent Frameworks

Scientist Bot intentionally avoids introducing heavy multi-agent frameworks
(e.g., LangGraph, Claude Agent SDK) in the core package. Deterministic Python
orchestration keeps runs inspectable, testable, cheap, and vendor-neutral.
