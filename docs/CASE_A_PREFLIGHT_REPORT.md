# Case A Preflight Report — `10.1371/journal.pone.0353489`

> **Status: PROVISIONALLY ACCEPTED (CONDITIONAL — NOT FROZEN, NOT EXECUTED, NOT REPRODUCED)**
>
> This preflight audit was performed **strictly statically and offline** after
> acquiring the official paper PDF, official UCI dataset, and pinned author
> GitHub repository. **No R code was executed, no R packages were installed, and
> no `TargetContract` has been frozen.**

---

## 1. Candidate Identity & Verification Summary

| Field | Verified Value |
| --- | --- |
| Title | *Stability and interpretability of penalized logistic regression models for breast cancer risk prediction* |
| Authors | Francis Okyere, Michael Nyanney (Department of Statistics, Florida State University) |
| Journal | *PLOS One* 21(7): e0353489 |
| DOI | `10.1371/journal.pone.0353489` |
| Dates | Received: January 29, 2026 · Accepted: June 24, 2026 · Published: July 28, 2026 |
| Paper URL | https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0353489 |
| Paper PDF URL | https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0353489&type=printable |
| Code Repository | https://github.com/francisokyeregh/breast-cancer-penalized-logistic-regression |
| Pinned Commit SHA | `788f6280c2bc823d55885b0044ba18a564e24ef1` |
| Dataset | UCI Breast Cancer Wisconsin (Diagnostic), ID `17`, DOI `10.24432/C5DW2B` |
| Dataset URL | https://archive.ics.uci.edu/static/public/17/breast+cancer+wisconsin+diagnostic.zip |

---

## 2. Licence, Cost & Access Verification

| Asset | Licence | Registration / Payment / KYC | Redistribution Rule |
| --- | --- | --- | --- |
| Official PLOS ONE PDF | **Creative Commons Attribution (CC BY)** (verbatim copyright block on `page:1:el:11`) | Anonymous free download; no payment/KYC | Permitted with attribution; raw PDF kept outside Git repo |
| Official UCI WDBC Dataset | **CC BY 4.0** (UCI metadata, DOI `10.24432/C5DW2B`) | Anonymous free download; no payment/KYC | Permitted with attribution; raw dataset kept outside Git repo |
| Author GitHub Repo | **MIT License** (`LICENSE`, Copyright (c) 2026 `francisokyeregh`) | Public HTTPS; no credentials/KYC | Preserve MIT notice. **Note:** `README.md` says *"academic and research purposes"*, creating a minor wording discrepancy vs `LICENSE` |

Zero-cost policy check: **PASS** (zero paid APIs, cards, KYC, or cloud costs).

---

## 3. Original Paper PDF Integrity & Parser Completeness

- **PDF byte size:** ~1.3 MB (`PDF document, version 1.4`)
- **PDF SHA-256:** `acab478ab5f567ca00bef434d6af7a7b1d28384e01877d5bf51cde7289485f3d`
- **Raw `/Type /Page` count:** `17` *(note: macOS `file` utility misreported 47 pages; OpenDataLoader PDF matched the actual 17 PDF page objects)*
- **Parser:** `opendataloader_pdf 2.7.0` on `openjdk version "21.0.13.1"` (`hybrid=None`, offline)
- **Extraction counts:** `pages=17`, `elements=270`, `tables=2`, `figures=16`, `chars=47767`, `is_complete=True`
- **Known extraction gaps / warnings:**
  - **Caption-only figures warning:** Several figure visuals/vector drawings were detected as captions only in local non-hybrid mode.
  - **Missing equation glyphs (corroborated separately via PMC):** At `page:9:el:299`, the Brier score equation extracted only `"Brier ="` from the local PLOS PDF. An independent PMC-hosted copy (`https://pmc.ncbi.nlm.nih.gov/articles/PMC13412056/pdf/`, Section 4.4.1, Eq. 12, p. 9) gives `Brier = (1/n) × sum((p_hat_i - y_i)^2)`, corroborating the surrounding prose (`page:9:el:306`) and code (`R Script.R:L148`). Note: the PMC PDF bytes have **not** been proven identical to the PLOS PDF, and human visual confirmation remains `pending`.

