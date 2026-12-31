# Case A Runtime Provenance Preflight — `10.1371/journal.pone.0353489`

> **STATUS: METADATA PREFLIGHT ONLY (MILESTONE 4D.5) — NOT APPROVED, NOT BUILT, NOT EXECUTED, TARGET NOT FROZEN**
>
> **CRITICAL PROVENANCE DISTINCTION:**
> - **Metric definition:** Verified from publisher PDF text extraction (`page:9:el:306`, PMC Eq. 12 corroboration, Table 1 `0.012`, `R Script.R:L148`). Visual PDF screenshot confirmation remains **`pending`**.
> - **Candidate ARM64 image digest:** Resolved from public registry metadata (`sha256:ae8a036c...`) but **not yet approved or bound** (`approved_image_digest: null`).
> - **Reconstructed package versions:** Resolved strictly from exact PPM snapshot metadata (`2026-01-29` primary candidate, `2026-07-28` sensitivity comparison).
> - **Author-original package versions:** Remain **`unresolved` / unknown** (no `renv.lock`, `sessionInfo.txt`, or `DESCRIPTION` in author repo `788f6280...`).
> - **All 3 human approvals remain `pending`; `target_frozen = false`; runtime `approved = false`.**

---

## 1. Exact Posit Package Manager Snapshot Resolution

Queried reproducibly via [scripts/query_ppm_provenance.py](../scripts/query_ppm_provenance.py) (stdlib only, metadata only, **zero package archives downloaded**):

- **Transaction-dates API:** `https://packagemanager.posit.co/__api__/repos/cran/transaction-dates` → `HTTP 200` (`2074` entries)
  - Raw JSON SHA-256: `25b601e4489349c80eb83a77e1f3ad0c8c8807a636148837910b164a10ecf95b`
  - Headers: `date: Thu, 31 Dec 2026 10:35:39 GMT`, `x-repository-type: RSPM`, `cache-control: no-cache, no-store, must-revalidate`

| Requested Date | Actual Resolved Date | Exact Match? | API `transaction_id` | HTTP | Raw `PACKAGES` Bytes | Raw `PACKAGES` SHA-256 | Total CRAN Pkgs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `2025-12-15` *(dataset download)* | **`2025-12-15`** | **Yes** (`exact_match=True`) | `0` *(see note)* | `200` | `4,708,883` | `2f0117338c198a303f87115f2cf810c5b9cb45ae9b04625e4bdfc38ad7759cbc` | `23,072` |
| **`2026-01-29`** *(paper received — PRIMARY)* | **`2026-01-29`** | **Yes** (`exact_match=True`) | `0` *(see note)* | `200` | `4,731,943` | `04bcced21bd060282ee67579548396a23c48cfabac5b71fa1e69c74e257b13ef` | `23,100` |
| `2026-07-28` *(published — SENSITIVITY)* | **`2026-07-28`** | **Yes** (`exact_match=True`) | `0` *(see note)* | `200` | `5,114,676` | `16710932571632f57e42a35c15edc7f6ea753ab97bda5aef28201eec3807ef33` | `24,414` |

*API note:* All three entries returned `alias == resolved_date`, `repo_id: 2`, `source_id: 1`, and `transaction_id: 0` from `__api__/repos/cran/transaction-dates`. Therefore, the unique immutable identifier exposed by that public endpoint is the resolved `alias`/`date` combined with the raw `PACKAGES` SHA-256 above — **not** a unique non-zero integer transaction ID.

### 1.1 Raw Metadata Retention (Outside Git)
Per zero-bloat policy, raw 4.7–5.1 MB `PACKAGES` files are stored **outside Git** under `~/.scientist-bot/preflight/ppm-4d5/raw/` (`cran_2025-12-15_src_PACKAGES`, `cran_2026-01-29_src_PACKAGES`, `cran_2026-07-28_src_PACKAGES`). Anyone can reproduce these exact digests by running:

```bash
python scripts/query_ppm_provenance.py --dates 2025-12-15 2026-01-29 2026-07-28 \
  --save-raw-dir ~/.scientist-bot/preflight/ppm-4d5/raw --output /tmp/ppm_check.json
```

---

## 2. Direct 10 Package Version Comparison

| Package | `2025-12-15` *(reconstructed)* | **`2026-01-29`** *(primary reconstructed)* | `2026-07-28` *(sensitivity reconstructed)* | Author-Original |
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

- **Primary recommendation:** **`2026-01-29`** (`exact_match=True`, `glmnet 4.1-10`, `rsample 1.3.1`, `fs 1.6.6`, `yardstick 1.3.2`).
- **Sensitivity comparison:** **`2026-07-28`** (`exact_match=True`, `glmnet 5.0`, `rsample 1.3.2`, `fs 2.1.0`, `yardstick 1.4.0`).
- **Closure delta (`2026-01-29` vs `2026-07-28`):**
  - Only in `2026-07-28`: `['otel']`
  - Only in `2026-01-29`: `[]`

---

## 3. Complete Runtime Dependency Closures (`Depends`, `Imports`, `LinkingTo`; `Suggests` Excluded)

### 3.1 Primary Candidate: `2026-01-29` (`118` Non-Base CRAN Packages)

- **Hard runtime fields used:** `Depends`, `Imports`, `LinkingTo` (`Suggests` tracked separately: **`198`** optional packages excluded).
- **Package count:** **`118`** (`0` missing/archived/unresolved).
- **Compilation required (`NeedsCompilation: yes`):** **`58`**.
- **Verified license totals (sum = `118`):**
  - `Apache License (== 2.0)`: `2`
  - `Apache License (== 2.0) | file LICENSE`: `1`
  - `Apache License 2.0`: `1`
  - `BSD_3_clause + file LICENCE`: `1`
  - `BSD_3_clause + file LICENSE`: `1`
  - `GPL`: `3`
  - `GPL (>= 2)`: `4`
  - `GPL (>= 2) | file LICENSE`: `1`
  - `GPL (>= 3)`: `3`
  - `GPL-2`: `1`
  - `GPL-2 | GPL-3`: `4`
  - `GPL-3`: `3`
  - `LGPL (>= 2.1)`: `5`
  - `MIT + file LICENSE`: `85`
  - `MIT + file LICENSE | Unlimited`: `1`
  - `MPL-2.0 | file LICENSE`: `1`
  - `file LICENSE`: `1`

