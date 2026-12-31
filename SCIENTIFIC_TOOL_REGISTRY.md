# Scientific Tool Registry

This register documents candidate scientific tools evaluated under Scientist Bot's
[Zero-Cost Policy](ZERO_COST_POLICY.md) and [Integration Policy](docs/INTEGRATION_POLICY.md).
**Only tools explicitly marked `implemented` or `optional_adapter` exist in code
today.** All other rows are planned or deferred evaluations — they are NOT
installed.

## Document Intelligence & Static Parsers

| Tool | License | Cost / Access | Status | Notes |
| --- | --- | --- | --- | --- |
| **Local Ollama (`OllamaModelProvider`)** | MIT (Ollama) | Free, local loopback only, no API/KYC | **optional_adapter** (no auto-pull) | Uses stdlib `urllib.request`; checks `/api/tags`, never calls `/api/pull`; untrusted output validated via Pydantic. |
| **OpenDataLoader PDF** (`2.7.0`) | Apache-2.0 | Free, offline, no API/KYC | **optional_adapter** (`approved_for_use`) | Implemented via `OpenDataLoaderPaperParser`; zero Python deps; Java 11+ enforced; local mode only (`hybrid=None`). |
| **Scientist Bot R Static Analyzer** (`0.1.0`) | Apache-2.0 | Free, offline, zero deps | **implemented** (`approved_for_use`) | Pure-Python lexical/structural subset (`r_lexical_static_v1`), NOT full R grammar equivalence. Never executes `Rscript`/`source()`/`eval()`/`install.packages()`. |
| **Scientist Bot CSV Dataset Auditor** (`0.1.0`) | Apache-2.0 | Free, offline, zero deps | **implemented** (`approved_for_use`) | Stdlib CSV auditor & cell-by-cell comparator; detects trailing empty columns, duplicates, missingness, hash mismatch, and keeps data/code/API licenses separate. |
| **PyYAML** (`>=6.0,<7`) | MIT | Free, offline, no API/KYC | **optional_adapter** (`yaml` extra) | Strictly `yaml.safe_load` only; zero transitive deps; missing dep reports cleanly. |
| **Git (system CLI)** | GPL-2.0 (external binary) | Free local CLI | **implemented** (external invocation) | Called via `subprocess.run(..., shell=False)` with hooks/filters/LFS/symlinks disabled; never linked into core. |
| **Docling** (`2.159.2`) | MIT | Free, offline, no API/KYC | evaluated_deferred | Strong secondary parser for DOCX/HTML/complex layouts; heavy ML extras for OCR. |
| **GROBID** | Apache-2.0 | Free, self-hosted JVM/Docker | planned | Optional bibliography/TEI XML metadata server. |
| **PaperQA2** (`paper-qa`) | Apache-2.0 | Free library (LLM/embedding needed) | planned | Heavy deps (`litellm`, `tantivy`); defer until local model adapter exists. |

## Literature & Scientific Data (Anonymous/Public API Priority)

| Tool / Source | License / Terms | Cost / Access | Status | Notes |
| --- | --- | --- | --- | --- |
| **OpenAlex** | CC0-1.0 | Free public API, no KYC | planned | Primary scholarly catalog; respect rate limits / polite pool. |
| **Crossref REST API** | MIT / public metadata | Free public pool, no KYC | planned | DOI resolution and citation verification. |
| **Europe PMC** | CC0-1.0 (individual paper licenses vary) | Free public API, no KYC | planned | OA biomedical search + full-text XML; verify article license. |
| **PubMed / NCBI E-utilities** | Public domain (US gov) | Free public API (optional free key raises limit) | planned | Respect 3 req/s anonymous limit; no KYC. |
| **arXiv API** | CC0 metadata (preprint licenses vary) | Free public API, no KYC | planned | Obey ≥3s spacing between requests. |
| **Semantic Scholar** | API terms vary | Free unauthenticated tier rate-limited | planned (conditional) | Include only while free anonymous access works without mandatory paid plans. |

## Workflow Execution

