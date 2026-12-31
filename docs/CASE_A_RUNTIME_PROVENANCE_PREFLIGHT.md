# Case A Runtime Provenance Preflight — `10.1371/journal.pone.0353489`

> **STATUS: METADATA PREFLIGHT ONLY — NOT APPROVED, NOT BUILT, NOT EXECUTED, TARGET NOT FROZEN**
>
> **CRITICAL PROVENANCE DISTINCTION:** Every package version in this report is a
> **reconstructed candidate snapshot version** from Posit Package Manager (PPM)
> public metadata (`PACKAGES` DCF index). **None** are verified author-original
> versions because the author repository (`788f6280c2bc823d55885b0044ba18a564e24ef1`)
> contains no `renv.lock`, `sessionInfo.txt`, or `DESCRIPTION`.
>
> **Zero installs, zero `.tar.gz` downloads, zero Docker layer pulls/builds/runs,
> zero R executions, and zero approval-JSON mutations were performed.**

---

## 1. Metric Context (Definition-Level Verification Only)

- Paper DOI: `10.1371/journal.pone.0353489` (*PLOS One* 21(7): e0353489; received `2026-01-29`, accepted `2026-06-24`, published `2026-07-28`).
- Official PLOS PDF Equation 12 (Section 4.4.1, p. 9): `Brier = (1/n) * sum((p_hat_i - y_i)^2)`.
- Published Table 1 (p. 10): Elastic-Net Brier = `0.012`.
- Original script (`R Script.R:L148`): `brier <- mean((p_hat - y_true)^2)`.
- **State:** Scientifically verified at the definition level; target **NOT frozen** yet and all three approval decisions in `examples/case_a_approval_packet.json` remain strictly **`pending`**.

---

## 2. Workstream 1 — Package Provenance & Snapshot-Date Assessment

### 2.1 Snapshot Date Comparison (Official Posit Package Manager Metadata)

Queried live on `2026-12-31` (read-only plain-text `PACKAGES` DCF index only; zero package archives downloaded):

| Package | `2025-12-15` *(dataset download)* | `2026-01-29` *(paper received)* | `2026-07-28` *(published)* | Author-Original Version |
| --- | --- | --- | --- | --- |
| `broom` | `1.0.11` | `1.0.12` | `1.0.13` | **`unresolved`** |
| `forcats` | `1.0.1` | `1.0.1` | `1.0.1` | **`unresolved`** |
| `fs` | `1.6.6` | `1.6.6` | **`2.1.0`** *(major bump)* | **`unresolved`** |
| **`glmnet`** | **`4.1-10`** | **`4.1-10`** | **`5.0`** *(major bump)* | **`unresolved`** |
| `glue` | `1.8.0` | `1.8.0` | `1.8.1` | **`unresolved`** |
| `pROC` | `1.19.0.1` | `1.19.0.1` | `1.19.0.1` | **`unresolved`** |
| `patchwork` | `1.3.2` | `1.3.2` | `1.3.2` | **`unresolved`** |
| **`rsample`** | **`1.3.1`** | **`1.3.1`** | **`1.3.2`** | **`unresolved`** |
| `tidyverse` | `2.0.0` | `2.0.0` | `2.0.0` | **`unresolved`** |
| `yardstick` | `1.3.2` | `1.3.2` | `1.4.0` | **`unresolved`** |

- Endpoint checks:
  - `https://packagemanager.posit.co/cran/2026-07-28/src/contrib/PACKAGES` → `HTTP 200` (`24,414` packages)
  - `https://packagemanager.posit.co/cran/2026-01-29/src/contrib/PACKAGES` → `HTTP 200` (`23,100` packages)
  - `https://packagemanager.posit.co/cran/2025-12-15/src/contrib/PACKAGES` → `HTTP 200` (`23,072` packages)
  - `https://packagemanager.posit.co/cran/__linux__/noble/2026-07-28/src/contrib/PACKAGES` → `HEAD HTTP 200`
  - `https://packagemanager.posit.co/cran/__linux__/noble/2026-01-29/src/contrib/PACKAGES` → `HEAD HTTP 200`