| Package | Version (`2026-01-29`) | License (CRAN DCF) | Compile? | Hard Deps (`Depends`/`Imports`/`LinkingTo`) |
| --- | --- | --- | --- | --- |
| `DBI` | `1.2.3` | `LGPL (>= 2.1)` | no | R, methods |
| `R6` | `2.6.1` | `MIT + file LICENSE` | no | R |
| `RColorBrewer` | `1.1-3` | `Apache License 2.0` | no | R |
| `Rcpp` | `1.1.1` | `GPL (>= 2)` | yes | R, methods, utils |
| `RcppEigen` | `0.3.4.0.2` | `GPL (>= 2) | file LICENSE` | yes | R, Rcpp, stats, utils |
| `S7` | `0.2.1` | `MIT + file LICENSE` | yes | R, utils |
| `askpass` | `1.2.1` | `MIT + file LICENSE` | yes | sys |
| `backports` | `1.5.0` | `GPL-2 | GPL-3` | yes | R |
| `base64enc` | `0.1-3` | `GPL-2 | GPL-3` | yes | R |
| `bit` | `4.6.0` | `GPL-2 | GPL-3` | yes | R |
| `bit64` | `4.6.0-1` | `GPL-2 | GPL-3` | yes | R, bit, graphics, methods, stats, utils |
| `blob` | `1.3.0` | `MIT + file LICENSE` | no | methods, rlang, vctrs |
| `broom` | `1.0.12` | `MIT + file LICENSE` | no | R, backports, cli, dplyr, generics, glue, lifecycle, purrr, rlang, stringr, tibble, tidyr |
| `bslib` | `0.10.0` | `MIT + file LICENSE` | no | R, base64enc, cachem, fastmap, grDevices, htmltools, jquerylib, jsonlite, lifecycle, memoise, mime, rlang, sass |
| `cachem` | `1.1.0` | `MIT + file LICENSE` | yes | fastmap, rlang |
| `callr` | `3.7.6` | `MIT + file LICENSE` | no | R, R6, processx, utils |
| `cellranger` | `1.1.0` | `MIT + file LICENSE` | no | R, rematch, tibble |
| `cli` | `3.6.5` | `MIT + file LICENSE` | yes | R, utils |
| `clipr` | `0.8.0` | `GPL-3` | no | utils |
| `conflicted` | `1.2.0` | `MIT + file LICENSE` | no | R, cli, memoise, rlang |
| `cpp11` | `0.5.3` | `MIT + file LICENSE` | no | R |
| `crayon` | `1.5.3` | `MIT + file LICENSE` | no | grDevices, methods, utils |
| `curl` | `7.0.0` | `MIT + file LICENSE` | yes | R |
| `data.table` | `1.18.2.1` | `MPL-2.0 | file LICENSE` | yes | R, methods |
| `dbplyr` | `2.5.1` | `MIT + file LICENSE` | no | DBI, R, R6, blob, cli, dplyr, glue, lifecycle, magrittr, methods, pillar, purrr, rlang, tibble, tidyr, tidyselect, utils, vctrs, withr |
| `digest` | `0.6.39` | `GPL (>= 2)` | yes | R, utils |
| `dplyr` | `1.1.4` | `MIT + file LICENSE` | yes | R, R6, cli, generics, glue, lifecycle, magrittr, methods, pillar, rlang, tibble, tidyselect, utils, vctrs |
| `dtplyr` | `1.3.2` | `MIT + file LICENSE` | no | R, cli, data.table, dplyr, glue, lifecycle, rlang, tibble, tidyselect, vctrs |
| `evaluate` | `1.0.5` | `MIT + file LICENSE` | no | R |
| `farver` | `2.1.2` | `MIT + file LICENSE` | yes | — |
| `fastmap` | `1.2.0` | `MIT + file LICENSE` | yes | — |
| `fontawesome` | `0.5.3` | `MIT + file LICENSE` | no | R, htmltools, rlang |
| `forcats` | `1.0.1` | `MIT + file LICENSE` | no | R, cli, glue, lifecycle, magrittr, rlang, tibble |
| `foreach` | `1.5.2` | `Apache License (== 2.0)` | no | R, codetools, iterators, utils |
| `fs` | `1.6.6` | `MIT + file LICENSE` | yes | R, methods |
| `furrr` | `0.3.1` | `MIT + file LICENSE` | no | R, future, globals, lifecycle, purrr, rlang, vctrs |
| `future` | `1.69.0` | `LGPL (>= 2.1)` | no | R, digest, globals, listenv, parallel, parallelly, utils |
| `gargle` | `1.6.0` | `MIT + file LICENSE` | no | R, cli, fs, glue, httr, jsonlite, lifecycle, openssl, rappdirs, rlang, stats, utils, withr |
| `generics` | `0.1.4` | `MIT + file LICENSE` | no | R, methods |
| `ggplot2` | `4.0.1` | `MIT + file LICENSE` | no | R, S7, cli, grDevices, grid, gtable, isoband, lifecycle, rlang, scales, stats, vctrs, withr |
| `glmnet` | `4.1-10` | `GPL-2` | yes | Matrix, R, Rcpp, RcppEigen, foreach, methods, shape, survival, utils |
| `globals` | `0.18.0` | `LGPL (>= 2.1)` | no | R, codetools |
| `glue` | `1.8.0` | `MIT + file LICENSE` | yes | R, methods |
| `googledrive` | `2.1.2` | `MIT + file LICENSE` | no | R, cli, gargle, glue, httr, jsonlite, lifecycle, magrittr, pillar, purrr, rlang, tibble, utils, uuid, vctrs, withr |
| `googlesheets4` | `1.1.2` | `MIT + file LICENSE` | no | R, cellranger, cli, curl, gargle, glue, googledrive, httr, ids, lifecycle, magrittr, methods, purrr, rematch2, rlang, tibble, utils, vctrs, withr |
| `gtable` | `0.3.6` | `MIT + file LICENSE` | no | R, cli, glue, grid, lifecycle, rlang, stats |
| `hardhat` | `1.4.2` | `MIT + file LICENSE` | no | R, cli, glue, rlang, sparsevctrs, tibble, vctrs |
| `haven` | `2.5.5` | `MIT + file LICENSE` | yes | R, cli, cpp11, forcats, hms, lifecycle, methods, readr, rlang, tibble, tidyselect, vctrs |
| `highr` | `0.11` | `GPL` | no | R, xfun |
| `hms` | `1.1.4` | `MIT + file LICENSE` | no | cli, lifecycle, methods, pkgconfig, rlang, vctrs |
| `htmltools` | `0.5.9` | `GPL (>= 2)` | yes | R, base64enc, digest, fastmap, grDevices, rlang, utils |
| `httr` | `1.4.7` | `MIT + file LICENSE` | no | R, R6, curl, jsonlite, mime, openssl |
| `ids` | `1.0.1` | `MIT + file LICENSE` | no | openssl, uuid |
| `isoband` | `0.3.0` | `MIT + file LICENSE` | yes | cli, cpp11, grid, rlang, utils |
| `iterators` | `1.0.14` | `Apache License (== 2.0)` | no | R, utils |
| `jquerylib` | `0.1.4` | `MIT + file LICENSE` | no | htmltools |
| `jsonlite` | `2.0.0` | `MIT + file LICENSE` | yes | methods |
| `knitr` | `1.51` | `GPL` | no | R, evaluate, highr, methods, tools, xfun, yaml |
| `labeling` | `0.4.3` | `MIT + file LICENSE | Unlimited` | no | graphics, stats |
| `lifecycle` | `1.0.5` | `MIT + file LICENSE` | no | R, cli, rlang |
| `listenv` | `0.10.0` | `LGPL (>= 2.1)` | no | R |
| `lubridate` | `1.9.4` | `GPL (>= 2)` | yes | R, generics, methods, timechange |
| `magrittr` | `2.0.4` | `MIT + file LICENSE` | yes | R |
| `memoise` | `2.0.1` | `MIT + file LICENSE` | no | cachem, rlang |
| `mime` | `0.13` | `GPL` | yes | tools |
| `modelr` | `0.1.11` | `GPL-3` | no | R, broom, magrittr, purrr, rlang, tibble, tidyr, tidyselect, vctrs |
| `openssl` | `2.3.4` | `MIT + file LICENSE` | yes | askpass |
| `pROC` | `1.19.0.1` | `GPL (>= 3)` | yes | R, Rcpp, methods |
| `parallelly` | `1.46.1` | `LGPL (>= 2.1)` | yes | parallel, tools, utils |
| `patchwork` | `1.3.2` | `MIT + file LICENSE` | no | cli, farver, ggplot2, grDevices, graphics, grid, gtable, rlang, stats, utils |
| `pillar` | `1.11.1` | `MIT + file LICENSE` | no | cli, glue, lifecycle, rlang, utf8, utils, vctrs |
| `pkgconfig` | `2.0.3` | `MIT + file LICENSE` | no | utils |
| `prettyunits` | `1.2.0` | `MIT + file LICENSE` | no | R |
| `processx` | `3.8.6` | `MIT + file LICENSE` | yes | R, R6, ps, utils |
| `progress` | `1.2.3` | `MIT + file LICENSE` | no | R, R6, crayon, hms, prettyunits |
| `ps` | `1.9.1` | `MIT + file LICENSE` | yes | R, utils |
| `purrr` | `1.2.1` | `MIT + file LICENSE` | yes | R, cli, lifecycle, magrittr, rlang, vctrs |
| `ragg` | `1.5.0` | `MIT + file LICENSE` | yes | systemfonts, textshaping |
| `rappdirs` | `0.3.4` | `MIT + file LICENSE` | yes | R |
| `readr` | `2.1.6` | `MIT + file LICENSE` | yes | R, R6, cli, clipr, cpp11, crayon, hms, lifecycle, methods, rlang, tibble, tzdb, utils, vroom |
| `readxl` | `1.4.5` | `MIT + file LICENSE` | yes | R, cellranger, cpp11, progress, tibble, utils |
| `rematch` | `2.0.0` | `MIT + file LICENSE` | no | — |
| `rematch2` | `2.1.2` | `MIT + file LICENSE` | no | tibble |
| `reprex` | `2.1.1` | `MIT + file LICENSE` | no | R, callr, cli, clipr, fs, glue, knitr, lifecycle, rlang, rmarkdown, rstudioapi, utils, withr |
| `rlang` | `1.1.7` | `MIT + file LICENSE` | yes | R, utils |
| `rmarkdown` | `2.30` | `GPL-3` | no | R, bslib, evaluate, fontawesome, htmltools, jquerylib, jsonlite, knitr, methods, tinytex, tools, utils, xfun, yaml |
| `rsample` | `1.3.1` | `MIT + file LICENSE` | no | R, cli, dplyr, furrr, generics, glue, lifecycle, methods, pillar, purrr, rlang, slider, tibble, tidyr, tidyselect, vctrs |
| `rstudioapi` | `0.18.0` | `MIT + file LICENSE` | no | — |
| `rvest` | `1.0.5` | `MIT + file LICENSE` | no | R, cli, glue, httr, lifecycle, magrittr, rlang, selectr, tibble, xml2 |
| `sass` | `0.4.10` | `MIT + file LICENSE` | yes | R6, fs, htmltools, rappdirs, rlang |
| `scales` | `1.4.0` | `MIT + file LICENSE` | no | R, R6, RColorBrewer, cli, farver, glue, labeling, lifecycle, rlang, viridisLite |
| `selectr` | `0.5-1` | `BSD_3_clause + file LICENCE` | no | R, R6, methods, stringr |
| `shape` | `1.4.6.1` | `GPL (>= 3)` | no | R, grDevices, graphics, stats |
| `slider` | `0.3.3` | `MIT + file LICENSE` | yes | R, cli, rlang, vctrs, warp |
| `sparsevctrs` | `0.3.6` | `MIT + file LICENSE` | yes | R, cli, rlang, vctrs |
| `stringi` | `1.8.7` | `file LICENSE` | yes | R, stats, tools, utils |
| `stringr` | `1.6.0` | `MIT + file LICENSE` | no | R, cli, glue, lifecycle, magrittr, rlang, stringi, vctrs |
| `sys` | `3.4.3` | `MIT + file LICENSE` | yes | — |
| `systemfonts` | `1.3.1` | `MIT + file LICENSE` | yes | R, base64enc, cpp11, grid, jsonlite, lifecycle, tools, utils |
| `textshaping` | `1.0.4` | `MIT + file LICENSE` | yes | R, cpp11, lifecycle, stats, stringi, systemfonts, utils |
| `tibble` | `3.3.1` | `MIT + file LICENSE` | yes | R, cli, lifecycle, magrittr, methods, pillar, pkgconfig, rlang, utils, vctrs |
| `tidyr` | `1.3.2` | `MIT + file LICENSE` | yes | R, cli, cpp11, dplyr, glue, lifecycle, magrittr, purrr, rlang, stringr, tibble, tidyselect, utils, vctrs |
| `tidyselect` | `1.2.1` | `MIT + file LICENSE` | yes | R, cli, glue, lifecycle, rlang, vctrs, withr |
| `tidyverse` | `2.0.0` | `MIT + file LICENSE` | no | R, broom, cli, conflicted, dbplyr, dplyr, dtplyr, forcats, ggplot2, googledrive, googlesheets4, haven, hms, httr, jsonlite, lubridate, magrittr, modelr, pillar, purrr, ragg, readr, readxl, reprex, rlang, rstudioapi, rvest, stringr, tibble, tidyr, xml2 |
| `timechange` | `0.3.0` | `GPL (>= 3)` | yes | R, cpp11 |
| `tinytex` | `0.58` | `MIT + file LICENSE` | no | xfun |
| `tzdb` | `0.5.0` | `MIT + file LICENSE` | yes | R, cpp11 |
| `utf8` | `1.2.6` | `Apache License (== 2.0) | file LICENSE` | yes | R |
| `uuid` | `1.2-2` | `MIT + file LICENSE` | yes | R |
| `vctrs` | `0.7.1` | `MIT + file LICENSE` | yes | R, cli, glue, lifecycle, rlang |
| `viridisLite` | `0.4.2` | `MIT + file LICENSE` | no | R |
| `vroom` | `1.7.0` | `MIT + file LICENSE` | yes | R, bit64, cli, cpp11, crayon, glue, hms, lifecycle, methods, progress, rlang, stats, tibble, tidyselect, tzdb, vctrs, withr |
| `warp` | `0.2.3` | `MIT + file LICENSE` | yes | R |
| `withr` | `3.0.2` | `MIT + file LICENSE` | no | R, grDevices, graphics |
| `xfun` | `0.56` | `MIT + file LICENSE` | yes | R, grDevices, stats, tools |
| `xml2` | `1.5.2` | `MIT + file LICENSE` | yes | R, cli, methods, rlang |
| `yaml` | `2.3.12` | `BSD_3_clause + file LICENSE` | yes | — |
| `yardstick` | `1.3.2` | `MIT + file LICENSE` | yes | R, cli, dplyr, generics, hardhat, lifecycle, rlang, tibble, tidyselect, utils, vctrs, withr |

