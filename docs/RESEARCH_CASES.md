# Two-Research-Case Evaluation Strategy

Scientist Bot will prove its practical value on **two contrasting real
scientific papers** — not solely on synthetic fixtures.

## Status

- **Case A candidate:** **PROVISIONALLY ACCEPTED (preflight audited, NOT frozen, NOT executed)** —
  *Stability and interpretability of penalized logistic regression models for breast cancer risk prediction*
  (`10.1371/journal.pone.0353489`, CC BY, repo commit `788f6280c2bc823d55885b0044ba18a564e24ef1`, MIT,
  UCI WDBC `10.24432/C5DW2B`, CC BY 4.0).
  Full static audit: [CASE_A_PREFLIGHT_REPORT.md](CASE_A_PREFLIGHT_REPORT.md).
- **Case B candidate:** Not selected yet.

Milestone 3 provides a separate reproducible **synthetic** paper/repository pair
(`src/scientist_bot/workflows/reconciliation_demo.py`).

Per project rules, no target is frozen or executed until all prerequisites and
human review gates are completed:

1. **Legal paper access:** Open-access licence (e.g., CC-BY / CC0) confirmed.
2. **Dataset availability & licence:** Public, anonymous or free non-KYC access;
   redistribution rules documented.
3. **Official code repository:** Public repository with verified commit SHA and
   compatible licence.
4. **Compute feasibility:** Runs reproducibly within free local CPU (Case A) or
   explicitly approved AxonOS NVIDIA GPU credits (Case B).
5. **Verifiable reported metric:** Concrete table/figure numeric target with
   unambiguous evaluation protocol.

## Case A — Simple Foundation Paper (Criteria)

- Short, clear methods section with well-defined tabular results.
- Small public dataset (CPU-feasible in minutes, no credentials).
- Minimal Python dependency stack.
- Goal: prove end-to-end paper parsing → repo inspection → reconciliation →
  controlled execution → independent metric evaluation → provenance report.

## Case B — Complex Depth Paper (Criteria)

- Substantially harder methodology, multi-stage preprocessing, or larger data.
- Realistic repository pitfalls (undocumented hyperparameters, version drift,
  GPU/compute constraints, or ambiguous evaluation details).
- Goal: stress-test configuration conflict detection, human approval gating,
  knowledge-graph epistemic tracking, and controlled AxonOS GPU execution.

## Selection Checklist (To Fill Before Locking)

| Field | Case A | Case B |
| --- | --- | --- |
| Title & DOI | _Pending selection_ | _Pending selection_ |
| Paper licence | _Must verify_ | _Must verify_ |
| Official repo & commit | _Must verify_ | _Must verify_ |
| Dataset URL & licence | _Must verify_ | _Must verify_ |
| Compute target | Local CPU | Local / approved AxonOS GPU |
| Target metric & table | _Must verify_ | _Must verify_ |
| KYC / paid dependency? | Must be NO | Must be NO |
