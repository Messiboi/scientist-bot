# Case A Human Approval Packet — `10.1371/journal.pone.0353489`

> **APPROVAL STATUS: ALL DECISIONS `pending` — TARGET NOT FROZEN — DO NOT EXECUTE**
>
> Scientist Bot never approves, freezes, or launches real research execution on
> behalf of the human. Every decision below must be explicitly reviewed and
> signed off by a human approver before any R environment build or experiment run.

---

## 1. Study Identity

| Field | Verified Value |
| --- | --- |
| Title | *Stability and interpretability of penalized logistic regression models for breast cancer risk prediction* |
| Authors | Francis Okyere, Michael Nyanney (Department of Statistics, Florida State University) |
| Journal / Citation | *PLOS One* 21(7): e0353489 (Received Jan 29, 2026; Accepted Jun 24, 2026; Published Jul 28, 2026) |
| DOI | `10.1371/journal.pone.0353489` |
| Official Article URL | https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0353489 |
| Paper PDF SHA-256 | `acab478ab5f567ca00bef434d6af7a7b1d28384e01877d5bf51cde7289485f3d` (17 pages, CC BY) |
| Code Repository | https://github.com/francisokyeregh/breast-cancer-penalized-logistic-regression |
| Pinned Commit SHA | `788f6280c2bc823d55885b0044ba18a564e24ef1` (`LICENSE`: MIT; `README.md` notes academic/research purposes) |
| `R Script.R` SHA-256 | `2eabc8510fad73825caef2ea124e51b7ebc671ac7b8405407ac352f2189679f9` (575 lines, 19,756 bytes) |
| Official Dataset | UCI Breast Cancer Wisconsin (Diagnostic), ID `17`, DOI `10.24432/C5DW2B` (**CC BY 4.0**) |
| UCI `wdbc.data` SHA-256 | `d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a` (569 × 32, 0 missing, 0 dupes) |
| Author `data.csv` SHA-256 | `1425d9affa78ba8e53afc81d0ef8a19069ee10c4b21fe89b3cf514071b12ee33` (569 × 33 header w/ `<empty_col_32>`; 0 substantive diffs vs UCI) |

---

## 2. Proposed Primary Target (**BLOCKED — NOT FROZEN**)

- **Metric:** Elastic-Net **Brier Score** (test set, probability-based, threshold-independent)
- **Reported value:** **`0.012`** (3 decimal places)
- **Provisional tolerance:** **`±0.0005`** (half-ULP strictly from 3-decimal-place rounding precision — NOT widened to mask CV/RNG variance)
- **Exact Table 1 evidence:** `page:10:el:338:bbox:36.0,610.3,576.0,674.9`
  - Row: `['Elastic-Net', '0.522', '0.991', '1.000', '0.986', '0.999', '0.012', '43', '71', '1', '0']`
- **Surrounding prose evidence:** `page:9:el:306:bbox:36.0,442.0,546.7,469.3`
  - `"where pˆi denote the predicted probability for observation i and yi is the corresponding binary outcome. Lower Brier scores indicate better probability accuracy."`
- **Code formula locator:** `R Script.R:L148` (`brier <- mean((p_hat - y_true)^2)`), evaluated at `R Script.R:L246`.
- **Independent PMC-hosted equation corroboration:**
  - Source: `https://pmc.ncbi.nlm.nih.gov/articles/PMC13412056/pdf/`
  - Location: Section 4.4.1, **Equation 12**, page 9: `Brier = (1/n) × sum((p_hat_i - y_i)^2)`
  - *Provenance note:* This PMC-hosted copy corroborates the published equation; its bytes have **not** been proven identical to the PLOS PDF (`acab478ab5...`).
- **Metric & runtime evidence separation (Milestone 4D.5 refresh):**
  - **Metric definition:** Verified from publisher PDF text extraction (`page:9:el:306`, Table 1 `0.012`, PMC Eq. 12 corroboration, `R Script.R:L148`). **Visual PDF screenshot confirmation remains `pending` / unavailable.**
  - **Candidate ARM64 image digest:** Resolved from public registry metadata (`rocker/r-ver@sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9`), **NOT yet approved or bound** (`approved_image_digest: null`, `runtime approved = false`).
  - **Reconstructed package versions:** Available from exact PPM snapshots (`2026-01-29`: `118` packages, `glmnet 4.1-10`; `2026-07-28`: `119` packages, `glmnet 5.0`) — see [CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md](CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md).
  - **Author-original package versions:** Still **`unresolved` / unknown**.
  - **Derived wrapper diff & dataset choice:** Neither approved nor finalized yet.
  - **Binding readiness:** Once approved, the packet binds snapshot identity, package manifest hash, derived wrapper hash, dataset hash, and pinned image digest together. All three decisions remain **`pending`**, `target_frozen = false`.