### 3.2 Sensitivity Candidate: `2026-07-28` (`119` Non-Base CRAN Packages)

- **Hard runtime fields used:** `Depends`, `Imports`, `LinkingTo` (`Suggests` tracked separately: **`201`** optional packages excluded).
- **Package count:** **`119`** (`0` missing/archived/unresolved).
- **Compilation required (`NeedsCompilation: yes`):** **`58`**.
- **Verified license totals (sum = `119`):**
  - `Apache License (== 2.0)`: `2`
  - `Apache License (== 2.0) | file LICENSE`: `1`
  - `Apache License (>= 2)`: `2`
  - `Apache License 2.0`: `1`
  - `BSD_3_clause + file LICENCE`: `1`
  - `BSD_3_clause + file LICENSE`: `1`
  - `GPL`: `3`
  - `GPL (>= 2)`: `3`
  - `GPL (>= 2) | file LICENSE`: `1`
  - `GPL (>= 3)`: `3`
  - `GPL-2`: `1`
  - `GPL-2 | GPL-3`: `4`
  - `GPL-3`: `3`
  - `LGPL (>= 2.1)`: `3`
  - `MIT + file LICENSE`: `87`
  - `MIT + file LICENSE | Unlimited`: `1`
  - `MPL-2.0 | file LICENSE`: `1`
  - `file LICENSE`: `1`