### 2.2 Snapshot Date Recommendation

- **Candidate `2026-07-28` (publication date) is NOT the strongest primary snapshot.** Between paper receipt (`2026-01-29`) and publication (`2026-07-28`), **`glmnet` underwent a major release bump (`4.1-10` → `5.0`)**, `fs` jumped `1.6.6` → `2.1.0`, `yardstick` moved `1.3.2` → `1.4.0`, and `rsample` moved `1.3.1` → `1.3.2`.
- **Recommendation:** Use **`2026-01-29` (paper received date)** as the **primary reconstructed snapshot** (matching `2025-12-15` on `glmnet 4.1-10`, `rsample 1.3.1`, `pROC 1.19.0.1`, `fs 1.6.6`, `yardstick 1.3.2`, `tidyverse 2.0.0`, `glue 1.8.0`, `forcats 1.0.1`, `patchwork 1.3.2`; differing only by `broom 1.0.12` vs `1.0.11`).
- Keep **`2026-07-28`** (`glmnet 5.0`) as an optional **sensitivity-check snapshot** after the primary run to measure whether the major `glmnet` bump shifts CV selection or Brier score.
- *Caveat:* Neither date is proven to match the authors' actual Windows workstation installation.

### 2.3 Numerical-Risk Dependencies

1. **`glmnet` (CRITICAL):** Major jump `4.1-10` → `5.0` between submission and publication; compiles C++/Fortran via `Rcpp` + `RcppEigen`. Directly controls CV deviance, selected `lambda`/`alpha`, and Elastic-Net Brier score.
2. **`rsample` (CRITICAL):** `1.3.1` → `1.3.2`; controls `initial_split(dat, prop = 0.80, strata = y)`. Any stratification/RNG change alters the exact 454/115 train-test partition.
3. **`pROC` (HIGH):** `1.19.0.1` across all 3 dates; compiles C++ via `Rcpp`. Drives AUC and Youden threshold tie-breaking (does not affect the raw Brier formula `mean((p_hat - y_true)^2)`).
4. **Indirect numerical/RNG stack:** `Rcpp`, `RcppEigen`, `Matrix` (base recommended), `cpp11`, `dplyr`, `vctrs`, `purrr`.

### 2.4 Compilation, System Libraries & ARM64 Caveat

- Out of **`119` resolved non-base CRAN packages** at `2026-07-28` (`0` missing): **`58` require compilation (`NeedsCompilation: yes`)**.
- **Important ARM64 caveat:** Posit Package Manager's Ubuntu Noble binary URL returned `HEAD 200` for the metadata index, **but ARM64 precompiled binaries must not be assumed available** without inspecting the architecture-specific binary index/headers. Build planning should assume **`linux/arm64` may compile `58` packages from source** (requiring `build-essential`, `gfortran`, `pkg-config`, and `-dev` headers).
- **License summary across all 119 packages (`2026-07-28` DCF):**
  - `MIT + file LICENSE`: `87` (`+1` `MIT + file LICENSE | Unlimited` on `labeling`)
  - `GPL` / `GPL-2` / `GPL-3` / `GPL (>= 2)` / `GPL (>= 3)` / `GPL-2 | GPL-3`: `19` (`glmnet` = `GPL-2`, `pROC` = `GPL (>= 3)`, `Rcpp` = `GPL (>= 2)`, `RcppEigen` = `GPL (>= 2) | file LICENSE`)
  - `Apache License` (2.0 / >=2): `6`
  - `LGPL (>= 2.1)`: `3` (`DBI`, `globals`, `parallelly`)
  - `BSD_3_clause`: `2` (`selectr`, `yaml`)
  - `MPL-2.0 | file LICENSE`: `1` (`data.table`)
  - **`file LICENSE` (non-SPDX shorthand): `1` (`stringi 1.8.7`)** — inspect its `LICENSE` file during build before final redistribution clearance.
- **Note:** All licenses above are from the CRAN DCF index; none prohibit local scientific reproduction.

### 2.5 Complete Transitive Dependency Tree (`2026-07-28`, 119 Non-Base CRAN Packages)