- **Secondary observation (NOT primary target):** Elastic-Net stable feature count = `22` (`Table 2`, `page:14:el:507:bbox:36.0,553.1,576.0,674.9`).

---

## 3. Methodological & Reproducibility Concerns

| Finding | Source Locator | Affects Brier Score Directly? | Affects Threshold-Dependent Metrics? |
| --- | --- | --- | --- |
| **Test-set Youden threshold selection** (`best_threshold_youden(y_test, p_*)` vs claim test set is unused at `page:9:el:315`) | `R Script.R:L176`, `L228–L230`, `L238–L249` | **No** (probability-based, threshold-independent) | **Yes — critical optimistic bias** on accuracy, sensitivity, specificity, TP/TN/FP/FN |
| **Missing shared/stratified `foldid`** (`cv.glmnet(..., nfolds=10)` defaults to unstratified random folds per alpha vs paper claim `page:6:el:212`) | `R Script.R:L189–L195`, `L335` | **Indirectly** (changes selected `lambda`/`alpha` across runs) | **Yes** |
| **Undocumented random seeds** (`set.seed(42)` not stated in prose) | `R Script.R:L19`, `L112`, `L328` | Indirectly (determines split & CV folds) | Indirectly |
| **Stability threshold `>=` vs paper wording "exceeds" (`>`)** | `R Script.R:L445–L447` vs `page:7:el:238` | No | Affects Table 2 stable feature counts only |
| **Automatic `install.packages()`** | `R Script.R:L32` | Reproducibility / security risk | Reproducibility / security risk |
| **Hard-coded Windows `ROOT` path** | `R Script.R:L67` | Execution blocker | Execution blocker |
| **Unresolved R package versions** (no `renv.lock`, no `sessionInfo.txt`) | `R Script.R:L24–L29`; see [CASE_A_R_DEPENDENCY_PROVENANCE.md](CASE_A_R_DEPENDENCY_PROVENANCE.md) | Indirectly (version drift across `glmnet`/`rsample`) | Indirectly |

### Separation of Original vs. Supplementary Analyses
1. **Original-paper reproduction (derived execution copy only):** keeps the author's methodology intact, with only a documented, hashed, reviewable wrapper diff to disable `install.packages()` (`L32`) and redirect `ROOT` (`L67`) to `/input/data` and `/artifacts`.
2. **Corrected supplementary analysis (separate run):** uses stratified shared `foldid` and training/CV-only Youden threshold selection. Reported **alongside**, never replacing, the original reproduction.

---

## 4. Explicit Human Decisions (Structured Record: `examples/case_a_approval_packet.json`)

| Decision ID | Scope | Evidence References | Approver | Timestamp (UTC) | Status |
| --- | --- | --- | --- | --- | --- |
| `paper_reproduction_scope` | Accept PLOS ONE `10.1371/journal.pone.0353489` for controlled audit | `CASE_A_PREFLIGHT_REPORT.md`, `doi:10.1371/journal.pone.0353489` | *(unassigned)* | *(unassigned)* | **`pending`** |
| `primary_metric_and_tolerance` | Accept Elastic-Net Brier = `0.012 ± 0.0005` after page-9 equation visual check | `page:10:el:338`, `page:9:el:306`, `page:9:el:299` (incomplete), `R Script.R:L148` | *(unassigned)* | *(unassigned)* | **`pending`** |
| `controlled_execution_scope` | Approve isolated Docker R `4.5.0` execution (pinned digest, offline, non-root, read-only) | `docs/DOCKER_ISOLATION_DESIGN.md`, `docker/case_a/runtime_manifest.json` | *(unassigned)* | *(unassigned)* | **`pending`** |

No generated plan, passing test suite, static analysis, or model output may promote any decision above from `pending` to `approved`.

> **Integrity & attestation limit:** Approval records store approver names and timestamps as **human attestations only** — they are **not** cryptographic digital signatures or independently authenticated identities. Canonical SHA-256 hashes (`manifest_sha256` → `approval_packet_sha256` → `ApprovalRecord`) detect accidental or unauthorized modification of records. Real runs receive **only** explicitly declared snapshot inputs (never the original repository checkout).