| Package | Version (`2026-07-28`) | License (CRAN DCF) | Compile? | Hard Deps (`Depends`/`Imports`/`LinkingTo`) |
| --- | --- | --- | --- | --- |
| `DBI` | `1.3.0` | `LGPL (>= 2.1)` | no | R, methods |
| `R6` | `2.6.1` | `MIT + file LICENSE` | no | R |
| `RColorBrewer` | `1.1-3` | `Apache License 2.0` | no | R |
| `Rcpp` | `1.1.2` | `GPL (>= 2)` | yes | R, methods, utils |
| `RcppEigen` | `0.3.4.0.2` | `GPL (>= 2) | file LICENSE` | yes | R, Rcpp, stats, utils |
| `S7` | `0.2.2` | `MIT + file LICENSE` | yes | R, utils |
| `askpass` | `1.2.1` | `MIT + file LICENSE` | yes | sys |
| `backports` | `1.5.1` | `GPL-2 | GPL-3` | yes | R |
| `base64enc` | `0.1-6` | `GPL-2 | GPL-3` | yes | R |
| `bit` | `4.6.0` | `GPL-2 | GPL-3` | yes | R |
| `bit64` | `4.8.2` | `GPL-2 | GPL-3` | yes | R, bit, graphics, methods, stats, utils |
| `blob` | `1.3.0` | `MIT + file LICENSE` | no | methods, rlang, vctrs |
| `broom` | `1.0.13` | `MIT + file LICENSE` | no | R, backports, cli, dplyr, generics, glue, lifecycle, purrr, rlang, stringr, tibble, tidyr |
| `bslib` | `0.11.0` | `MIT + file LICENSE` | no | R, base64enc, cachem, fastmap, grDevices, htmltools, jquerylib, jsonlite, lifecycle, memoise, mime, rlang, sass |
| `cachem` | `1.1.0` | `MIT + file LICENSE` | yes | fastmap, rlang |
| `callr` | `3.8.0` | `MIT + file LICENSE` | no | R, R6, otel, processx, utils |
| `cellranger` | `1.1.0` | `MIT + file LICENSE` | no | R, rematch, tibble |
| `cli` | `3.6.6` | `MIT + file LICENSE` | yes | R, utils |
| `clipr` | `0.8.1` | `GPL-3` | no | utils |
| `conflicted` | `1.2.0` | `MIT + file LICENSE` | no | R, cli, memoise, rlang |
| `cpp11` | `0.5.5` | `MIT + file LICENSE` | no | R |
| `crayon` | `1.5.3` | `MIT + file LICENSE` | no | grDevices, methods, utils |
| `curl` | `7.1.0` | `MIT + file LICENSE` | yes | R |
| `data.table` | `1.18.4` | `MPL-2.0 | file LICENSE` | yes | R, methods |
| `dbplyr` | `2.6.0` | `MIT + file LICENSE` | no | DBI, R, R6, blob, cli, dplyr, glue, lifecycle, magrittr, methods, pillar, purrr, rlang, tibble, tidyr, tidyselect, utils, vctrs, withr |
| `digest` | `0.6.39` | `GPL (>= 2)` | yes | R, utils |
| `dplyr` | `1.2.1` | `MIT + file LICENSE` | yes | R, R6, cli, generics, glue, lifecycle, magrittr, methods, pillar, rlang, tibble, tidyselect, utils, vctrs |
| `dtplyr` | `1.3.3` | `MIT + file LICENSE` | no | R, cli, data.table, dplyr, glue, lifecycle, rlang, tibble, tidyselect, vctrs |
| `evaluate` | `1.0.5` | `MIT + file LICENSE` | no | R |
| `farver` | `2.1.2` | `MIT + file LICENSE` | yes | — |
| `fastmap` | `1.2.0` | `MIT + file LICENSE` | yes | — |
| `fontawesome` | `0.5.3` | `MIT + file LICENSE` | no | R, htmltools, rlang |
| `forcats` | `1.0.1` | `MIT + file LICENSE` | no | R, cli, glue, lifecycle, magrittr, rlang, tibble |
| `foreach` | `1.5.2` | `Apache License (== 2.0)` | no | R, codetools, iterators, utils |
| `fs` | `2.1.0` | `MIT + file LICENSE` | yes | R, methods |
| `furrr` | `0.4.0` | `MIT + file LICENSE` | no | R, future, globals, purrr, rlang, vctrs |
| `future` | `1.75.0` | `Apache License (>= 2)` | no | R, digest, globals, listenv, parallel, parallelly, tools, utils |
| `gargle` | `1.6.1` | `MIT + file LICENSE` | no | R, cli, fs, glue, httr, jsonlite, lifecycle, openssl, rappdirs, rlang, stats, utils, withr |
| `generics` | `0.1.4` | `MIT + file LICENSE` | no | R, methods |
| `ggplot2` | `4.0.3` | `MIT + file LICENSE` | no | R, S7, cli, grDevices, grid, gtable, isoband, lifecycle, rlang, scales, stats, vctrs, withr |
| `glmnet` | `5.0` | `GPL-2` | yes | Matrix, R, Rcpp, RcppEigen, foreach, methods, shape, survival, utils |
| `globals` | `0.19.1` | `LGPL (>= 2.1)` | no | R, codetools |
| `glue` | `1.8.1` | `MIT + file LICENSE` | yes | R, methods |
| `googledrive` | `2.1.2` | `MIT + file LICENSE` | no | R, cli, gargle, glue, httr, jsonlite, lifecycle, magrittr, pillar, purrr, rlang, tibble, utils, uuid, vctrs, withr |
| `googlesheets4` | `1.1.2` | `MIT + file LICENSE` | no | R, cellranger, cli, curl, gargle, glue, googledrive, httr, ids, lifecycle, magrittr, methods, purrr, rematch2, rlang, tibble, utils, vctrs, withr |
| `gtable` | `0.3.6` | `MIT + file LICENSE` | no | R, cli, glue, grid, lifecycle, rlang, stats |
| `hardhat` | `1.4.3` | `MIT + file LICENSE` | no | R, cli, glue, rlang, sparsevctrs, tibble, vctrs |
| `haven` | `2.5.5` | `MIT + file LICENSE` | yes | R, cli, cpp11, forcats, hms, lifecycle, methods, readr, rlang, tibble, tidyselect, vctrs |
| `highr` | `0.12` | `GPL` | no | R, xfun |
| `hms` | `1.1.4` | `MIT + file LICENSE` | no | cli, lifecycle, methods, pkgconfig, rlang, vctrs |
| `htmltools` | `0.5.9` | `GPL (>= 2)` | yes | R, base64enc, digest, fastmap, grDevices, rlang, utils |
| `httr` | `1.4.8` | `MIT + file LICENSE` | no | R, R6, curl, jsonlite, mime, openssl |
| `ids` | `1.0.1` | `MIT + file LICENSE` | no | openssl, uuid |
| `isoband` | `0.3.0` | `MIT + file LICENSE` | yes | cli, cpp11, grid, rlang, utils |
| `iterators` | `1.0.14` | `Apache License (== 2.0)` | no | R, utils |
| `jquerylib` | `0.1.4` | `MIT + file LICENSE` | no | htmltools |
| `jsonlite` | `2.0.0` | `MIT + file LICENSE` | yes | methods |
| `knitr` | `1.51` | `GPL` | no | R, evaluate, highr, methods, tools, xfun, yaml |
| `labeling` | `0.4.3` | `MIT + file LICENSE | Unlimited` | no | graphics, stats |
| `lifecycle` | `1.0.5` | `MIT + file LICENSE` | no | R, cli, rlang |
| `listenv` | `1.0.0` | `Apache License (>= 2)` | no | R |
| `lubridate` | `1.9.5` | `MIT + file LICENSE` | yes | R, generics, methods, timechange |
| `magrittr` | `2.0.5` | `MIT + file LICENSE` | yes | R |
| `memoise` | `2.0.1` | `MIT + file LICENSE` | no | cachem, rlang |
| `mime` | `0.13` | `GPL` | yes | tools |
| `modelr` | `0.1.11` | `GPL-3` | no | R, broom, magrittr, purrr, rlang, tibble, tidyr, tidyselect, vctrs |
| `openssl` | `2.4.2` | `MIT + file LICENSE` | yes | askpass |
| `otel` | `0.2.0` | `MIT + file LICENSE` | no | R |
| `pROC` | `1.19.0.1` | `GPL (>= 3)` | yes | R, Rcpp, methods |
| `parallelly` | `1.48.0` | `LGPL (>= 2.1)` | yes | parallel, tools, utils |
| `patchwork` | `1.3.2` | `MIT + file LICENSE` | no | cli, farver, ggplot2, grDevices, graphics, grid, gtable, rlang, stats, utils |
| `pillar` | `1.11.1` | `MIT + file LICENSE` | no | cli, glue, lifecycle, rlang, utf8, utils, vctrs |
| `pkgconfig` | `2.0.3` | `MIT + file LICENSE` | no | utils |
| `prettyunits` | `1.2.0` | `MIT + file LICENSE` | no | R |
| `processx` | `3.9.0` | `MIT + file LICENSE` | yes | R, R6, ps, utils |
| `progress` | `1.2.3` | `MIT + file LICENSE` | no | R, R6, crayon, hms, prettyunits |
| `ps` | `1.9.3` | `MIT + file LICENSE` | yes | R, utils |
| `purrr` | `1.2.2` | `MIT + file LICENSE` | yes | R, cli, lifecycle, magrittr, rlang, vctrs |
| `ragg` | `1.5.2` | `MIT + file LICENSE` | yes | systemfonts, textshaping |
| `rappdirs` | `0.3.4` | `MIT + file LICENSE` | yes | R |
| `readr` | `2.2.0` | `MIT + file LICENSE` | yes | R, R6, cli, clipr, cpp11, crayon, glue, hms, lifecycle, methods, rlang, tibble, tzdb, utils, vroom, withr |
| `readxl` | `1.5.0` | `MIT + file LICENSE` | yes | R, cellranger, cpp11, progress, tibble, utils |
| `rematch` | `2.0.0` | `MIT + file LICENSE` | no | — |
| `rematch2` | `2.1.2` | `MIT + file LICENSE` | no | tibble |
| `reprex` | `2.1.1` | `MIT + file LICENSE` | no | R, callr, cli, clipr, fs, glue, knitr, lifecycle, rlang, rmarkdown, rstudioapi, utils, withr |
| `rlang` | `1.3.0` | `MIT + file LICENSE` | yes | R, utils |
| `rmarkdown` | `2.31` | `GPL-3` | no | R, bslib, evaluate, fontawesome, htmltools, jquerylib, jsonlite, knitr, methods, tinytex, tools, utils, xfun, yaml |
| `rsample` | `1.3.2` | `MIT + file LICENSE` | no | R, cli, dplyr, furrr, generics, glue, lifecycle, methods, pillar, purrr, rlang, slider, tibble, tidyr, tidyselect, vctrs |
| `rstudioapi` | `0.19.0` | `MIT + file LICENSE` | no | — |
| `rvest` | `1.0.5` | `MIT + file LICENSE` | no | R, cli, glue, httr, lifecycle, magrittr, rlang, selectr, tibble, xml2 |
| `sass` | `0.4.10` | `MIT + file LICENSE` | yes | R6, fs, htmltools, rappdirs, rlang |
| `scales` | `1.4.0` | `MIT + file LICENSE` | no | R, R6, RColorBrewer, cli, farver, glue, labeling, lifecycle, rlang, viridisLite |
| `selectr` | `0.6-0` | `BSD_3_clause + file LICENCE` | no | R, R6 |
| `shape` | `1.4.6.1` | `GPL (>= 3)` | no | R, grDevices, graphics, stats |
| `slider` | `0.3.3` | `MIT + file LICENSE` | yes | R, cli, rlang, vctrs, warp |
| `sparsevctrs` | `0.3.6` | `MIT + file LICENSE` | yes | R, cli, rlang, vctrs |
| `stringi` | `1.8.7` | `file LICENSE` | yes | R, stats, tools, utils |
| `stringr` | `1.6.0` | `MIT + file LICENSE` | no | R, cli, glue, lifecycle, magrittr, rlang, stringi, vctrs |
| `sys` | `3.4.3` | `MIT + file LICENSE` | yes | — |
| `systemfonts` | `1.3.2` | `MIT + file LICENSE` | yes | R, base64enc, cpp11, grid, jsonlite, lifecycle, tools, utils |
| `textshaping` | `1.0.5` | `MIT + file LICENSE` | yes | R, cpp11, lifecycle, stats, stringi, systemfonts, utils |
| `tibble` | `3.3.1` | `MIT + file LICENSE` | yes | R, cli, lifecycle, magrittr, methods, pillar, pkgconfig, rlang, utils, vctrs |
| `tidyr` | `1.3.2` | `MIT + file LICENSE` | yes | R, cli, cpp11, dplyr, glue, lifecycle, magrittr, purrr, rlang, stringr, tibble, tidyselect, utils, vctrs |
| `tidyselect` | `1.2.1` | `MIT + file LICENSE` | yes | R, cli, glue, lifecycle, rlang, vctrs, withr |
| `tidyverse` | `2.0.0` | `MIT + file LICENSE` | no | R, broom, cli, conflicted, dbplyr, dplyr, dtplyr, forcats, ggplot2, googledrive, googlesheets4, haven, hms, httr, jsonlite, lubridate, magrittr, modelr, pillar, purrr, ragg, readr, readxl, reprex, rlang, rstudioapi, rvest, stringr, tibble, tidyr, xml2 |
| `timechange` | `0.4.0` | `GPL (>= 3)` | yes | R, cpp11 |
| `tinytex` | `0.60` | `MIT + file LICENSE` | no | xfun |
| `tzdb` | `0.5.0` | `MIT + file LICENSE` | yes | R, cpp11 |
| `utf8` | `1.2.6` | `Apache License (== 2.0) | file LICENSE` | yes | R |
| `uuid` | `1.2-2` | `MIT + file LICENSE` | yes | R |
| `vctrs` | `0.7.3` | `MIT + file LICENSE` | yes | R, cli, glue, lifecycle, rlang |
| `viridisLite` | `0.4.3` | `MIT + file LICENSE` | no | R |
| `vroom` | `1.7.1` | `MIT + file LICENSE` | yes | R, bit64, cli, cpp11, crayon, glue, hms, lifecycle, methods, progress, rlang, stats, tibble, tidyselect, tzdb, vctrs, withr |
| `warp` | `0.2.3` | `MIT + file LICENSE` | yes | R |
| `withr` | `3.0.3` | `MIT + file LICENSE` | no | R, grDevices, graphics |
| `xfun` | `0.60` | `MIT + file LICENSE` | yes | R, grDevices, stats, tools |
| `xml2` | `1.6.0` | `MIT + file LICENSE` | yes | R, cli, methods, rlang |
| `yaml` | `2.3.12` | `BSD_3_clause + file LICENSE` | yes | — |
| `yardstick` | `1.4.0` | `MIT + file LICENSE` | yes | R, cli, dplyr, generics, hardhat, lifecycle, rlang, tibble, tidyselect, utils, vctrs, withr |

*(Base/recommended R packages bundled with R 4.5.0 such as `base`, `stats`, `utils`, `Matrix`, `MASS`, and `survival` are excluded from the CRAN closure count. `stringi` declares non-SPDX shorthand `file LICENSE` — inspect its `LICENSE` file during build before final redistribution clearance.)*

---

## 4. ARM64 Binary Availability Investigation (Honest Finding)

Checked directly against PPM endpoints on `2026-12-31` (using R `4.5.0` `aarch64-unknown-linux-gnu` `User-Agent`, **zero `.tar.gz`/binary downloads**):

| Endpoint Tested (`2026-01-29`) | HTTP | Bytes | SHA-256 Prefix | `Built:` Field? | Interpretation |
| --- | --- | --- | --- | --- | --- |
| `/cran/__linux__/noble/2026-01-29/src/contrib/PACKAGES` | `200` | `4,731,943` | `04bcced21bd06028` | **`False`** | **Source fallback index** (identical SHA to `/cran/2026-01-29/src/contrib/PACKAGES`) |
| `/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/PACKAGES` | `200` | `4,731,943` | `04bcced21bd06028` | **`False`** | **Source fallback index** (identical SHA to `/cran/2026-01-29/src/contrib/PACKAGES`) |
| `/cran/__linux__/manylinux_2_28/2026-01-29/src/contrib/PACKAGES` | `200` | `4,731,943` | `04bcced21bd06028` | **`False`** | **Source fallback index** |
| `/cran/__linux__/noble-aarch64/2026-01-29/src/contrib/PACKAGES` | `404` | — | — | — | Not found |