*Note: Base/recommended R packages bundled with R 4.5.0 (`base`, `stats`, `utils`, `Matrix`, `MASS`, `survival`, etc.) are excluded from the CRAN closure count. These are **reconstructed** `2026-07-28` versions, **not** author-original versions.*

| Package | Version (`2026-07-28`) | License (CRAN DCF) | Compile? | LinkingTo |
| --- | --- | --- | --- | --- |
| `DBI` | `1.3.0` | `LGPL (>= 2.1)` | no | — |
| `R6` | `2.6.1` | `MIT + file LICENSE` | no | — |
| `RColorBrewer` | `1.1-3` | `Apache License 2.0` | no | — |
| `Rcpp` | `1.1.2` | `GPL (>= 2)` | yes | — |
| `RcppEigen` | `0.3.4.0.2` | `GPL (>= 2) | file LICENSE` | yes | Rcpp |
| `S7` | `0.2.2` | `MIT + file LICENSE` | yes | — |
| `askpass` | `1.2.1` | `MIT + file LICENSE` | yes | — |
| `backports` | `1.5.1` | `GPL-2 | GPL-3` | yes | — |
| `base64enc` | `0.1-6` | `GPL-2 | GPL-3` | yes | — |
| `bit` | `4.6.0` | `GPL-2 | GPL-3` | yes | — |
| `bit64` | `4.8.2` | `GPL-2 | GPL-3` | yes | — |
| `blob` | `1.3.0` | `MIT + file LICENSE` | no | — |
| `broom` | `1.0.13` | `MIT + file LICENSE` | no | — |
| `bslib` | `0.11.0` | `MIT + file LICENSE` | no | — |
| `cachem` | `1.1.0` | `MIT + file LICENSE` | yes | — |
| `callr` | `3.8.0` | `MIT + file LICENSE` | no | — |
| `cellranger` | `1.1.0` | `MIT + file LICENSE` | no | — |
| `cli` | `3.6.6` | `MIT + file LICENSE` | yes | — |
| `clipr` | `0.8.1` | `GPL-3` | no | — |
| `conflicted` | `1.2.0` | `MIT + file LICENSE` | no | — |
| `cpp11` | `0.5.5` | `MIT + file LICENSE` | no | — |
| `crayon` | `1.5.3` | `MIT + file LICENSE` | no | — |
| `curl` | `7.1.0` | `MIT + file LICENSE` | yes | — |
| `data.table` | `1.18.4` | `MPL-2.0 | file LICENSE` | yes | — |
| `dbplyr` | `2.6.0` | `MIT + file LICENSE` | no | — |
| `digest` | `0.6.39` | `GPL (>= 2)` | yes | — |
| `dplyr` | `1.2.1` | `MIT + file LICENSE` | yes | — |
| `dtplyr` | `1.3.3` | `MIT + file LICENSE` | no | — |
| `evaluate` | `1.0.5` | `MIT + file LICENSE` | no | — |
| `farver` | `2.1.2` | `MIT + file LICENSE` | yes | — |
| `fastmap` | `1.2.0` | `MIT + file LICENSE` | yes | — |
| `fontawesome` | `0.5.3` | `MIT + file LICENSE` | no | — |
| `forcats` | `1.0.1` | `MIT + file LICENSE` | no | — |
| `foreach` | `1.5.2` | `Apache License (== 2.0)` | no | — |
| `fs` | `2.1.0` | `MIT + file LICENSE` | yes | — |
| `furrr` | `0.4.0` | `MIT + file LICENSE` | no | — |
| `future` | `1.75.0` | `Apache License (>= 2)` | no | — |
| `gargle` | `1.6.1` | `MIT + file LICENSE` | no | — |
| `generics` | `0.1.4` | `MIT + file LICENSE` | no | — |
| `ggplot2` | `4.0.3` | `MIT + file LICENSE` | no | — |
| `glmnet` | `5.0` | `GPL-2` | yes | RcppEigen, Rcpp |
| `globals` | `0.19.1` | `LGPL (>= 2.1)` | no | — |
| `glue` | `1.8.1` | `MIT + file LICENSE` | yes | — |
| `googledrive` | `2.1.2` | `MIT + file LICENSE` | no | — |
| `googlesheets4` | `1.1.2` | `MIT + file LICENSE` | no | — |
| `gtable` | `0.3.6` | `MIT + file LICENSE` | no | — |
| `hardhat` | `1.4.3` | `MIT + file LICENSE` | no | — |
| `haven` | `2.5.5` | `MIT + file LICENSE` | yes | cpp11 |
| `highr` | `0.12` | `GPL` | no | — |
| `hms` | `1.1.4` | `MIT + file LICENSE` | no | — |
| `htmltools` | `0.5.9` | `GPL (>= 2)` | yes | — |
| `httr` | `1.4.8` | `MIT + file LICENSE` | no | — |
| `ids` | `1.0.1` | `MIT + file LICENSE` | no | — |
| `isoband` | `0.3.0` | `MIT + file LICENSE` | yes | cpp11 |
| `iterators` | `1.0.14` | `Apache License (== 2.0)` | no | — |
| `jquerylib` | `0.1.4` | `MIT + file LICENSE` | no | — |
| `jsonlite` | `2.0.0` | `MIT + file LICENSE` | yes | — |
| `knitr` | `1.51` | `GPL` | no | — |
| `labeling` | `0.4.3` | `MIT + file LICENSE | Unlimited` | no | — |
| `lifecycle` | `1.0.5` | `MIT + file LICENSE` | no | — |
| `listenv` | `1.0.0` | `Apache License (>= 2)` | no | — |
| `lubridate` | `1.9.5` | `MIT + file LICENSE` | yes | — |
| `magrittr` | `2.0.5` | `MIT + file LICENSE` | yes | — |
| `memoise` | `2.0.1` | `MIT + file LICENSE` | no | — |
| `mime` | `0.13` | `GPL` | yes | — |
| `modelr` | `0.1.11` | `GPL-3` | no | — |
| `openssl` | `2.4.2` | `MIT + file LICENSE` | yes | — |
| `otel` | `0.2.0` | `MIT + file LICENSE` | no | — |
| `pROC` | `1.19.0.1` | `GPL (>= 3)` | yes | Rcpp |
| `parallelly` | `1.48.0` | `LGPL (>= 2.1)` | yes | — |
| `patchwork` | `1.3.2` | `MIT + file LICENSE` | no | — |
| `pillar` | `1.11.1` | `MIT + file LICENSE` | no | — |
| `pkgconfig` | `2.0.3` | `MIT + file LICENSE` | no | — |
| `prettyunits` | `1.2.0` | `MIT + file LICENSE` | no | — |
| `processx` | `3.9.0` | `MIT + file LICENSE` | yes | — |
| `progress` | `1.2.3` | `MIT + file LICENSE` | no | — |
| `ps` | `1.9.3` | `MIT + file LICENSE` | yes | — |
| `purrr` | `1.2.2` | `MIT + file LICENSE` | yes | cli |
| `ragg` | `1.5.2` | `MIT + file LICENSE` | yes | systemfonts, textshaping |
| `rappdirs` | `0.3.4` | `MIT + file LICENSE` | yes | — |
| `readr` | `2.2.0` | `MIT + file LICENSE` | yes | cpp11, tzdb |
| `readxl` | `1.5.0` | `MIT + file LICENSE` | yes | cpp11, progress |
| `rematch` | `2.0.0` | `MIT + file LICENSE` | no | — |
| `rematch2` | `2.1.2` | `MIT + file LICENSE` | no | — |
| `reprex` | `2.1.1` | `MIT + file LICENSE` | no | — |
| `rlang` | `1.3.0` | `MIT + file LICENSE` | yes | — |
| `rmarkdown` | `2.31` | `GPL-3` | no | — |
| `rsample` | `1.3.2` | `MIT + file LICENSE` | no | — |
| `rstudioapi` | `0.19.0` | `MIT + file LICENSE` | no | — |
| `rvest` | `1.0.5` | `MIT + file LICENSE` | no | — |
| `sass` | `0.4.10` | `MIT + file LICENSE` | yes | — |
| `scales` | `1.4.0` | `MIT + file LICENSE` | no | — |
| `selectr` | `0.6-0` | `BSD_3_clause + file LICENCE` | no | — |
| `shape` | `1.4.6.1` | `GPL (>= 3)` | no | — |
| `slider` | `0.3.3` | `MIT + file LICENSE` | yes | vctrs |
| `sparsevctrs` | `0.3.6` | `MIT + file LICENSE` | yes | — |
| `stringi` | `1.8.7` | `file LICENSE` | yes | — |
| `stringr` | `1.6.0` | `MIT + file LICENSE` | no | — |
| `sys` | `3.4.3` | `MIT + file LICENSE` | yes | — |
| `systemfonts` | `1.3.2` | `MIT + file LICENSE` | yes | cpp11 |
| `textshaping` | `1.0.5` | `MIT + file LICENSE` | yes | cpp11, systemfonts |
| `tibble` | `3.3.1` | `MIT + file LICENSE` | yes | — |
| `tidyr` | `1.3.2` | `MIT + file LICENSE` | yes | cpp11 |
| `tidyselect` | `1.2.1` | `MIT + file LICENSE` | yes | — |
| `tidyverse` | `2.0.0` | `MIT + file LICENSE` | no | — |
| `timechange` | `0.4.0` | `GPL (>= 3)` | yes | cpp11 |
| `tinytex` | `0.60` | `MIT + file LICENSE` | no | — |
| `tzdb` | `0.5.0` | `MIT + file LICENSE` | yes | cpp11 |
| `utf8` | `1.2.6` | `Apache License (== 2.0) | file LICENSE` | yes | — |
| `uuid` | `1.2-2` | `MIT + file LICENSE` | yes | — |
| `vctrs` | `0.7.3` | `MIT + file LICENSE` | yes | — |
| `viridisLite` | `0.4.3` | `MIT + file LICENSE` | no | — |
| `vroom` | `1.7.1` | `MIT + file LICENSE` | yes | cpp11, progress, tzdb |
| `warp` | `0.2.3` | `MIT + file LICENSE` | yes | — |
| `withr` | `3.0.3` | `MIT + file LICENSE` | no | — |
| `xfun` | `0.60` | `MIT + file LICENSE` | yes | — |
| `xml2` | `1.6.0` | `MIT + file LICENSE` | yes | — |
| `yaml` | `2.3.12` | `BSD_3_clause + file LICENSE` | yes | — |
| `yardstick` | `1.4.0` | `MIT + file LICENSE` | yes | — |

