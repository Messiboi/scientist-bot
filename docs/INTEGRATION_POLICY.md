# Tool and Dependency Integration Policy

No software, model, API, or dataset may be integrated into Scientist Bot merely
because a language model recommends it.

## Mandatory Acceptance Gates

Every candidate integration must pass all 6 checks before entering `core` or
`optional_adapter` status:

1. **Zero-Cost & Access Gate:** Must comply with
   [ZERO_COST_POLICY.md](../ZERO_COST_POLICY.md) — no paid APIs, no payment
   cards, no KYC, no mandatory commercial accounts, no automatic billing.
2. **Licence Gate:** Verify actual SPDX licence from the upstream repository
   (not summaries). Document exact copyright notice, commit SHA, and version.
   Copyleft binaries (e.g., GPL-2.0/GPL-3.0 like LAMMPS, OpenFOAM, CASA) must
   only be called as isolated external tools/containers, never linked into our
   Apache-2.0 Python core.
3. **Security & Telemetry Gate:** Inspect install requirements, subprocess
   usage, hidden authentication, default telemetry, and unexpected network calls.
   Untrusted inputs must stay inside validated paths.
4. **Compatibility Gate:** Confirm Python version range, OS support
   (macOS/Linux), CPU-only fallback, and optional GPU/CUDA requirements.
5. **Capability Manifest & Lifecycle Gate:** Record a validated
   `ToolCapabilityManifest` in `src/scientist_bot/tools/registry.py` with
   explicit lifecycle state (`discovered` → `licence_identified` →
   `licence_verified` → `pricing_access_checked` → `security_reviewed` →
   `compatibility_checked` → `installed` → `integration_tested` →
   `approved_for_use` or `rejected`), separated code licence / data licence /
   API service terms, dated `ToolAuditEvidence`, and update
   `SCIENTIFIC_TOOL_REGISTRY.md`. Unknown pricing, payment, KYC, or unverified
   licences cannot pass silently.
6. **Automated Validation Gate:** Add unit/integration tests verifying real
   behavior **and** graceful failure when optional runtimes are missing.

## Keeping the Core Lightweight

- Core `dependencies` stay minimal (currently `pydantic` only).
- Heavy or runtime-specific libraries (Java parsers, ML stacks, biology/chemistry
  toolkits) belong in optional extras or isolated container packs.
- Any previously passing test suite must continue to pass without installing
  optional extras.