| Tool | License | Cost / Access | Status | Notes |
| --- | --- | --- | --- | --- |
| **Nextflow** | Apache-2.0 | Free, local/HPC, requires Java | planned | Strong fit for bioinformatics & reproducible DAG pipelines. |
| **Snakemake** | MIT | Free, Python-native | planned | Lightweight DAG workflow runner for Python/R/shell science. |
| **CWL (Common Workflow Language)** | Apache-2.0 | Free open standard | planned | Portable workflow specification for cross-engine execution. |
| **WDL** | BSD-3-Clause | Free open standard | planned | Optional genomics workflow interchange. |
| **Papermill** | BSD-3-Clause | Free, Python | planned | Parameterized notebook execution for `.ipynb` papers. |
| **Jupyter** | BSD-3-Clause | Free, local | planned | Interactive analysis / notebook inspection. |

## Reproducibility & Experiment Tracking

| Tool | License | Cost / Access | Status | Notes |
| --- | --- | --- | --- | --- |
| **RO-Crate / Workflow Run RO-Crate** | Apache-2.0 / spec | Free open standard | planned | Primary packaging/export target for `provenance.json`. |
| **ReproZip** | BSD-3-Clause | Free, Linux-focused | evaluated_deferred | OS syscall tracing; platform-specific (Linux). |
| **MLflow** | Apache-2.0 | Free self-hosted | planned (optional) | Optional experiment tracking sink; avoid heavy server in core. |
| **DVC** | Apache-2.0 | Free CLI, local remote | planned (optional) | Useful for large dataset hashing/versioning. |
| **Aim** | Apache-2.0 | Free, heavy native deps (`aimrocks`) | rejected for core | Deferred optional sink only; too heavy for core. |

## Execution Backends

| Backend | License | Cost / Access | Status | Notes |
| --- | --- | --- | --- | --- |
| **LocalControlledBackend** | Apache-2.0 | Free, local CPU | **implemented** | Scrubbed env, `shell=False`, timeout, approval gate. |
| **Docker** | Apache-2.0 (engine) | Free local runtime | planned | Installed locally (`29.8.2`) — backend not yet wired; no containers started in 4C. |
| **Apptainer** | BSD-3-Clause | Free rootless HPC containers | planned | Preferred container target on Linux HPC clusters. |
| **Slurm adapter** | GPL-2.0 (Slurm binary external) | Free scheduler interface | planned | Submit approved jobs on existing cluster allocations. |
| **AxonOS NVIDIA GPU** | Existing credits | Explicit human approval only | stubbed (`NotImplementedError`) | Never launches GPU sessions automatically. |

## Domain-Specific Scientific Ecosystems (Optional Packs Only)

| Domain | Candidate Tools | License Summary | Status |
| --- | --- | --- | --- |
| Biology & Bioinformatics | Biopython, Bioconductor, Scanpy, QIIME 2 | BSD-3 / Artistic-2.0 / BSD-3 / BSD-3 | planned (isolated packs) |
| Neuroscience | MNE-Python, open electrophysiology libraries | BSD-3-Clause | planned (isolated packs) |
| Astronomy & Astrophysics | Astropy, CASA | BSD-3-Clause / GPL-3.0 (check distribution) | planned (verify CASA distribution terms) |
| Chemistry | RDKit, OpenMM, GROMACS | BSD-3 / MIT+LGPL / LGPL-2.1 | planned (isolated packs) |
| Materials Science | LAMMPS | GPL-2.0 | planned (external binary / container) |
| Engineering | OpenFOAM | GPL-3.0 | planned (external binary / container) |
| Machine Learning | PyTorch, JAX, TensorFlow, scikit-learn | BSD-3 / Apache-2.0 / Apache-2.0 / BSD-3 | planned (isolated packs) |
| Statistics & Computation | R, Julia, SciPy/NumPy | GPL-2/3 / MIT / BSD-3 | planned (isolated packs) |

> **Verification note:** Exact licenses and current version compatibility of
> un-implemented domain tools must be re-verified immediately before adding any
> adapter, per [docs/INTEGRATION_POLICY.md](docs/INTEGRATION_POLICY.md).