---

## 3. Workstream 2 — Docker Image Provenance (`rocker/r-ver:4.5.0`)

Queried live on `2026-12-31` via public Docker Hub tag API and `registry-1.docker.io` v2 manifest endpoint (anonymous pull token; **manifest JSON only, zero image layers pulled**):

- **Source 1:** `https://hub.docker.com/v2/repositories/rocker/r-ver/tags/4.5.0` (`HTTP 200`, `last_updated`: `2025-06-13T10:18:41.339628Z`)
- **Source 2:** `https://registry-1.docker.io/v2/rocker/r-ver/manifests/4.5.0` (`mediaType`: `application/vnd.oci.image.index.v1+json`)
- **Multi-platform OCI Index Digest (matches both Hub API & Registry v2):**
  `sha256:f97b4944221bdc309583dfbc37dc0bf2654cfbd1f330cded047aeec4ae5df7e3`
- **Platform-Specific `linux/arm64` Child-Manifest Digest (use for pinning on Apple Silicon):**
  **`sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9`** (`339,134,734` bytes compressed image size on Hub; manifest JSON `1,626` bytes; pushed `2025-06-13T10:18:39.973173716Z`)
- **Comparison `linux/amd64` Child-Manifest Digest:**
  `sha256:5e8963d73b87865e0ad779df4202555fb1b436ee95dc7d7442450308b8ea77f3` (`360,830,181` bytes compressed; pushed `2025-06-13T10:18:39.390305283Z`)