---

## 4. Independent Dataset Verification (UCI vs GitHub Bundled Copy)

| Check | Official UCI `wdbc.data` | Author GitHub `data.csv` |
| --- | --- | --- |
| SHA-256 | `d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a` | `1425d9affa78ba8e53afc81d0ef8a19069ee10c4b21fe89b3cf514071b12ee33` |
| Archive / Names SHA-256 | `uci_wdbc.zip`: `bc154869ef13f753f9e2b5a17e248cfe1ba4b6721db7c4da9f4880e40b05d3af`; `wdbc.names`: `840e04e3f20f8a5b326892f3b9cbc01c4cd6f7e6c597630b701ef6c0ac79f5ef` | — |
| Bytes | `124,103` | `125,204` |
| Rows | `569` | `569` |
| Columns | `32` (`id`, `diagnosis`, 30 features; no header row) | `33` header cols (`id`, `diagnosis`, 30 features, **trailing empty `""` column**) |
| Class labels | `M`: 212, `B`: 357 | `M`: 212, `B`: 357 |
| Missing values | `0` | `0` in cols 0–31; trailing col 32 empty in all 569 rows |

- **Value-by-value comparison (cols 0–31 across all 569 rows):** **`0` mismatches, max absolute numeric difference = `0.0`.**
- **Date note:** Paper states the dataset version was downloaded on December 15, 2025 (`page:3:el:47`), and reference 9 cites a Kaggle URL (`page:17:el:581`) rather than UCI directly. Current official UCI `wdbc.data` matches the author's bundled `data.csv` identically in all IDs, labels, and 30 numeric features.

---

## 5. Pinned Repository Acquisition & File Hashes

Acquired safely via `scientist inspect-repo` (no checkout, no hooks, no LFS, zero execution):
- **Resolved SHA:** `788f6280c2bc823d55885b0044ba18a564e24ef1` (exact match)
- **Files:** `8` (`2,172,530` bytes), `0` symlinks, `0` LFS pointers
- **Historical Milestone 4A note:** At Milestone 4A time, `scientist inspect-repo` reported `0` R configs/entrypoints/settings/dependencies because no static R parser existed yet; Milestone 4C added `r_lexical_static_v1` (see Section 10 below for the automated revalidation).

| File | SHA-256 |
| --- | --- |
| `R Script.R` | `2eabc8510fad73825caef2ea124e51b7ebc671ac7b8405407ac352f2189679f9` |
| `README.md` | `b55279b4e22158f36b77c4b310ff03aba03639848b3e67c3e7f22e1e6a3a9732` |
| `LICENSE` | `3fbf166b2afccfa291dd08c3955a0f9ddaec6509eab1217097e0e1945dac3209` |
| `data.csv` | `1425d9affa78ba8e53afc81d0ef8a19069ee10c4b21fe89b3cf514071b12ee33` |
| `Fig 1.tif` | `1ec3266ed24f67cbc433f93549f4fc3ab99da521b1a47b6e3b40f8ca7f0e0aa8` |
| `Fig 2..tif` | `bea7f439a68a0eda8befe1da557ae836596d94e4529a4a7819e8ba72c93295cd` |
| `Fig 3..tif` | `2e5c7627cd0103121af1dcdd830d62be10194cd4938010572cabd00984442672` |
| `Fig 4..tif` | `ff7529ebc9574b988232f7684cc4226c4c14eb312f6d617e3f6006744ab06eb2` |

---

## 6. Paper-versus-Code Scientific Audit (Static Only)

*(Note: Static inspection never proves runtime execution or `confirmed_consumed`.)*

