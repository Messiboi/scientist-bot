# Research Planning & DAG Orchestration

Implemented in `src/scientist_bot/schemas/planning.py`,
`src/scientist_bot/tools/selector.py`, and
`src/scientist_bot/planning/planner.py`.

## Workflow

```text
ResearchBrief (budget_usd == 0.0 enforced)
  -> deterministic DAG plan OR untrusted Ollama candidate plan
  -> ToolRegistry task-oriented selection (approved_executable / candidate_inactive / tool_gap)
  -> validate_research_plan() (cycles, missing deps, output ownership, contracts, blockers)
  -> canonical SHA-256 plan/brief hashing
  -> PlanApprovalRecord (explicit human approval for non-synthetic plans)
```

## Key Guarantees

- **No heavy multi-agent framework:** deterministic Python + Kahn's topological
  sort producing explicit `parallel_stages`.
- **Untrusted model output:** `OllamaModelProvider` is local loopback-only
  (`http://127.0.0.1:11434`), checks `GET /api/tags` without ever calling
  `/api/pull`, and cannot approve its own plans or mark unverified tools as
  `approved_executable`.
- **Approval invalidation:** modifying the question, methodology, dependencies,
  tools, inputs, or resource estimates changes `brief_sha256` or `plan_sha256`
  and invalidates prior approvals.
- **Honest gaps:** missing or unverified tools emit `ToolGapProposal` records
  requiring human approval before any adapter is installed or executed.

## CLI Usage

```bash
scientist plan-research --brief examples/case_a_research_brief.json --run-id case-a-plan
scientist inspect-plan case-a-plan
scientist validate-plan case-a-plan
```

## Milestone 4C Integration

The Case A provisional workflow now binds `case_a_r_static_audit` to the
built-in approved `r-static-analyzer` tool and `case_a_dataset_verify` to the
built-in approved `dataset-auditor` tool, while keeping `r_isolated_execution`
explicitly tracked as a `ToolGapProposal` requiring human approval. The Case A
target remains unfrozen and unexecuted.