- **Pinned Dockerfile reference (NOT applied to approval packet yet):**
  `FROM --platform=linux/arm64 rocker/r-ver@sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9`

### 3.1 Proposed OS Package Review (`docker/case_a/Dockerfile`, Ubuntu 24.04 `noble`)

Review of the currently proposed OS dependencies in `docker/case_a/Dockerfile` (not built or installed in this milestone):
- Keep: `libcurl4-openssl-dev`, `libssl-dev`, `libxml2-dev`, `libfontconfig1-dev`, `libfreetype6-dev`, `libharfbuzz-dev`, `libfribidi-dev`, `libpng-dev`, `libjpeg-dev`.
- **Update recommended before build (not yet verified inside container):**
  - Replace `libtiff5-dev` with `libtiff-dev` (canonical Ubuntu 24.04 `noble` package name).
  - Add `libicu-dev` (for `stringi` source compilation on ARM64).
  - Add `build-essential`, `gfortran`, and `pkg-config` (required if `glmnet`/`RcppEigen`/C/C++ packages compile from source on `linux/arm64`).
- *Unverified until build:* exact `apt` resolution inside `rocker/r-ver@sha256:ae8a036c...` has NOT been run (no image pulled or built).

---

## 4. Workstream 3 — Minimal Proposed Derived R Execution Wrapper Diff

