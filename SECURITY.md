# Security Policy

## Threat Model

Scientist Bot is designed to inspect and eventually execute third-party
scientific code repositories, papers, and datasets. **All external research
repositories, PDFs, and datasets are treated as untrusted input.**

## Enforced Controls (v0.1.0)

- **No arbitrary repository execution:** v0.1 only executes its built-in
  deterministic synthetic script.
- **No unrestricted shell execution:** subprocess invocations use explicit
  argument lists with `shell=False` and explicit timeouts.
- **Scrubbed subprocess environment:** host environment secrets and API keys are
  not forwarded to experiment processes.
- **Secret redaction in logs:** common API key and token patterns are masked
  before writing executor logs.
- **Path-traversal and symlink protection:** all relative paths and run IDs are
  validated and resolved inside the run directory boundary.
- **Mandatory human approval gate:** `ApprovalRecord` and
  `LocalControlledBackend` reject non-synthetic runs without
  `approval_mode="human"`.
- **No automatic GPU launches:** `AxonOSNvidiaBackendStub` intentionally raises
  `NotImplementedError`.
- **Integrity verification:** every run artifact is hashed with SHA-256 and
  verified against `provenance.json`.
- **CI secret scanning:** GitHub Actions checks repository files for common
  credential patterns on pushes and pull requests.

## Future Controls (Before Real Execution)

- Isolated Docker execution with non-root user, read-only root filesystem,
  dropped Linux capabilities, memory/CPU/PID caps, disabled network by default,
  and explicit read-only dataset mounts.
- Static dependency auditing and pinned lockfiles prior to package installation.
- Controlled AxonOS NVIDIA GPU job launcher with per-job approval tokens.

## Reporting a Vulnerability

Please do **not** open a public GitHub issue containing exploit details or
credentials. Report security issues privately via GitHub Security Advisories on
`Messiboi/scientist-bot` or directly to the repository maintainer.
