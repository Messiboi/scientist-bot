# Open-Source Reuse Register

All candidate upstream projects were inspected directly via the GitHub API on
**2026-12-31**. Decisions prioritize legal compatibility with Apache-2.0,
minimal core dependencies, platform portability (macOS/Linux without ROCm or
proprietary SDK lock-in), and auditable provenance.

## Summary Table

| Repository | Inspected Commit SHA | License | Last Pushed | Stars | Language | Decision (v0.1) |
| --- | --- | --- | --- | ---: | --- | --- |
| `AMD-AGI/Repo2Reproduce` | `6b767860b6fec56398142dea9458b6548294b2c8` | Apache-2.0 | 2026-12-04 | 0 | Python | **Adapt selected schemas & validator patterns** |
| `Future-House/paper-qa` | `c692d0dfeac4a0296599f7fe21a253a58b7ac12a` | Apache-2.0 | 2026-12-14 | 9,853 | Python | **Defer as optional `LiteratureRetriever` adapter** |
| `opendataloader-project/opendataloader-pdf` | `8c7310ba3260d3f0368dfb4f08d69777be89bebf` | Apache-2.0 | 2026-12-29 | 30,820 | Java / Python | **Integrated as optional `pdf-opendataloader` extra (`2.7.0`)** |
| `docling-project/docling` | `25fe923b904398e12c1d7f50814c24fde4244c30` | MIT | 2026-12-31 | 72,618 | Python | **Defer as optional secondary/hybrid `PaperParser`** |
| `grobidOrg/grobid` | `66274b0e2d566cf3941e42ad82450267b51c2ceb` | Apache-2.0 | 2026-12-30 | 5,293 | Java | **Defer as optional external metadata/TEI service** |
| `nteract/papermill` | `e4e4ddd362037309c53ab5230541759707779687` | BSD-3-Clause | 2026-10-05 | 6,508 | Python | **Defer as optional notebook execution backend** |
| `aimhubio/aim` | `6e098e38065364c76b2bb7c028f266e53b647642` | Apache-2.0 | 2026-11-07 | 6,314 | Python | **Reject for core; defer optional tracker sink** |
| `kernel-14/ReproAgent` | `b898ba21897b08f4c97fd95320c5cbd30b0b3372` | MIT | 2026-11-30 | 6 | Python | **Conceptual reference only; no code vendored** |

## Detailed Assessments

### 1. `AMD-AGI/Repo2Reproduce`
- **Inspected files:** `pyproject.toml`, `NOTICE`, `THIRD_PARTY_NOTICES.md`,
  `repo2reproduce/schemas.py`, `repo2reproduce/validators.py`,
  `repo2reproduce/provider.py`.
- **Key dependencies upstream:** `claude-agent-sdk>=0.2.166`,
  `opendataloader-pdf>=2.4.0`, `GitPython>=3.1`, `httpx>=0.27`, `pydantic>=2.7`,
  `python-dotenv>=1.0`.
- **Platform compatibility:** Python 3.10–3.13, but full app expects Claude
  Code CLI, Docker, and AMD ROCm/HIPIFY for GPU porting.
- **Reused/adapted:** Core scientific contract design from `schemas.py` and
  deterministic hash-chain/consistency checks from `validators.py` (see
  `THIRD_PARTY_NOTICES.md` for exact file mapping and modifications).
- **Rejected:** `claude-agent-sdk`, `provider.py`, `porting/*` (ROCm-specific),
  `templates/docker-wrapper`, and `templates/enforce_bash.py`.

### 2. `Future-House/paper-qa`
- **Inspected files:** `pyproject.toml`.
- **Key dependencies upstream:** `litellm`, `fhaviary`, `fhlmi`, `tantivy`,
  `tiktoken`, `pybtex`, `paper-qa-pypdf`, `pydantic>=2.10.1`. Requires Python
  `>=3.11,<3.15`.
