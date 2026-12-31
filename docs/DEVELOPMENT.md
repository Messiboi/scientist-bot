# Development Guide

## Prerequisites

- Python `3.10`–`3.13` (Python `3.12` recommended; verified on `3.12.16` macOS).
- Git.
- Docker is **not** required for v0.1 local development or tests.
- Java 11+ will only be required when enabling the optional future
  `opendataloader-pdf` adapter.

## Local Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Verification Commands

```bash
ruff check src tests examples
ruff format --check src tests examples
pytest -m "not pdf_integration"
pytest -m pdf_integration   # requires .[pdf-opendataloader] and Java 11+
scientist --runs-dir /tmp/scientist-bot-runs demo --run-id dev-check
scientist --runs-dir /tmp/scientist-bot-runs inspect-run dev-check
scientist --runs-dir /tmp/scientist-bot-runs validate dev-check
scientist parse-paper tests/fixtures/synthetic_paper.pdf --verify-quote "RMSE = 0.295258"
```

## Storage Location

By default, `scientist` stores runs in `~/.scientist-bot/runs`. Override with
either `--runs-dir <path>` or the `SCIENTIST_BOT_RUNS_DIR` environment variable.
Do not commit run directories or generated artifacts to Git.
