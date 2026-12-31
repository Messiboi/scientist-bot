# AxonOS Backend Design (Planned — Not Operational)

> **Status:** Design contracts only (`AxonOSResourceProfile`, `AxonOSJobSpec`,
> `AxonOSAccountingRecord` in `src/scientist_bot/adapters/execution_backend.py`).
> `AxonOSNvidiaBackendStub.execute()` intentionally raises `NotImplementedError`.
> No live API is assumed, no GPU session is launched, and zero credits are spent.

## Planned Capabilities

Before enabling remote GPU runs on AxonOS:

1. Verify current AxonOS official interfaces, desktop/CLI modes, and credit costs
   (do not assume desktop sessions are free).
2. Require explicit human `ApprovalRecord` + `PlanApprovalRecord` bound to the
   frozen `ExecutionManifest` SHA-256.
3. Validate selected `AxonOSResourceProfile` against `ResourceEstimate` and an
   explicit `max_credit_budget`.
4. Transfer only explicitly listed, SHA-256-verified inputs and retrieve expected
   outputs.
5. Record environment versions, logs, provenance, actual `credits_consumed`, and
   `session_shutdown_confirmed`.
6. Support deterministic recovery reporting for failed or interrupted sessions.