**Conclusion (M4D.5 — SUPERSEDED IN PART by Sections 9.2, 10.2, and 13):** From `PACKAGES` DCF metadata alone, precompiled `linux/arm64` binaries could not be established (every `HTTP 200` returned source DCF bytes without `Built:`). Subsequent M4D.6/M4D.7 package-level `HTTP HEAD` probes returned `X-Package-Type: binary` / `X-Package-Binary-Tag: 4.5-noble-arm64` for all `118/118` packages. Because **zero `.tar.gz` bodies have been downloaded or installed yet**, build planning **retains the full compiler and `-dev` header toolchain** conservatively so source fallback remains supported during the authorized build.

---

## 5. Docker Image Provenance & OS / `apt` Reproducibility

### 5.1 `rocker/r-ver:4.5.0` Immutable Digests (Verified `2026-12-31`, Zero Layers Pulled)
- **Multi-platform OCI index digest** (`application/vnd.oci.image.index.v1+json`, last pushed `2025-06-13T10:18:41.339628Z`):
  `sha256:f97b4944221bdc309583dfbc37dc0bf2654cfbd1f330cded047aeec4ae5df7e3`
- **`linux/arm64` child-manifest digest** (`application/vnd.oci.image.manifest.v1+json`, `339,134,734` B compressed):
  **`sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9`** *(NOT yet approved or bound)*
- **`linux/amd64` child-manifest digest:**
  `sha256:5e8963d73b87865e0ad779df4202555fb1b436ee95dc7d7442450308b8ea77f3` (`360,830,181` B compressed)

### 5.2 Corrected OS Dependency Notes (Ubuntu 24.04 `noble`)
- **`libtiff5-dev` correction:** Ubuntu 24.04 `noble` **does** provide `libtiff5-dev` as a **transitional package** depending on `libtiff-dev` (it was incorrect to imply it might be unavailable). Prefer **`libtiff-dev`** directly in future Dockerfiles to avoid transitional indirection.
- **Recommended build-time OS headers for ARM64 source compilation (unverified until build):**
  - Compilers/build: `build-essential`, `gfortran`, `pkg-config`
  - System libraries: `libcurl4-openssl-dev`, `libssl-dev`, `libxml2-dev`, `libicu-dev` (for `stringi`), `libfontconfig1-dev`, `libfreetype6-dev`, `libharfbuzz-dev`, `libfribidi-dev`, `libpng-dev`, `libtiff-dev`, `libjpeg-dev`

### 5.3 Making `apt` Dependencies Reproducible
Pinning `rocker/r-ver@sha256:ae8a036c...` **does NOT pin `apt` packages** installed during `docker build`.
- **Verified metadata endpoint:** `https://snapshot.ubuntu.com/ubuntu/20260129T000000Z/dists/noble/Release` returned **`HTTP 200`** (`Content-Length: 254968`, `Last-Modified: Thu, 25 Apr 2024 15:10:23 GMT`).
- Future builds should point `/etc/apt/sources.list` (or use Ubuntu 24.04 `apt --snapshot 20260129T000000Z`) at a pinned `snapshot.ubuntu.com` timestamp AND record exact installed versions via `dpkg-query -W` inside the build provenance artifact.

---

## 6. Minimal Proposed Derived R Execution Wrapper Diff (Unchanged Original)

Pinned `R Script.R` (`SHA-256: 2eabc8510fad73825caef2ea124e51b7ebc671ac7b8405407ac352f2189679f9`, `575` lines) has `0` `source()` calls, `0` relative helper imports, and `0` `setwd()` calls. Only the minimal wrapper changes below are proposed (original script stays untouched; Youden `y_test` leakage, missing shared `foldid`, `>=` stability threshold, and `set.seed(42)` are preserved verbatim):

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
@@ -64,10 +67,10 @@ THEME_BASE <- theme_minimal(base_size = 12) +
-ROOT <- "C:/Users/kokye/OneDrive/Desktop/Research1"
-DATA_PATH <- file.path(ROOT, "data.csv")
+ROOT <- "/artifacts"
+DATA_PATH <- "/input/data/data.csv"
 
-OUT_RESULTS <- file.path(ROOT, "results")
+OUT_RESULTS <- "/artifacts/results"
@@ -565,6 +568,14 @@ print(p_roc_all)
 ggsave(file.path(OUT_FIG, "roc_all_models.png"), p_roc_all, width = 7.5, height = 5.5, dpi = 300)
 
+# Optional additive diagnostic export (does NOT alter any calculation):
+raw_preds <- tibble(
+  id = seq_along(y_test),
+  y_true = y_test,
+  p_glm = as.numeric(p_glm),
+  p_ridge = as.numeric(p_ridge),
+  p_lasso = as.numeric(p_lasso),
+  p_enet = if (!is.null(p_enet)) as.numeric(p_enet) else NA_real_
+)
+write_csv(raw_preds, file.path(OUT_TAB, "test_predictions_raw.csv"))
```

---

## 7. Build-Time vs. Offline Execution Separation

| Phase | Network? | Inputs / Action | Outputs |
| --- | --- | --- | --- |
| **Build-time** *(requires separate approval)* | Yes (PPM & `snapshot.ubuntu.com` only) | Pull `rocker/r-ver@sha256:ae8a036c...`, install pinned `apt` libs + `2026-01-29` CRAN snapshot | `dpkg-query.txt`, `sessionInfo.txt`, `installed_packages.json`, reproduction `renv.lock` |
| **Offline execution** *(requires 3/3 approvals)* | **`--network none`** | Mount clean snapshot `/workspace:ro`, derived wrapper `:ro`, verified dataset `:ro`, `/artifacts:rw` | Predictions CSV, metrics, figures, `sessionInfo.txt`, redacted logs |
| **Independent evaluation** | None | `evaluate_brier_predictions()` in Python | `independent_evaluation.json` |

---

## 8. Final Readiness & Remaining Blockers

- **Approved status:** `examples/case_a_approval_packet.json` unchanged — all 3 decisions **`pending`**, `target_frozen = false`, `approved_image_digest = null`, `docker/case_a/runtime_manifest.json` `approved = false`.
- **Remaining blockers before environment build or execution:**
  1. Explicit human decision confirming primary snapshot date (`2026-01-29` recommended) and optional `2026-07-28` sensitivity run.
  2. Explicit human visual PDF screenshot confirmation of Equation 12 on PLOS PDF page 9 (text extraction verified; screenshot confirmation still pending).
  3. Explicit human approval of `rocker/r-ver@sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9` and `snapshot.ubuntu.com` timestamp (`20260129T000000Z`).
  4. Human review & hash-binding of the derived wrapper diff and exact dataset file (canonical `wdbc.data` vs. derived headered CSV + verified `DatasetComparisonReport`).
  5. Signing all 3 decisions in [CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md) and freezing the target.
---

## 9. Milestone 4D.6 — Compatibility Verification, `HEAD` Binary Proof & Ubuntu Snapshot Completeness

> **Important distinction:** Metadata compatibility (`346/346` satisfied, `118/118` `HEAD` binary headers, `14/14` apt packages resolvable) does **NOT** prove a container build or R package load has succeeded. No installation or execution has occurred.

### 9.1 Structured Dependency Constraint & R `4.5.0` Compatibility Report

Evaluated offline via upgraded [scripts/query_ppm_provenance.py](../scripts/query_ppm_provenance.py) (separating deterministic `canonical_data` + `canonical_sha256` from volatile `retrieval_metadata`):

| Metric | Primary: `2026-01-29` | Sensitivity: `2026-07-28` |
| --- | --- | --- |
| Canonical SHA-256 (`canonical_data`) | `5ea09b73828edcaacdf15986068f624f66601b1d0eb476dcaf68dfb20fd2a887` | `2f7cf755808727d2296544f7e38cda646af493ea3962b59bec7138fee3180c1f` |
| Total non-base package closure | **`118`** (`58` compiled) | **`119`** (`58` compiled) |
| Constraints evaluated (`Depends`/`Imports`/`LinkingTo`) | **`346`** | **`345`** |
| Constraints satisfied | **`346`** (`100%`) | **`345`** (`100%`) |
| Version conflicts | **`0`** | **`0`** |
| Missing dependencies | **`0`** | **`0`** |
| R `4.5.0` incompatibilities | **`0`** | **`0`** |
| Platform restrictions (`OS_type` / OS hints) | **`0`** | **`0`** |
| Unresolved / conditional expressions | **`0`** | **`0`** |
| Unverified base/recommended constraints | **`1`** (`glmnet` → `Matrix (>= 1.0-6)`, `Depends`) | **`1`** (`glmnet` → `Matrix (>= 1.0-6)`, `Depends`) |

*Honesty note:* `Matrix (>= 1.0-6)` is NOT silently assumed satisfied; the exact bundled `Matrix` version inside `rocker/r-ver@sha256:ae8a036c...` must be verified during build via `packageVersion("Matrix")` (R 4.5.0 ships with `Matrix` 1.7-x, which must be confirmed from the actual image, not assumed from metadata).

### 9.2 Package-Level ARM64 Binary Availability (`HTTP HEAD` Metadata Only — Supersedes Section 4 Inference)

Section 4 observed that PPM's `PACKAGES` text index returned the identical source DCF digest (`04bcced21bd06028...`). Milestone 4D.6 ran **`HTTP HEAD`** requests (zero archive bytes downloaded) against:

`https://packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/<pkg>_<ver>.tar.gz`

with `User-Agent: R/4.5.0 R (4.5.0 aarch64-unknown-linux-gnu aarch64 linux-gnu)`:

- **`confirmed_binary`: `118 / 118`** (`HTTP 200`, `X-Package-Type: binary`, `X-Package-Binary-Tag: 4.5-noble-arm64`)
- **`confirmed_source_fallback`: `0`**
- **`unknown_unverified`: `0`**

*Note:* Binary availability is confirmed via server response headers from `Posit Package Manager v2026.12.0` **without downloading or installing any `.tar.gz` archive**.

### 9.3 Ubuntu Noble `20260129T000000Z` ARM64 `apt` Snapshot Completeness