Static audit of all `575` lines of pinned `R Script.R` (`SHA-256: 2eabc8510fad73825caef2ea124e51b7ebc671ac7b8405407ac352f2189679f9`):
- **Relative helper imports / `source()` calls:** **`0`** (self-contained single file).
- **`setwd()` calls:** **`0`**.
- **Only changes required for isolated execution:**
  1. Disable `install.packages(to_install)` (`L31–L32`), failing loudly instead of hitting the network.
  2. Redirect `DATA_PATH` (`L68`) to `/input/data/data.csv` (read-only snapshot mount) and `OUT_RESULTS` (`L70`) to `/artifacts/results` (writable mount).
  3. **Optional additive export (does NOT alter any calculation):** write raw test labels & probability predictions (`y_test`, `p_glm`, `p_ridge`, `p_lasso`, `p_enet`) to `OUT_TAB/test_predictions_raw.csv` so `scientist_bot.verification.evaluator.evaluate_brier_predictions()` can recompute Elastic-Net Brier independently in Python.

```diff
--- a/R Script.R
+++ b/R Script_derived_wrapper.R
@@ -28,8 +28,11 @@ needed <- c(
   "patchwork"
 )
 
-to_install <- setdiff(needed, rownames(installed.packages()))
-if (length(to_install) > 0) install.packages(to_install)
+missing_pkgs <- setdiff(needed, rownames(installed.packages()))
+if (length(missing_pkgs) > 0) {
+  stop("Missing pre-installed R packages (auto-install disabled): ",
+       paste(missing_pkgs, collapse = ", "))
+}
 
 library(tidyverse)
 library(glmnet)
@@ -64,10 +67,10 @@ THEME_BASE <- theme_minimal(base_size = 12) +
 # ---------------------------
 # 1) Paths & folders
 # ---------------------------
-ROOT <- "C:/Users/kokye/OneDrive/Desktop/Research1"
-DATA_PATH <- file.path(ROOT, "data.csv")
+ROOT <- "/artifacts"
+DATA_PATH <- "/input/data/data.csv"
 
-OUT_RESULTS <- file.path(ROOT, "results")
+OUT_RESULTS <- "/artifacts/results"
 OUT_FIG <- file.path(OUT_RESULTS, "figures")
 OUT_TAB <- file.path(OUT_RESULTS, "tables")
 OUT_RDS <- file.path(OUT_RESULTS, "rds")
@@ -565,6 +568,14 @@ print(p_roc_all)
 ggsave(file.path(OUT_FIG, "roc_all_models.png"), p_roc_all, width = 7.5, height = 5.5, dpi = 300)
 
+# Additive diagnostic export for independent Python Brier evaluation (no formula changes):
+raw_preds <- tibble(
+  id = seq_along(y_test),
+  y_true = y_test,
+  p_glm = as.numeric(p_glm),
+  p_ridge = as.numeric(p_ridge),
+  p_lasso = as.numeric(p_lasso),
+  p_enet = if (!is.null(p_enet)) as.numeric(p_enet) else NA_real_
+)
+write_csv(raw_preds, file.path(OUT_TAB, "test_predictions_raw.csv"))
+
 # ---------------------------
 # 11) Save a clean session summary
 # ---------------------------
```

