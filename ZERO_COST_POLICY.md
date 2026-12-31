# Zero-Cost and Access Policy

This policy is **non-negotiable** for Scientist Bot's core architecture and
development workflow.

## 1. Budget Constraint

Scientist Bot has **zero budget** for software, APIs, subscriptions, cloud
infrastructure, or research services.

## 2. Permitted Resources

- Free and open-source software (FOSS) with verified licences.
- Free local development tools.
- Publicly accessible APIs and datasets whose terms permit our intended use.
- Free public documentation and open-access scientific publications.
- Free computing resources already owned or available.
- Existing AxonOS GPU credits **only** when explicitly approved for a specific
  GPU experiment.

## 3. Strictly Forbidden

- Purchasing API subscriptions or enabling automatic billing.
- Starting paid trials or assuming a free tier will remain free indefinitely.
- Entering payment-card details.
- Using any service requiring KYC or identity verification.
- Requiring paid models or mandatory commercial API credentials.
- Generating cloud infrastructure costs.
- Adding a paid fallback path.

If a tool or service requires a paid account, payment details, KYC, or a
mandatory paid API, it is **rejected** for Scientist Bot core architecture.

## 4. Free Registration Exception

A service requiring free registration (with **no payment card and no KYC**) may
only be added as an **optional connector** after documenting the registration
requirement, rate limits, and data terms. It must never block core offline
workflows.

## 5. Rate Limits, Terms, and Privacy

Free access does not mean unrestricted access:
- Prefer anonymous public API access when legally permitted.
- Respect published rate limits (e.g. arXiv spacing, Crossref/OpenAlex polite
  pool headers, Europe PMC/NCBI limits).
- Never redistribute copyrighted papers or restricted datasets on public GitHub.
- Verify individual article/dataset licences before caching or redistribution.

## 6. Technical Enforcement in Code

- `ToolCapabilityManifest` (`src/scientist_bot/schemas/tools.py`) defaults
  cost, payment-card, KYC, and compliance booleans to `None` (unknown).
  `zero_cost_compliant=True` is rejected unless `requires_paid_api=False`,
  `requires_payment_card=False`, and `requires_kyc=False` are all explicitly
  confirmed. `lifecycle_state="approved_for_use"` requires verified licence,
  pricing/access, security review, compatibility, integration testing, and
  dated `ToolAuditEvidence` records.
- `evaluate_tool_manifest` (`src/scientist_bot/tools/registry.py`) blocks
  unknown/unverified pricing, payment, KYC, code licences, and unreviewed
  security risks, distinguishing registry listing from approved activation.
- `ModelProviderDescriptor.validate_zero_cost_policy()`
  (`src/scientist_bot/adapters/model_provider.py`) enforces the same policy
  plus `auto_download_allowed=False` for model weights.