All `4` suites × both components returned **`HTTP 200`** on `snapshot.ubuntu.com`:
- `noble`: `Release 200` (`main` `1,775,784` B gz, `universe` `19,026,623` B gz)
- `noble-updates`: `Release 200` (`main` `2,245,116` B gz, `universe` `1,913,626` B gz)
- `noble-backports`: `Release 200` (`main` `49,423` B gz, `universe` `34,653` B gz)
- `noble-security`: `Release 200` (`main` `1,889,536` B gz, `universe` `1,197,802` B gz)

| Package | Available Versions (`20260129T000000Z`, `arm64`) | Notes |
| --- | --- | --- |
| `build-essential` | `12.10ubuntu1` (noble/main) | Direct package |
| `gfortran` | `4:13.2.0-7ubuntu1` (noble/main) | Direct package |
| `libcurl4-openssl-dev` | `8.5.0-2ubuntu10` (noble/main), `8.5.0-2ubuntu10.6` (noble-updates/main), `8.5.0-2ubuntu10.6` (noble-security/main) | Direct package |
| `libfontconfig1-dev` | `2.15.0-1.1ubuntu2` (noble/main) | Direct package |
| `libfreetype6-dev` | Provided by `libfreetype-dev` `2.13.2+dfsg-1build3` (`noble/main`) | Virtual `Provides` alias — prefer `libfreetype-dev` |
| `libfribidi-dev` | `1.0.13-3build1` (noble/main) | Direct package |
| `libharfbuzz-dev` | `8.3.0-2build2` (noble/main) | Direct package |
| `libicu-dev` | `74.2-1ubuntu3` (noble/main), `74.2-1ubuntu3.1` (noble-updates/main) | Direct package |
| `libjpeg-dev` | `8c-2ubuntu11` (noble/main) | Direct package |
| `libpng-dev` | `1.6.43-5build1` (noble/main), `1.6.43-5ubuntu0.3` (noble-updates/main), `1.6.43-5ubuntu0.3` (noble-security/main) | Direct package |
| `libssl-dev` | `3.0.13-0ubuntu3` (noble/main), `3.0.13-0ubuntu3.7` (noble-updates/main), `3.0.13-0ubuntu3.7` (noble-security/main) | Direct package |
| `libtiff-dev` | `4.5.1+git230720-4ubuntu2` (noble/main), `4.5.1+git230720-4ubuntu2.4` (noble-updates/main), `4.5.1+git230720-4ubuntu2.4` (noble-security/main) | Direct package |
| `libxml2-dev` | `2.9.14+dfsg-1.3ubuntu3` (noble/main), `2.9.14+dfsg-1.3ubuntu3.7` (noble-updates/main), `2.9.14+dfsg-1.3ubuntu3.7` (noble-security/main) | Direct package |
| `pkg-config` | `1.8.1-2build1` (noble/main) | Direct package |

### 9.4 Proposed Deb822 Snapshot Configuration (NOT Applied — Superseded by Section 10.3)

