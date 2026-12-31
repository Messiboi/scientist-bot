# Domain Integration Roadmap

Scientist Bot is designed to grow into a cross-disciplinary research operating
system **without** bloating the core package or falsely claiming support for
disciplines that have not yet been implemented and verified.

## Core Design Rule

Each discipline is delivered as an **optional, isolated `DomainWorkflowPack`**
registered through `scientist_bot.workflows.base.WorkflowRegistry`. No
domain-specific heavy library is added to core `pyproject.toml` dependencies.

## Disciplines (Current Honesty Status)

| Discipline | Implemented Today | Future Optional Pack Target |
| --- | --- | --- |
| General Reproducibility Core | **Yes** (contracts, SHA-256, state machine, approval, evaluator, PDF parser) | RO-Crate export, Docker/Apptainer backends |
| Mathematics & Statistics | Synthetic OLS calibration demo only | SciPy/statsmodels, R, Julia verification packs |
| Computer Science & AI | None yet (schema & backend design only) | PyTorch, JAX, scikit-learn, PaperQA2 |
| Biology & Bioinformatics | None yet | Biopython, Bioconductor, Scanpy, QIIME 2, Nextflow/Snakemake |
| Medicine & Biomedical Science | None yet | Europe PMC/PubMed OA retrieval, strict dataset/privacy audits |
| Neuroscience | None yet | MNE-Python, BIDS metadata validation |
| Chemistry | None yet | RDKit, OpenMM, GROMACS |
| Physics | None yet | SciPy/JAX numerical simulation packs |
| Astronomy & Astrophysics | None yet | Astropy, FITS validation, CASA (subject to licence review) |
| Materials Science | None yet | LAMMPS (isolated container adapter) |
| Civil, Mechanical & Electrical Engineering | None yet | OpenFOAM (isolated container adapter) |
| Environmental & Climate Science | None yet | NetCDF/xarray reproducible analysis packs |

## Rollout Strategy

1. **Universal core first:** Paper Intelligence → Repo Intelligence →
   Knowledge Graph → Containerized Execution → Objective Benchmark.
2. **Prove with two contrasting real research cases** before broadening to many
   disciplines (see [docs/RESEARCH_CASES.md](docs/RESEARCH_CASES.md)).
3. **Add one isolated domain pack at a time**, each with:
   - A validated `ToolCapabilityManifest`.
   - Zero-cost & licence clearance.
   - An independent deterministic evaluator.
   - At least one reproducible test fixture.
