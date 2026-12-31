# Third-Party Notices

Code authored for Scientist Bot is licensed under the Apache License, Version 2.0
(see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE)).

Third-party code, libraries, papers, repositories, datasets, and model artifacts
remain governed by their respective licenses and terms. Nothing in this
repository's Apache-2.0 license relicenses those materials.

## 1. Third-party code adapted in this repository

### AMD-AGI/Repo2Reproduce

- **Upstream repository:** [AMD-AGI/Repo2Reproduce](https://github.com/AMD-AGI/Repo2Reproduce)
- **Inspected commit SHA:** `6b767860b6fec56398142dea9458b6548294b2c8`
- **Copyright:** Copyright 2026 Advanced Micro Devices, Inc.
- **License:** Apache License, Version 2.0
- **Source files adapted from:**
  - `repo2reproduce/schemas.py`
  - `repo2reproduce/validators.py`
- **Destination files in Scientist Bot:**
  - `src/scientist_bot/schemas/common.py`
  - `src/scientist_bot/schemas/evidence.py`
  - `src/scientist_bot/schemas/audit.py`
  - `src/scientist_bot/schemas/execution.py`
  - `src/scientist_bot/schemas/report.py`
  - `src/scientist_bot/verification/validators.py`
- **Modifications:**
  - Removed `claude-agent-sdk`, Claude CLI wiring (`provider.py`), AMD ROCm/HIPIFY
    porting code (`porting/*`), and mandatory Docker container path assumptions.
  - Added strict path validation (Windows drive/backslash rejection, symlink escape
    protection), `DatasetLicenseAudit`, `ApprovalRecord`, `ProvenanceLedger`,
    `IndependentEvaluation`, and explicit `is_synthetic` labeling.
  - Refactored validation to return structured `ValidationReport` objects.
- **Not reused:** `claude-agent-sdk` dependency, `repo2reproduce/provider.py`,
  `repo2reproduce/porting/*`, `repo2reproduce/templates/docker-wrapper`,
  `repo2reproduce/templates/enforce_bash.py`.

## 2. Direct Python runtime and development dependencies

These packages are installed separately by pip and are not redistributed in this
repository:

| Package | Constraint | Role | License |
| --- | --- | --- | --- |
| [Pydantic](https://github.com/pydantic/pydantic) | `>=2.7,<3` | Runtime typed contracts & validation | MIT |
| [pytest](https://github.com/pytest-dev/pytest) | `>=8.0,<9` | Development test runner | MIT |
| [Ruff](https://github.com/astral-sh/ruff) | `>=0.6,<1` | Development linter & formatter | MIT |
| [Hatchling](https://github.com/pypa/hatchling) | `>=1.25,<2` | Build backend | MIT |
| [OpenDataLoader PDF](https://github.com/opendataloader-project/opendataloader-pdf) | `>=2.4,<3` (optional extra `pdf-opendataloader`) | Local offline PDF parsing (`hybrid=None`; requires Java 11+) | Apache-2.0 (v2.0+) |
| [PyYAML](https://github.com/yaml/pyyaml) | `>=6.0,<7` (optional extra `yaml`) | Safe YAML parsing (`yaml.safe_load` only) | MIT |

OpenDataLoader PDF is Copyright 2025-2026 Hancom, Inc. (Apache License 2.0 for
versions 2.0+). Its local Java CLI runs strictly offline in Scientist Bot with
zero required Python dependencies and no telemetry. Its optional `hybrid` extra
is NOT installed or enabled.

## 3. Audited upstream projects NOT vendored or installed in v0.1

See [`docs/OPEN_SOURCE_REUSE_REGISTER.md`](docs/OPEN_SOURCE_REUSE_REGISTER.md) for
the full audit covering `Future-House/paper-qa` (Apache-2.0),
`opendataloader-project/opendataloader-pdf` (Apache-2.0),
`docling-project/docling` (MIT), `grobidOrg/grobid` (Apache-2.0),
`nteract/papermill` (BSD-3-Clause), `aimhubio/aim` (Apache-2.0), and
`kernel-14/ReproAgent` (MIT).

## 4. User-provided and external scientific materials

Papers, code repositories, datasets, and checkpoints analyzed with future
Scientist Bot releases remain subject to their original licenses and terms.
Users are responsible for complying with those terms before downloading,
executing, modifying, or redistributing any external scientific material.