### Preserved Methodological Findings (NOT Silently Corrected)
- **Test-set Youden threshold leakage (`L176`, `L228–L230`, `L238–L249`):** preserved verbatim in the original-paper reproduction copy. Does NOT bias probability-based Brier score.
- **Unstratified & unshared `cv.glmnet` folds (`L189–L195`, `L335`):** preserved verbatim (no `foldid` added).
- **Inclusive stability threshold `>=` vs paper prose "exceeds" (`L445–L447`):** preserved verbatim.
- **Undocumented `set.seed(42)` (`L19`, `L112`, `L328`):** preserved verbatim.
- Original pinned `R Script.R` remains **unmodified**. Any derived wrapper file must be saved separately, hashed, reviewed, and bound into `ExecutionManifest` + `ScientificApprovalPacket`.

---

## 5. Build-Time vs. Offline Execution Separation

| Phase | Network? | Allowed Actions | Artifacts Produced |
| --- | --- | --- | --- |
| **Build-time** *(separate future approval)* | Yes (CRAN/PPM & apt only) | Pull pinned `rocker/r-ver@sha256:ae8a036c...`, install apt libs & fixed snapshot R packages (recommended: `2026-01-29`) | Verified image digest, `sessionInfo.txt`, `installed_packages.json`, verified `renv.lock` (labelled *reproduction environment*) |
| **Offline Execution** *(requires 3/3 human approvals)* | **`--network none`** | Mount clean snapshot `/workspace:ro`, derived wrapper `:ro`, verified dataset `:ro`, `/artifacts:rw`; run `Rscript --vanilla` | Raw predictions CSV, metrics CSVs, figures, execution `sessionInfo.txt`, redacted logs |
| **Independent Evaluation** | None | `evaluate_brier_predictions()` in Python recomputes `mean((p_pred - y_true)^2)` from raw snapshot bytes | `independent_evaluation.json` |

---

## 6. Risks, Unresolved Assumptions & Final Readiness Assessment

1. **Author-original package versions remain permanently `unresolved`** unless the authors publish `sessionInfo.txt` or `renv.lock`.
2. **`glmnet` `4.1-10` vs `5.0`** is a major version boundary between paper receipt (`2026-01-29`) and publication (`2026-07-28`); using `2026-07-28` risks unnecessary divergence.
3. **`linux/arm64` compilation time & `apt` resolution** are unverified until an approved build runs.
4. **Cross-platform RNG / BLAS floating-point differences** (Windows author machine vs Linux ARM64 container) may produce tiny numerical variance in CV lambda selection or stratified splits.
5. **`stringi 1.8.7`** lists `file LICENSE` in CRAN DCF — verify exact license text during build.
6. **Dataset file choice:** `R Script.R:L88` expects headered `data.csv` (matching author repo `1425d9af...`, with trailing empty `<empty_col_32>` dropped by `L90–L91`). Mounting `data.csv` (or a derived headered copy of UCI `wdbc.data`) requires a validated `DatasetComparisonReport` bound to canonical UCI `d606af41...`.
7. **All three human approvals remain `pending`**, `target_frozen: false`, `approved_image_digest: null`.

### Final Readiness Verdict

**PROVENANCE PREFLIGHT COMPLETE — READY FOR HUMAN DECISION (NOT READY TO EXECUTE).**
The next milestone (Milestone 4E) can proceed **only after** explicit human sign-off selecting the snapshot date (`2026-01-29` recommended vs `2026-07-28`), pinning the `linux/arm64` image digest `sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9`, approving the derived wrapper diff and dataset choice, and completing all three decisions in [CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md).