- **Decision:** Integrate later as an optional extra behind
  `scientist_bot.adapters.literature.LiteratureRetriever`. Too heavy for v0.1
  zero-API-key core.

### 3. `opendataloader-project/opendataloader-pdf`
- **Inspected files:** `README.md`, `python/opendataloader-pdf/pyproject.toml`.
- **Key dependencies upstream:** Python wrapper has `dependencies = []`
  (requires Java 11+ and Python `>=3.11`). Optional `hybrid` extra pulls
  `docling`, `fastapi`, `uvicorn`.
- **Decision:** Strongest candidate for Milestone 2 local PDF parsing behind
  `PaperParser` because it produces deterministic Markdown and JSON with
  bounding boxes for verifiable evidence locators without PyTorch in local mode.

### 4. `docling-project/docling`
- **Inspected files:** `pyproject.toml` (`docling-slim` v2.159.2).
- **Key dependencies upstream:** Minimal `docling-slim` uses `pydantic`,
  `docling-core`, `requests`, `filetype`, `pluggy`, `tqdm`, `langcodes`; full
  layout/OCR modes add `numpy`, `scipy`, `pillow`, `torch`, etc.
- **Decision:** Defer as an optional secondary/hybrid `PaperParser` extra for
  complex layouts or DOCX/HTML supplementary materials.

### 5. `grobidOrg/grobid`
- **Inspected files:** repo metadata and latest commit info (note: root
  `README.md` returned 404 via API).
- **Platform requirements:** Java/ML service typically deployed via Docker or
  JVM server.
- **Decision:** Defer as an optional external HTTP adapter for structured
  bibliographic metadata and TEI XML extraction.

### 6. `nteract/papermill`
- **Inspected files:** `pyproject.toml`.
- **Key dependencies upstream:** `nbclient`, `nbformat`, `click`, `pyyaml`,
  `requests`, `tenacity`, `tqdm`. Requires Python `>=3.10`.
- **Decision:** Defer as an optional notebook-execution backend for research
  repositories that ship executable `.ipynb` experiments.

### 7. `aimhubio/aim`
- **Inspected files:** `setup.py`.
- **Key dependencies upstream:** `Cython==3.0.10`, `aimrocks==0.5.*` (RocksDB
  bindings), `aim-ui`, `fastapi`, `alembic`, `numpy`, `psutil`,
  `RestrictedPython`.
- **Decision:** Reject for core v0.1 due to heavy native build/runtime
  dependencies and compatibility overhead. Scientist Bot's immutable JSON +
  SHA-256 run store is simpler and easier to audit. Optionally export metrics to
  Aim later if users request a visual dashboard.

### 8. `kernel-14/ReproAgent`
- **Inspected files:** `LICENSE`, `requirements.txt`,
  `reproagent/pipeline/utils/file_provenance.py`,
  `reproagent/pipeline/utils/evidence_contracts.py`.
- **Key dependencies upstream:** `langchain`, `langchain-core`,
  `langchain-openai`, `langgraph`, `openai`, `pydantic>=2`, `requests`.
- **Decision:** Conceptual reference only (MIT license verified). Reject its
  mandatory LangChain/LangGraph/OpenAI dependencies and do not vendor code in
  v0.1.

### 9. `PyYAML` (Optional Milestone 3 Safe Config Parser)
- **License:** MIT
- **Dependencies:** Zero required runtime dependencies.
- **Decision:** Optional extra (`yaml = ["PyYAML>=6.0,<7"]`) invoked strictly via
  `yaml.safe_load`; never mandatory for core installs.

### 10. System `git` Executable (External CLI)
- **License:** GPL-2.0 (invoked as external subprocess, never linked or redistributed).
- **Decision:** Preferred over `GitPython` to avoid adding an extra dependency
  and to retain explicit control over `-c` safety flags, `--filter=blob:none`,
  `--no-checkout`, `core.hooksPath=/dev/null`, and `shell=False`.