*(Note: Section 10.3 replaces the direct `snapshot.ubuntu.com` URI form below with Ubuntu's official two-stanza Deb822 `Snapshot:` field form targeting `http://archive.ubuntu.com/ubuntu` and `http://security.ubuntu.com/ubuntu`.)*

```text
# Initial draft (superseded by Section 10.3 official Snapshot: Deb822 form)
Types: deb
URIs: https://snapshot.ubuntu.com/ubuntu/20260129T000000Z
Suites: noble noble-updates noble-backports noble-security
Components: main universe
Architectures: arm64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
```

### 9.5 Milestone 4D.6 Readiness Verdict

- **Dependency-compatible by metadata (`2026-01-29` vs R `4.5.0`):** **Yes** (`346/346` satisfied, `0` conflicts/missing/R-incompatibilities; `1` base/recommended constraint `Matrix >= 1.0-6` flagged for image-level check).
- **Binary-supported (`linux/arm64` via PPM `HEAD` headers):** **Yes (`118/118` `confirmed_binary`, `4.5-noble-arm64`)**.
- **OS-package-resolvable (`20260129T000000Z` Noble ARM64):** **Yes (`14/14` resolvable; use `libfreetype-dev` instead of virtual `libfreetype6-dev`)**.
- **Ready for a separately approved build (Milestone 4E):** **Technically yes — governance-blocked** until all 3 decisions in [CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md) are explicitly approved (`target_frozen = false`, `approved = false`, `approved_image_digest = null`).

---

## 10. Milestone 4D.7 — Reproducible ARM64 Platform Evidence Lock

Committed metadata-only tooling: [scripts/query_case_a_platform_provenance.py](../scripts/query_case_a_platform_provenance.py)  
Offline unit tests: [tests/test_case_a_platform_provenance.py](../tests/test_case_a_platform_provenance.py)

### 10.1 Four Separate Evidence Categories

| Category | Scope | Committed Evidence Artifact / Hash | Status |
| --- | --- | --- | --- |
| **1. Source metadata** | PPM `2026-01-29` `src/contrib/PACKAGES` DCF & hard closure (`Depends`, `Imports`, `LinkingTo`; `Suggests` excluded) | Raw SHA-256 `04bcced21bd060282ee67579548396a23c48cfabac5b71fa1e69c74e257b13ef` · `canonical_sha256` `5ea09b73828edcaacdf15986068f624f66601b1d0eb476dcaf68dfb20fd2a887` (`118` pkgs, `346/346` non-base constraints satisfied) | Verified from metadata |
| **2. Package binary availability** | Package-level `HTTP HEAD` ONLY (`0` archive bytes downloaded) against `/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/` | [case_a_ppm_arm64_binary_2026-01-29.json](evidence/case_a_ppm_arm64_binary_2026-01-29.json) · `canonical_sha256` **`7c2749de553f4ad25f0bcdc2ac899757396aed4ad9a180556c19b5755b83902c`** | Verified (`118/118` `confirmed_binary`, `4.5-noble-arm64`, `0` redirects) |
| **3. Ubuntu package availability** | `snapshot.ubuntu.com` `20260129T000000Z` `Release` + `Packages.gz` index metadata (`0` `.deb` bytes downloaded, `apt` not executed) | [case_a_ubuntu_arm64_apt_20260129T000000Z.json](evidence/case_a_ubuntu_arm64_apt_20260129T000000Z.json) · `canonical_sha256` **`aa6561897f949988a7dddf8103682135feba1b6ea39774500471c2c12489ff4a`** | Verified (`8/8` `Release` hashes matched, `13` direct + `1` virtual `Provides`, `0` missing/ambiguous) |
| **4. Actual environment installation** | Docker image build, `apt` install, R binary install, `packageVersion("Matrix")`, `sessionInfo()`, package loading | None (not built) | **NOT PERFORMED** (governance-blocked) |

### 10.2 PPM ARM64 Binary Verification (`HTTP HEAD` Lock)

- **Endpoint:** `https://packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/`
- **Committed canonical manifest:** [docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json](evidence/case_a_ppm_arm64_binary_2026-01-29.json) (`66` KB, zero volatile timestamps/headers)
- **Canonical manifest SHA-256:** `7c2749de553f4ad25f0bcdc2ac899757396aed4ad9a180556c19b5755b83902c`
- **Summary:** `confirmed_binary: 118` · `confirmed_source: 0` · `unknown: 0` · HTTP status set: `[200]` · `X-Package-Type`: `['binary']` · `X-Package-Binary-Tag`: `['4.5-noble-arm64']` · redirects: `0`
- **Classification strictness:** Any non-200 status (including `404`), network error, missing `X-Package-Type`, missing/malformed `X-Package-Binary-Tag`, or tag mismatch (wrong R minor, distro, or architecture) is classified strictly as `unknown` — never as source fallback.
- **Volatile retrieval log (outside Git):** `~/.scientist-bot/preflight/platform-4d7/ppm_full_2026-01-29.json` (`archive_bytes_downloaded: 0`).

### 10.3 Official Ubuntu Deb822 `Snapshot:` Configuration (NOT Applied)

APT's `Acquire::Snapshots::URI::Host` rules map both `archive.ubuntu.com` and `security.ubuntu.com` to `https://snapshot.ubuntu.com/ubuntu/20260129T000000Z`:

```text
Types: deb
URIs: http://archive.ubuntu.com/ubuntu
Suites: noble noble-updates noble-backports
Components: main universe
Architectures: arm64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
Snapshot: 20260129T000000Z

Types: deb
URIs: http://security.ubuntu.com/ubuntu
Suites: noble-security
Components: main universe
Architectures: arm64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
Snapshot: 20260129T000000Z
```

### 10.4 Ubuntu ARM64 `Release` & `Packages.gz` Metadata Hashes (`20260129T000000Z`)

- **Committed canonical manifest:** [docs/evidence/case_a_ubuntu_arm64_apt_20260129T000000Z.json](evidence/case_a_ubuntu_arm64_apt_20260129T000000Z.json) (`36` KB, zero volatile timestamps/headers)
- **Canonical manifest SHA-256:** `aa6561897f949988a7dddf8103682135feba1b6ea39774500471c2c12489ff4a`
- **Volatile retrieval log & raw indexes (outside Git):** `~/.scientist-bot/preflight/platform-4d7/apt_full_20260129T000000Z.json` and `~/.scientist-bot/preflight/platform-4d7/raw/` (`deb_bytes_downloaded: 0`, `apt_executed: false`).
- **Note on `Release` `Snapshots` field:** Historical `Release` headers did not declare `Snapshots:` (`None`), while `Origin: Ubuntu` was verified across all four suites.

| Suite | Canonical Source URI | `Release` Date (UTC) | `Release` Bytes | `Release` SHA-256 |
| --- | --- | --- | ---: | --- |
| `noble` | `http://archive.ubuntu.com/ubuntu` | `Thu, 25 Apr 2024 15:10:33 UTC` | `254,968` | `26758a13cecfaff9ff274d31ea9a4633674a999bd130c09f6ecd66a4b8071184` |
| `noble-updates` | `http://archive.ubuntu.com/ubuntu` | `Wed, 28 Jan 2026 21:57:14 UTC` | `125,243` | `194a4347614757330bfee3b539069a9bd7c448384c0652fa08f082dcfe5be1b4` |
| `noble-backports` | `http://archive.ubuntu.com/ubuntu` | `Wed, 28 Jan 2026 18:24:09 UTC` | `125,291` | `331f37f130ab332c0e5a47318f08b2f18a0158d8a6406f87bb6892ca31e78d0e` |
| `noble-security` | `http://security.ubuntu.com/ubuntu` | `Wed, 28 Jan 2026 21:55:49 UTC` | `125,245` | `b3f340d1ef817b317b464f795bddef638a6ee1565a65315f3ee0af63b9091652` |

| Suite / Component (`binary-arm64`) | `Packages.gz` Bytes | Stanzas | `Packages.gz` SHA-256 | Matches `Release` `SHA256`? |
| --- | ---: | ---: | --- | --- |
| `noble/main` | `1,775,784` | `5,977` | `86d8c27108110e8ebceb4b8548e2995c422cff642666b4ca0307be7358c68b21` | **Yes** |
| `noble/universe` | `19,026,623` | `63,665` | `b8408fe3d33d80c5f9b958ae19dc20f2a19ff65b0d1522e1e86d44316f552307` | **Yes** |
| `noble-updates/main` | `2,245,116` | `9,608` | `ddd84bfcd960699012d7138167f94672fffcdcd8ab68085cff2dc3df7f135d4e` | **Yes** |
| `noble-updates/universe` | `1,913,626` | `7,151` | `62da1e32b13eabb2d5c33bae11d2f90dc0c366d02db566288780eabe87601caf` | **Yes** |
| `noble-backports/main` | `49,423` | `175` | `6071dccdaac1c1ec7b3b68973c584d5c2c87702d479fe58e56e8d9d85cd7ad2e` | **Yes** |
| `noble-backports/universe` | `34,653` | `109` | `6ce86ada692cb779c4a92d2797d9e12ad892b40c4b23083d8d26756dab4f5ae3` | **Yes** |
| `noble-security/main` | `1,889,536` | `8,354` | `c405e2020ac4fda49dd7f3591efbae21b8ba6f79770a6d0bb91d0b2b28a285ac` | **Yes** |
| `noble-security/universe` | `1,197,802` | `4,405` | `e04dafeec44e84b446b39294c6c4137a17c2abbabfc049df99984b3d6cea5809` | **Yes** |

### 10.5 Resolved OS Packages (All `14 / 14` — Highest Version Selected per `dpkg` Rules)

| Requested Package | Resolution | Selected Package & Version | Suite / Component (`arm64`) | Notes |
| --- | --- | --- | --- | --- |
| `build-essential` | `direct` | `build-essential` `12.10ubuntu1` | `noble/main` | 1 candidate |
| `gfortran` | `direct` | `gfortran` `4:13.2.0-7ubuntu1` | `noble/main` | 1 candidate (epoch `4`) |
| `libcurl4-openssl-dev` | `direct` | `libcurl4-openssl-dev` `8.5.0-2ubuntu10.6` | `noble-security/main` | 3 candidates (`noble`, `updates`, `security`) |
| `libfontconfig1-dev` | `direct` | `libfontconfig1-dev` `2.15.0-1.1ubuntu2` | `noble/main` | 1 candidate |
| `libfreetype6-dev` | `virtual_provides` | `libfreetype-dev` `2.13.2+dfsg-1build3` | `noble/main` | `Provides: libfreetype6-dev (= 2.13.2+dfsg-1build3)` |
| `libfribidi-dev` | `direct` | `libfribidi-dev` `1.0.13-3build1` | `noble/main` | 1 candidate |
| `libharfbuzz-dev` | `direct` | `libharfbuzz-dev` `8.3.0-2build2` | `noble/main` | 1 candidate |
| `libicu-dev` | `direct` | `libicu-dev` `74.2-1ubuntu3.1` | `noble-updates/main` | 2 candidates (`noble`, `updates`) |
| `libjpeg-dev` | `direct` | `libjpeg-dev` `8c-2ubuntu11` | `noble/main` | 1 candidate |
| `libpng-dev` | `direct` | `libpng-dev` `1.6.43-5ubuntu0.3` | `noble-security/main` | 3 candidates (`noble`, `updates`, `security`) |
| `libssl-dev` | `direct` | `libssl-dev` `3.0.13-0ubuntu3.7` | `noble-security/main` | 3 candidates (`noble`, `updates`, `security`) |
| `libtiff-dev` | `direct` | `libtiff-dev` `4.5.1+git230720-4ubuntu2.4` | `noble-security/main` | 3 candidates (`noble`, `updates`, `security`) |
| `libxml2-dev` | `direct` | `libxml2-dev` `2.9.14+dfsg-1.3ubuntu3.7` | `noble-security/main` | 3 candidates (`noble`, `updates`, `security`) |
| `pkg-config` | `direct` | `pkg-config` `1.8.1-2build1` | `noble/main` | 1 candidate |

### 10.6 Unresolved Base/Recommended R Package Check

`glmnet` declares `Depends: Matrix (>= 1.0-6)`. Because bundled base/recommended package versions inside `rocker/r-ver@sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9` cannot be verified from CRAN metadata alone, this constraint remains explicitly **`unresolved_until_image_build`**. Required build-time check inside the approved image:

```r
packageVersion("Matrix")
```

### 10.7 Exact Reproduction Command

```bash
python scripts/query_case_a_platform_provenance.py \
  --raw-packages-file ~/.scientist-bot/preflight/ppm-4d5/raw/cran_2026-01-29_src_PACKAGES \
  --ppm-output ~/.scientist-bot/preflight/platform-4d7/ppm_full_2026-01-29.json \
  --ppm-canonical-output docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json \
  --apt-output ~/.scientist-bot/preflight/platform-4d7/apt_full_20260129T000000Z.json \
  --apt-canonical-output docs/evidence/case_a_ubuntu_arm64_apt_20260129T000000Z.json \
  --save-raw-dir ~/.scientist-bot/preflight/platform-4d7/raw
```

Governance remains unchanged: all 3 decisions in [CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md) remain **`pending`**, `target_frozen = false`, runtime `approved = false`, and `approved_image_digest = null`.

---

## 11. Milestone 4D.8 — Final Build Preparation, Image Identity & Approval Gate Separation

> **STATUS: DESIGN AND PREPARATION ONLY — UNBUILT, UNAPPROVED, NOT EXECUTED, TARGET NOT FROZEN**

### 11.1 Base Image Identity vs. Final Runtime Image Identity

| Field | Value / State | Role |
| --- | --- | --- |
| `base_image_reference` | `rocker/r-ver:4.5.0` | Upstream Docker Hub reference |
| `base_image_digest` | `sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9` | Pinned in `Dockerfile` `FROM` (`linux/arm64` child manifest) |
| `runtime_image_reference` | `scientist-bot/case-a-r:4.5.0-20260129` | Human-readable local tag only (NOT used for execution) |
| `runtime_image_identity` | **`null`** *(assigned only after authorized build)* | Final local content-addressed `sha256:<64-hex>` image ID |
| `runtime_build_manifest_sha256` | `27867fec104f70e354606984c5cce6f634689e202a877f3c1aa624f47f630c94` | Canonical SHA-256 of [build_authorization_manifest.json](../docker/case_a/build_authorization_manifest.json) |
| `approved_image_digest` | **`null`** *(must bind `runtime_image_identity`, NEVER `base_image_digest`)* | Execution image identity verified by `DockerIsolatedBackend` |

- `DockerExecutionPolicy` accepts either `<repo>@sha256:<64-hex>` (registry digest) or `sha256:<64-hex>` (local content-addressed Docker image ID — no paid or public registry push required), and continues rejecting mutable tags, short IDs, and malformed hashes.
- `ScientificApprovalPacket.validate_execution_readiness()` explicitly rejects reusing `base_image_digest` inside `approved_image_digest`.

### 11.2 Deadlock-Free Authorization Separation

1. **Stage 1 — Build Authorization (`pending`):** [build_authorization_manifest.json](../docker/case_a/build_authorization_manifest.json) + [build_authorization_record.json](../docker/case_a/build_authorization_record.json). Covers **only** building the local image with pinned Rocker base, Ubuntu `20260129T000000Z`, PPM `2026-01-29`, and `Dockerfile` SHA-256 `fb0d77b9f32c4e9af7191a5ce2aa585963ed8308dfa2ad82e2e6651f14c2c5b0`. Hard `Literal[False]` locks forbid research execution, runtime network access, GPU/AxonOS usage, and paid services.
2. **Stage 2 — Authorized Build & `RuntimeBuildRecord` (NOT YET PERFORMED):** Builds local image, verifies `packageVersion("Matrix") >= 1.0-6`, loads all 10 direct packages under non-root `--read-only`, writes `/opt/scientist-bot/sessionInfo.txt` and `installed_packages.csv`, and records the resulting final `sha256:<64-hex>` `runtime_image_identity`.
3. **Stage 3 — Research Execution Authorization (`pending`):** All three decisions in [CASE_A_APPROVAL_PACKET.md](CASE_A_APPROVAL_PACKET.md) bind the final `runtime_image_identity`, `ExecutionManifest`, derived wrapper SHA-256, and dataset SHA-256 before any container run.

### 11.3 Finalized Dataset Contract

- **Canonical UCI source:** DOI `10.24432/C5DW2B` (`wdbc.data`, SHA-256 `d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a`).
- **Preferred execution dataset:** Pinned author `data.csv` at commit `788f6280c2bc823d55885b0044ba18a564e24ef1` (SHA-256 `1425d9affa78ba8e53afc81d0ef8a19069ee10c4b21fe89b3cf514071b12ee33`). Raw data stays outside Git.
- **Structured comparison evidence:** [case_a_dataset_comparison_uci_vs_author.json](evidence/case_a_dataset_comparison_uci_vs_author.json) (SHA-256 **`2130fcbcc864a6992bf2ea446a95adef64a3abd19e02ec0ada507bf43a49bdd6`**) — `569` rows × `32` comparable columns, `0` row mismatches, `0` cell mismatches, `max_abs_numeric_diff = 0.0`, `identical_substantive_data = true`; documents header presence difference and empty trailing column `['<empty_col_32>']`.

### 11.4 Derived R Wrapper & Independent Evaluator Contract (UNAPPROVED — NOT EXECUTED)

- **Derived wrapper proposal:** [docker/case_a/R Script_derived_wrapper.R](../docker/case_a/R%20Script_derived_wrapper.R) (SHA-256 **`5fc788efd40f01cfa0edbaee19cd9f900a11c2790f11f402b33f010de41f5cb9`**; original `R Script.R` SHA-256 `2eabc8510fad73825caef2ea124e51b7ebc671ac7b8405407ac352f2189679f9` preserved unchanged).
- **Minimal changes only:** disables `install.packages()` (fails loudly on missing packages), sets `DATA_PATH <- "/input/data/data.csv"`, sets `OUT_RESULTS <- "/artifacts/results"`, preserves `obs_ids` aligned via `rsample::complement(split_obj)` (`stopifnot(identical(test_dat$y, y[test_idx]))`), and writes:
  - `/artifacts/results/tables/test_labels.csv` — exact columns: `id`, `y_true`
  - `/artifacts/results/tables/test_predictions_enet.csv` — exact columns: `id`, `p_pred`
  - Supplemental wide CSV (does NOT replace the two evaluator files): `/artifacts/results/tables/test_predictions_all_models.csv`
- **Evaluator interface (`evaluate_brier_predictions`):** `id_column="id"`, `label_column="y_true"`, `prob_column="p_pred"`.
- **Methodology intentionally untouched:** test-set Youden leakage, missing shared stratified `foldid`, `>=` stability threshold, and `set.seed(42)` remain identical to original `R Script.R`.

### 11.5 Metric Evidence Distinction & Unbuilt Dockerfile Honesty

- **Metric evidence:** PLOS PDF text-layer extraction supports the Brier equation (`page:9:el:306`), Table 1 reports Elastic-Net Brier `0.012` (`page:10:el:338`), `R Script.R:L148` uses `mean((p_hat - y_true)^2)`, and PMC copy (`PMC13412056`, Section 4.4.1, Eq. 12, p. 9) corroborates the formula. **Visual PDF screenshot confirmation remains unavailable / pending.**
- **Dockerfile (`docker/case_a/Dockerfile`, SHA-256 `fb0d77b9f32c4e9af7191a5ce2aa585963ed8308dfa2ad82e2e6651f14c2c5b0`):** Unbuilt proposal. Copies NO author script, NO dataset, and NO credentials into the image; uses official two-stanza Deb822 `Snapshot: 20260129T000000Z`, `libfreetype-dev`, `libtiff-dev`, PPM `2026-01-29` `noble-aarch64/4.5`, world-readable `/usr/local/lib/R/site-library`, and unprivileged `USER 65534:65534`. Metadata verification does **not** prove package installation or loading succeeds.

---

## 12. Milestone 4D.9 — Build Authorization Gate Hardening, Build Context & Network Honesty

> **STATUS: DESIGN, VALIDATION & PREPARATION ONLY — NO BUILD, NO INSTALL, ALL APPROVALS `pending`**

### 12.1 Fixed Manifest Status Bypass & Byte-Level Preflight

- `BuildAuthorizationRecord.validate_build_readiness()` now strictly rejects any `BuildAuthorizationManifest` whose `status != "ready_for_build_approval"` (including `proposal_unbuilt`).
- New [build_preflight.py](../src/scientist_bot/core/build_preflight.py) recomputes SHA-256 directly from actual repository bytes before authorizing a build (never trusting manifest-stored hashes alone), checking symlink-free containment inside `repo_root` for:
  - `docker/case_a/Dockerfile` (updated SHA-256: **`1806ef599459107dbd24ccd596f204e621444bac31debcd3f49a447e447b8465`** — adds `Priority` column to `installed_packages.csv`).
  - Optional build script (when declared).
  - `docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json` (canonical SHA-256 + embedded `source_canonical_sha256` cross-check; file SHA-256 **`57d0b785175fa156e8bcae8f67ec89560294c5b2909287294905ef057207110d`**).
  - `docs/evidence/case_a_ubuntu_arm64_apt_20260129T000000Z.json` (canonical SHA-256 check).
  - `.dockerignore` (SHA-256 **`93e3839bdb50ac604e74ba443e9d76e1bcbd3493db623efbd83ea7290fe39dfe`**) + exact `docker_build_context_files`.
- Updated `build_authorization_manifest.json` SHA-256: **`c21fdde3daba9ca95af769479021559684c744de4392d57712f26a48155a78d9`** (`status: "proposal_unbuilt"`). `build_authorization_record.json` remains **`pending`**.

### 12.2 Default-Deny Docker Build Context

Repo-root [.dockerignore](../.dockerignore) enforces strict default-deny (`*`), allowlisting **only**:
1. `docker/case_a/Dockerfile` (`1806ef599459...`)
2. `docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json` (`57d0b785175f...`)

`.git`, `src/`, `tests/`, local datasets (`data.csv`, `wdbc.data`), temporary files, and credentials are never sent to the Docker daemon.

### 12.3 Honest Build Network Enforcement Assessment

- **`permitted_build_network_sources` in JSON is a declaration only, NOT network enforcement** (`network_enforcement_mode: "declaration_only_not_enforced"`).
- Default `docker build` has unrestricted outbound internet access during `RUN` instructions.
- **Recommended zero-cost enforcement option (prefetch-and-offline-build):**
  1. On the host, prefetch and hash-verify ONLY the pinned `rocker/r-ver@sha256:ae8a036c...` base layers, required `.deb` files from `snapshot.ubuntu.com` `20260129T000000Z` (verified against `Packages.gz` `SHA256`), and the 118 binary `.tar.gz` files from `packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/`.
  2. Supply that verified local cache into `docker build --network=none` so build `RUN` steps perform zero outbound connections.
- **Remaining limitations:** On macOS, Docker Desktop executes inside a LinuxKit VM with shared host networking. Host-side prefetch still relies on TLS and repository metadata integrity, and `--network=none` build behavior must be verified during an authorized build milestone (not tested here).

### 12.4 Post-Build `RuntimeBuildRecord` & 118-Package Closure Comparator

- `RuntimeBuildRecord.validate_against_build()` links the post-build record to the approved manifest, approved build record, `base_image_digest`, `runtime_image_reference`, distinct `runtime_image_identity`, verified `Matrix >= 1.0-6`, `session_info_sha256`, `installed_packages_sha256`, all 10 `direct_packages_loaded`, `installed_closure_verified=True`, `installed_closure_report_sha256`, and `package_comparison_summary`.
- `compare_installed_packages_to_manifest()` deterministically compares `installed_packages.csv` against all 118 expected packages in `case_a_ppm_arm64_binary_2026-01-29.json`, reporting exact matches, missing packages, version mismatches, unexpected packages, and base/recommended R packages separately. No `RuntimeBuildRecord` has been created yet.

---

## 13. Milestone 4D.10 — Persisted Artifact Binding, Closure Strictness & PPM Reconciliation

- **Persisted approval binding:** `verify_build_authorization_preflight()` now **always** loads `docker/case_a/build_authorization_manifest.json` and `docker/case_a/build_authorization_record.json` strictly from disk (rejecting symlinks, traversal, invalid UTF-8/JSON, and schema errors) and compares any supplied in-memory objects canonically against the persisted files. In-memory `model_copy()` overrides cannot bypass `proposal_unbuilt` or `pending` on disk.
- **Strict 118-package closure verification:** `RuntimeBuildRecord.validate_against_build()` now enforces exact integer checks for `expected_total == 118`, `exact_matches == 118`, `missing == 0`, `version_mismatches == 0`, and **`unexpected == 0`** (rejecting `roguepkg` or boolean values). `verify_runtime_build_evidence()` recomputes SHA-256 directly from actual `installed_packages.csv` and closure-report bytes and verifies canonical equality with the recomputed comparison.
- **Reconciled PPM installation strategy (resolves Section 4 vs. Sections 9.2/10.2):**
  - Effective URL: `https://packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5` (with Linux `HTTPUserAgent`).
  - Mechanism: R on Linux calls `install.packages(..., type = "source")` against `/src/contrib/<pkg>_<ver>.tar.gz`; PPM dynamically routes requests to `4.5-noble-arm64` binaries (`118/118` `HTTP HEAD` headers matched `X-Package-Type: binary` / `X-Package-Binary-Tag: 4.5-noble-arm64`).
  - Remaining uncertainty: `PACKAGES` DCF serves source metadata without `Built:`, and **zero `.tar.gz` archive bodies** have been downloaded or extracted yet. Therefore, `Dockerfile` retains `build-essential`, `gfortran`, `pkg-config`, and all 14 `-dev` OS libraries so any package that falls back to source compilation can build cleanly.
- **Single guarded build entrypoint:** [scripts/build_case_a_runtime.py](../scripts/build_case_a_runtime.py) loads persisted authorization files, runs `verify_build_authorization_preflight()`, stages an immutable read-only (`0o400`) copy of `.dockerignore` and declared build-context files, re-verifies staged hashes immediately before invoking Docker, fails closed (exit `2`, Docker never invoked) on any error, defaults to dry-run check-only mode, requires explicit `--execute-build`, and requires `--acknowledge-unrestricted-build-network` when `network_enforcement_mode == "declaration_only_not_enforced"` (acknowledging unrestricted outbound build networking — no isolation).
- **Post-build PPM binding & immutable 118-package closure (M4D.11):** `verify_runtime_build_evidence()` requires `manifest.ppm_binary_manifest_path` inside `repo_root` with zero symlink components, verifies both raw file SHA-256 against `manifest.docker_build_context_files` and canonical JSON SHA-256 against `manifest.ppm_binary_manifest_sha256`, and enforces immutable `CASE_A_EXPECTED_CLOSURE_COUNT = 118` (no caller override).
