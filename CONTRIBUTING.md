# Contributing to Scientist Bot

Thank you for your interest in contributing to Scientist Bot.

## Guiding Principles

1. **Evidence over assertion.** Do not trust LLM outputs or runner self-reports
   without deterministic schema, hash, and metric verification.
2. **Model independence.** Core workflows must remain decoupled from any single
   commercial LLM vendor or cloud service.
3. **Security first.** Treat downloaded papers, datasets, and research
   repositories as untrusted input. Never bypass approval gates or path checks.
4. **Honesty about maturity.** Clearly distinguish synthetic demonstrations from
   real scientific reproductions.
5. **Preserve upstream attribution.** Any reused or adapted open-source code must
   include copyright notices, license text, upstream commit SHA, and updates to
   `NOTICE`, `THIRD_PARTY_NOTICES.md`, and `docs/OPEN_SOURCE_REUSE_REGISTER.md`.

## Development Workflow

1. Create a Python virtual environment (`python3.12 -m venv .venv`).
2. Install editable with dev tools: `python -m pip install -e ".[dev]"`.
3. Keep changes small, typed, and focused.
4. Add or update unit/integration tests covering failure and security cases.
5. Run before opening a pull request:
   ```bash
   ruff check src tests examples
   pytest
   scientist --runs-dir /tmp/sb-check demo --run-id pr-check
   scientist --runs-dir /tmp/sb-check validate pr-check
   ```
6. Do not commit API keys, tokens, credentials, private datasets, or local run
   directories.
