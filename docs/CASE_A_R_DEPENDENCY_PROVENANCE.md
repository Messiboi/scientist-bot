# Case A R Package Dependency Provenance (`10.1371/journal.pone.0353489`)

> **NO AUTHOR-ORIGINAL VERSIONS GUESSED. NO `renv.lock` FABRICATED. NO PACKAGES INSTALLED.**
>
> *Milestone 4D.5 update:* Exact **reconstructed candidate** snapshot closures are now resolved reproducibly from Posit Package Manager metadata in [CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md](CASE_A_RUNTIME_PROVENANCE_PREFLIGHT.md) (`2026-01-29` primary: `118` packages, `glmnet 4.1-10`; `2026-07-28` sensitivity: `119` packages, `glmnet 5.0`). All **author-original** versions in the table below remain **`unresolved`**.

Primary-source inspection of:
1. Paper PDF (`acab478ab5f567ca00bef434d6af7a7b1d28384e01877d5bf51cde7289485f3d`): mentions `glmnet`, `pROC`, `rsample`, `yardstick`, and `tidyverse` **without version numbers**.
2. Author repository at `788f6280c2bc823d55885b0044ba18a564e24ef1`: specifies **R version 4.5.0** in `README.md` (`L33`), contains **no `renv.lock`, no `sessionInfo.txt`, and no `DESCRIPTION`** (`R Script.R:L10` comments `results/sessionInfo.txt` as an *output*, never committed).
3. Author `README.md` (`L37–L43`) lists unused packages (`caret`, `rms`) and omits `tidyverse`, `rsample`, `yardstick`, `broom`, `fs`, `glue`, `forcats`, and `patchwork`.

## Package Evidence Table (10 Packages from `R Script.R:L24–L43`)

| Package | Verified Version | Evidence URL / Locator | CRAN License | Key Dependency Role | Platform Compatibility | Confidence & Unresolved Concerns |
| --- | --- | --- | --- | --- | --- | --- |
| `broom` | **`unresolved`** | `R Script.R:L26`, `L39`; CRAN metadata | `MIT + file LICENSE` | Tidy model outputs (depends on `generics`, `rlang`, `tibble`, etc.) | Linux/macOS/Windows (`arm64`/`amd64`) | **Unresolved version**; pure R, low numerical drift risk |
| `forcats` | **`unresolved`** | `R Script.R:L27`, `L42`; CRAN metadata | `MIT + file LICENSE` | Factor handling for plots | Linux/macOS/Windows (`arm64`/`amd64`) | **Unresolved version**; formatting only |
| `fs` | **`unresolved`** | `R Script.R:L27`, `L40`; CRAN metadata | `MIT + file LICENSE` | `dir_create()` filesystem helper (compiles C++ libuv) | Linux/macOS/Windows (`arm64`/`amd64`) | **Unresolved version**; requires C/C++ build tools if built from source |
| `glmnet` | **`unresolved`** | `R Script.R:L25`, `L35`; paper text; CRAN | `GPL-2` (or later) | **Primary model** (`cv.glmnet`, `glmnet`; Fortran/C++ + `Matrix`) | Linux/macOS/Windows (`arm64`/`amd64`) | **CRITICAL unresolved version**: minor changes in solver tolerance / RNG handling can shift CV deviance and elastic-net Brier score |
| `glue` | **`unresolved`** | `R Script.R:L27`, `L41`; CRAN metadata | `MIT + file LICENSE` | String interpolation (compiled C) | Linux/macOS/Windows (`arm64`/`amd64`) | **Unresolved version**; formatting only |
| `pROC` | **`unresolved`** | `R Script.R:L25`, `L36`; paper text; CRAN | `GPL (>= 3)` | ROC / AUC / Youden threshold (C++ via `Rcpp`) | Linux/macOS/Windows (`arm64`/`amd64`) | **High-impact unresolved version**: affects threshold/tie-breaking in Youden & AUC; not directly used in Brier formula |
| `patchwork` | **`unresolved`** | `R Script.R:L28`, `L43`; CRAN metadata | `MIT + file LICENSE` | Plot composition (`ggplot2`) | Linux/macOS/Windows (`arm64`/`amd64`) | **Unresolved version**; plotting only |
| `rsample` | **`unresolved`** | `R Script.R:L26`, `L37`; paper text; CRAN | `MIT + file LICENSE` | **Train/test split** (`initial_split(..., strata=y)`) | Linux/macOS/Windows (`arm64`/`amd64`) | **CRITICAL unresolved version**: split stratification / RNG changes alter the exact 454/115 train-test partition |
| `tidyverse` | **`unresolved`** | `R Script.R:L25`, `L34`; paper text; CRAN | `MIT + file LICENSE` | Meta-package (`dplyr`, `ggplot2`, `tidyr`, `readr`, `purrr`, etc.) | Linux/macOS/Windows (`arm64`/`amd64`) | **Unresolved version**; large transitive dependency tree (`xml2`, `curl`, `ragg`, `systemfonts` system libs on Linux) |
| `yardstick` | **`unresolved`** | `R Script.R:L26`, `L38`; paper text; CRAN | `MIT + file LICENSE` | Evaluation helpers (note: Brier computed directly at `L148`) | Linux/macOS/Windows (`arm64`/`amd64`) | **Unresolved version**; low risk if raw `mean((p_hat - y_true)^2)` is evaluated independently |

## Consequence for Reproduction Fidelity

Because `glmnet`, `rsample`, and `pROC` versions cannot be verified from primary artifacts:
- Any reproduction must record the **exact installed versions** via `sessionInfo()` and a generated post-build `renv.lock` (clearly labelled *reproduction environment*, **not** author-original).
- If the reproduction deviates from `0.012 ± 0.0005`, version drift and unstratified `cv.glmnet` random folds must be reported honestly rather than widening the tolerance.
- Do **not** run `install.packages()` automatically inside the author script.
