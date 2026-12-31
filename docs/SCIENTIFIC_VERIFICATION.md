# Scientific Verification Model

A core design rule of Scientist Bot is:

> **The LLM is never the sole authority for whether a scientific result is reproduced.**

## Six Separate Evidence Levels (Never Conflated)

1. **Paper evidence verified against a parsed source:** `source_sha256` matches
   the parsed `StructuredPaper`, verbatim quote matches inside the source, and
   the locator agrees with the matched page/element/bbox location. Caller-supplied
   `verified: true` flags are ignored.
2. **Static repository declarations (`declared`):** value exists in a source or
   config declaration; consumption is NOT proven (`needs_review`).
3. **Static references (`referenced`):** static AST found a reference to the
   name/attribute; runtime consumption is NOT proven (`needs_review`).
4. **Proven consumption (`confirmed_consumed`):** explicit evidence demonstrates
   the setting reaches the executed experiment path (only this state may qualify
   as `resolved` in reconciliation).
5. **Runtime execution:** recorded in `execution_result.json` and executor logs.
6. **Independently evaluated experimental results:** recomputed from raw inputs
   and saved output artifacts (`independent_evaluation.json`), never trusted
   from an LLM or runner self-report.

## Verification Layers

1. **Schema integrity (Pydantic v2, `extra="forbid"`):**
   Every stage artifact (`target.json`, `configuration_audit.json`,
   `dataset_license_audit.json`, `execution_manifest.json`,
   `approval_record.json`, `execution_result.json`,
   `independent_evaluation.json`, `provenance.json`, `final_report.json`) must
   conform to a strict schema with no undocumented extra fields.
2. **Evidence grounding:**
   Paper claims must carry verbatim quotes and locators (`verify_text_evidence`);
   code claims must reference safe relative paths and verifiable snippets inside
   the repository (`verify_code_evidence`).
3. **Cryptographic hash chain (SHA-256):**
   - `configuration_audit.target_sha256` binds to `target.json`.
   - `execution_manifest.{target,audit,dataset_audit}_sha256` bind upstream
     contracts into a frozen execution spec.
   - `approval_record.manifest_sha256` binds approval to the exact frozen spec.
   - `execution_result.manifest_sha256` binds execution output to that spec.
   - `provenance.json` records SHA-256 digests and byte sizes for every core
     input and output artifact.
4. **Independent metric calculation:**
   The evaluator (`scientist_bot.verification.evaluator`) ignores the runner's
   summary metric and recomputes RMSE, MAE, and R² directly from raw input CSV
   ground truth and predicted rows. If the runner's self-reported metric differs
   from the independent recomputation beyond `1e-9`, the verdict is downgraded to
   `needs_review`.
5. **Anti-substitution report validation:**
   `validate_run_directory` checks that `final_report.json` cannot alter the
   selected experiment, metric name, frozen target value, execution status, or
   verdict emitted by the independent evaluator.
6. **Synthetic disclosure enforcement:**
   Synthetic runs must set `is_synthetic=True` and include `"synthetic"` in the
   final report disclaimer.
7. **Static repository reconciliation integrity:**
   Static AST, config, and R lexical parsers (`r_lexical_static_v1`) distinguish
   `literal`, `computed_expression`, `env_var`, `inherited`, and `unresolved`
   values, and distinguish `declared` from `referenced` evidence states without
   claiming `confirmed_consumed`. Ambiguous, conflicting, or unverified settings
   emit `needs_review` or `unresolved` — never fabricated matches. Absence of
   static evidence is never claimed as proof of runtime absence.
8. **Dataset audit integrity:**
   Independent CSV auditing (`scientist_bot.analysis.dataset_audit`) recomputes
   SHA-256 directly from disk bytes, flags trailing empty/unnamed columns and
   row-length mismatches instead of silently dropping them, checks duplicates and
   class balance, and separates dataset, code repository, and API/service licenses.
9. **R static-analysis limitations:**
   `r_lexical_static_v1` is a zero-execution pure-Python lexical/structural subset
   scanner, NOT full R grammar equivalence or native `base::parse()`. Dynamic
   evaluation, S3/S4 dispatch, and non-standard evaluation are not resolved.
   Unverified package versions remain `unresolved`; no lockfile is guessed.
10. **Independent Brier-score verification & immutable authorization binding:**
    `evaluate_brier_predictions()` hashes exact single-read byte snapshots of
    both CSVs, enforces strict UTF-8, byte/row bounds, unique headers, matching
    row lengths, ID alignment, binary labels, and finite probabilities in
    `[0, 1]`, keeping calibration strictly separate from threshold-dependent
    metrics. Real container runs recompute `hash_execution_manifest(manifest)`
    inside the gate (rejecting stale/forged hashes), verify `approval.run_id`,
    `approval.run_kind`, `target_frozen=True`, zero `unresolved_blockers`,
    canonical and mounted dataset SHA-256 bindings (with transformation notes +
    comparison evidence if a derived dataset differs from canonical UCI), and
    every immutable DOI/commit/artifact hash across packet and manifest.
11. **Acyclic approval-packet hashing & snapshot-only workspace isolation:**
    Hashes form a strict acyclic chain: `ExecutionManifest` →
    `manifest_sha256` → `ScientificApprovalPacket` (no self-hash) →
    `approval_packet_sha256` → `ApprovalRecord`. Derived execution datasets
    require a bounded, strict-UTF-8, hash-bound `DatasetComparisonEvidence`
    matching every count, schema version, and `structural_differences` entry in
    `DatasetComparisonReport`. `ExecutionInputSnapshot` copies **only**
    explicitly declared inputs (script, dataset, and any declared helpers) into
    owner-only read-only (`0o400`/`0o500`) per-run directories; real Docker runs
    mount a clean snapshot workspace (`snapshots/<id>/workspace:/workspace:ro`)
    and **never** expose the original research repository directory.
    `ExecutionResult` retains every input, snapshot, packet, manifest,
    comparison-report, and image-digest hash — though a zero container exit
    never proves scientific correctness.
12. **Honest security limits:**
    Hashes protect record integrity and detect accidental/unauthorized changes,
    and read-only permissions prevent accidental edits — they do **not**
    provide cryptographic human identity verification, digital signatures, or
    protection against a privileged host attacker or same-user `chmod`.