| Item | Paper Evidence (Verified Locator) | Code Evidence (`R Script.R`) | Finding |
| --- | --- | --- | --- |
| Data source & preprocessing | UCI/Kaggle WDBC, 569 rows, 30 continuous features (`page:3:el:47`, `el:54`, `page:17:el:581`) | `read.csv(DATA_PATH)` (`L88`) | Match (source URL discrepancy: README links Kaggle notebook) |
| Remove `id` & all-missing col | Excluded patient IDs and empty column (`page:3:el:61`) | `select(where(~ !all(is.na(.))))` (`L90–L91`), `select(-id)` (`L93`) | Match (handles `data.csv`'s trailing empty 33rd column) |
| Binary target encoding | `1` = malignant (`M`), `0` = benign (`B`) (`page:3:el:49`, `el:51`) | `y = ifelse(diagnosis == "M", 1L, 0L)` (`L100`) | Match |
| Stratified 80/20 split | Stratified 80%/20% split (`page:4:el:69`) | `initial_split(dat, prop = 0.80, strata = y)` (`L113`) | Match |
| Random seed | Not specified in extracted prose | `set.seed(42)` (`L19`, `L112`, `L325`) | **`paper_missing`** (code-only detail) |
| Train-only standardization | Zero mean, unit variance from training data only (`page:4:el:67`) | `mu <- colMeans(X_train)`, `sdv <- apply(X_train, 2, sd)`, `scale()` (`L123–L128`) | Match for penalized models; unpenalized `glm` uses unstandardized `train_dat` (`L173`) |
| Ridge / Lasso / Elastic-Net | Evaluated with `glmnet`-style penalties (`page:1:el:20`, `page:6`) | `alpha_grid <- c(0, 1, 0.25, 0.5, 0.75)` (`L202–L218`) | Match (`alpha_grid` values are code-only details) |
| 10-fold CV & stratification | **Stratified** 10-fold CV on training data (`page:6:el:212`) | `cv.glmnet(..., nfolds = 10, standardize = FALSE)` (`L189–L195`) — **no `foldid`** | **Discrepancy / `conflict_detected`**: `cv.glmnet` defaults to **unstratified** random folds, and each `alpha` gets different random folds (no shared `foldid` / seed reset inside loop at `L204`) |
| Elastic-net `alpha` selection | Minimizes CV binomial deviance (`page:6:el:212`) | `which.min(cv_min_enet)` over `min(.x$cvm)` (`L212–L213`) | Match (note: separate random fold splits per `alpha`) |
| Bootstrap count & seed | `B = 1000` (`page:13:el:494`, `page:14:el:506`) | `B_boot <- 1000`, `seed = 42` (`L325`, `L362–L367`) | `B = 1000` matches; `seed = 42` is **`paper_missing`** |
| Stability threshold | "exceeds" `π* = 0.70` (`page:7:el:238`, `page:12:el:477`) | `pi_star <- 0.70`, filter `selection_frequency >= pi_star` (`L363`, `L445–L447`) | Minor boundary discrepancy: strict `>` in prose vs `>=` in code |
| Threshold-0.5 vs Youden reporting | Section 4.2 states both strategies are reported (`page:8:el:281`); Table 1 reports only Youden (`page:10:el:338`) | Writes both `threshold_0_5` and `threshold_opt_youden` CSVs (`L181–L182`, `L238–L249`) | Reporting omission in paper Table 1 |
| **Test-set Youden threshold leakage** | Section 4.5 claims test set is *"not used for model fitting, tuning, or stability estimation"* (`page:9:el:315`) | `best_threshold_youden(y_test, p_*)` then `eval_binary(y_test, p_*, threshold = thr_*)` (`L176–L179`, `L228–L249`) | **CRITICAL METHODOLOGICAL FINDING**: Youden threshold is optimized directly on `y_test`, introducing optimistic bias into threshold-dependent metrics (`accuracy`, `sensitivity`, `specificity`, `tp/tn/fp/fn`). Does **NOT** bias probability-based `brier` or threshold-independent `auc`. |
| Brier score calculation | Formula image missing from local PDF parse (`page:9:el:299`); prose matches (`page:9:el:306`) | `brier <- mean((p_hat - y_true)^2)` (`L148`) | Consistent with standard Brier score; PDF equation glyph extraction gap noted |
| Reported stable feature counts | Ridge: `30`, Lasso: `9`, ElasticNet: `22` (`Table 2`, `page:14:el:507`) | Written dynamically to `stable_features_pi_0.7.csv` (`L450–L456`) | Not executed — unverified |

---

## 7. Additional Reproducibility Issues Found

1. **Auto-install inside script:** `R Script.R:L31–L32` runs `install.packages(to_install)` automatically if packages are missing.
2. **Hard-coded Windows path:** `R Script.R:L67` sets `ROOT <- "C:/Users/kokye/OneDrive/Desktop/Research1"`.
3. **Missing dependency lockfile:** No `renv.lock` and no committed `sessionInfo.txt`.
4. **README package list mismatch:** `README.md` lists `caret` and `rms` (unused in `R Script.R`) and omits `tidyverse`, `rsample`, `yardstick`, `broom`, `fs`, `glue`, `forcats`, and `patchwork`.
5. **README directory layout mismatch:** Claims `data/`, `R/`, `results/` subdirectories; actual repo is flat.
6. **Typo in figure filenames:** `Fig 2..tif`, `Fig 3..tif`, `Fig 4..tif`.
7. **MIT `LICENSE` vs README text:** `README.md` informally states *"academic and research purposes"*; actual `LICENSE` file is MIT.
8. **Missing local R runtime:** `R`/`Rscript` is not installed locally; static R analysis (`r_lexical_static_v1`) was added in Milestone 4C (Section 10). See [CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md) and [CASE_A_R_DEPENDENCY_PROVENANCE.md](CASE_A_R_DEPENDENCY_PROVENANCE.md) for current approval state (all decisions `pending`).

---

## 8. Provisional Target Proposal (NOT Frozen)

- **Primary proposed metric:** **Elastic-Net Brier Score** (test set, probability-based, threshold-independent — unaffected by Youden `y_test` leakage!)
  - **Reported value & precision:** **`0.012`** (3 decimal places)
  - **Paper quote & locator:** Table 1 row `Elastic-Net` (`page:10:el:338:bbox:36.0,610.3,576.0,674.9`) and prose (`page:10:el:326`)
  - **Paper PDF SHA-256:** `acab478ab5f567ca00bef434d6af7a7b1d28384e01877d5bf51cde7289485f3d`
  - **Code locator:** `R Script.R:L148` (`mean((p_hat - y_true)^2)`), `R Script.R:L246`
  - **Dataset SHA-256:** UCI `wdbc.data` = `d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a`; GitHub `data.csv` = `1425d9affa78ba8e53afc81d0ef8a19069ee10c4b21fe89b3cf514071b12ee33`
  - **Proposed tolerance:** **`±0.0005`** (justified strictly by 3-decimal-place rounding half-ULP) — note that cross-version `glmnet` / unstratified CV fold variance must be monitored separately rather than widened silently.
- **Secondary observation (not primary target):** Elastic-Net stable feature count = **`22`** (`Table 2`, `page:14:el:507:bbox:36.0,553.1,576.0,674.9`), sensitive to `cv.glmnet` random folds and `>=` vs `>`.
- **Status:** **PROVISIONAL PROPOSAL ONLY** — NOT independently verified, NOT frozen into a ready `TargetContract`.

---

## 9. Remaining Blockers Before Execution

1. Human review & approval of the provisional target (`Elastic-Net Brier = 0.012 ± 0.0005`).
2. Reproducible isolated R 4.5.x environment with pinned package versions (no automatic `install.packages()`). Local discovery in Milestone 4C confirmed `R`/`Rscript` is **not** installed locally.
3. Controlled wrapper overriding `ROOT` safely without silently altering the scientific logic of the author's script.
4. Decision on whether to also report a leakage-free nested/training-CV Youden threshold **alongside** (never silently replacing) the original paper's reported results.

---

## 10. Milestone 4C Automated Revalidation (Static Only — No R Executed)

Using the new built-in zero-execution tools (`scientist inspect-r` and `scientist audit-dataset`):

- **`R Script.R` (`575` lines, `19,756` bytes, SHA-256 `2eabc8510fad73825caef2ea124e51b7ebc671ac7b8405407ac352f2189679f9`):**
  - Parsed with `r_lexical_static_v1` (`is_complete=True`): `9` functions, `188` assignments, `353` calls, `10` packages (`broom`, `forcats`, `fs`, `glmnet`, `glue`, `pROC`, `patchwork`, `rsample`, `tidyverse`, `yardstick`), `29` output calls, `read.csv` loader (`L88`).
  - **13 methodology findings & 1 security risk (NOT executed):**
    - `auto_package_install`: `install.packages()` (`R Script.R:L32`)
    - `hardcoded_local_path`: `ROOT` (`R Script.R:L67`)
    - `test_set_threshold_leakage`: Youden on `y_test` (`R Script.R:L176`, `L228`, `L229`, `L230`)
    - `missing_shared_foldid`: `cv.glmnet()` without `foldid` (`R Script.R:L189-L195`, `L335`)
    - `stability_threshold_boundary`: inclusive `>=` (`R Script.R:L445`, `L446`, `L447`)
    - `random_seed_setting`: `set.seed(42)` (`R Script.R:L19`, `L112`) and `set.seed(seed)` (`L328`)
    - `unpinned_package_versions`: all `10` packages remain `unresolved` (no `renv.lock` fabricated)
  - Desired R version `4.5.0` (paper-reported); detected local R runtime: `None`.
- **Dataset revalidation (`wdbc.data` vs `data.csv`):**
  - UCI `wdbc.data`: `124,103` bytes, SHA-256 `d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a`, `569` rows × `32` cols, `0` missing, `0` duplicate rows, `0` row-length mismatches (`valid=True`).
  - GitHub `data.csv`: `125,204` bytes, SHA-256 `1425d9affa78ba8e53afc81d0ef8a19069ee10c4b21fe89b3cf514071b12ee33`, `569` rows, `33` header cols (trailing empty `<empty_col_32>`), `569` rows with `32` fields (`row_len_mismatches=569`, `missing=569`), target distribution `{'B': 357, 'M': 212}` (`balance=0.593838`).
  - Cell-by-cell substantive comparison: `identical_substantive_data=True`, `comparable_columns=32`, `row_mismatches=0`, `cell_mismatches=0`, `max_abs_numeric_diff=0.0`; structural differences explicitly reported (header presence + 1 trailing empty column `<empty_col_32>`, `all_empty=True`).
- **Local runtime snapshot (no software installed, no containers/GPU launched):**
  - `R`/`Rscript`: not installed; `Docker`: `29.8.2` installed & running (unused); `Apptainer`/`Singularity`: not installed; `Ollama`: `0.40.26` (`qwen3.5:4b`, `qwen2.5vl:3b`, `llama3.1:latest`); Apple Silicon `arm64`, `10` CPU cores, `16 GiB` RAM, `32 GiB` free disk.
- **Milestone 4D.2/4D.3 note:** All three approval decisions in [CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md) remain **`pending`**, the target remains **unfrozen**, and real execution now uses **snapshot-only workspace isolation** (original repository checkout never mounted), `hash_scientific_approval_packet()`, bounded `DatasetComparisonReport` verification, and full provenance recorded on `ExecutionResult`.
