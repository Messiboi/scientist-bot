# Two-Research-Case Evaluation Strategy

Scientist Bot will prove its practical value on **two contrasting real
scientific papers** — not solely on synthetic fixtures.

## Status

**No real paper has been locked in yet.** Milestone 3 provides a reproducible
**synthetic** paper/repository pair (`src/scientist_bot/workflows/reconciliation_demo.py`)
demonstrating match, conflict, missing requirement, undocumented default,
computed/env-var ambiguity, and metric-definition detection.

Per project rules, neither Case A nor Case B will be locked until all five
prerequisites are verified and documented:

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
