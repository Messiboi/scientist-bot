# Configuration Reconciliation

Implemented in `src/scientist_bot/analysis/reconciliation.py`, the
reconciliation engine compares a frozen paper `TargetContract` against a static
`RepositoryIntelligenceReport` in **both directions**:

## Direction A — Paper → Code

For each `ScientificRequirement`:
- **`match`**: Static literal value matches the paper requirement (multiple
  conflicting literals across files trigger `needs_review`).
- **`conflict_detected`**: Paper and static code literal disagree
  (`resolution_status="needs_review"`).
- **`paper_partially_implemented`**: Symbol/setting exists, but its value is a
  computed expression, environment variable, unresolved, or a metric function
  candidate whose formula requires manual review.
- **`paper_not_implemented`**: No static evidence found in inspected files.
  **Honesty rule:** explicitly notes this does not prove runtime absence.

## Direction B — Code → Paper

For scientific repository settings (`seed`, `dataset`, `preprocessing`, `model`,
`checkpoint`, `optimization`, `training`, `inference`, `metric`, `sample_count`,
`threshold`, `aggregation`) not matched by any paper requirement:
- Emits **`paper_missing`** with exact file path, line/element locator, value
  kind, and evidence state.

## Outputs Produced

1. **`configuration_audit.json`** (`ConfigurationAudit`, compatible with Milestone 1 validators).
2. **`reconciliation_report.json`** (`ReconciliationReport` with `overall_status`,
   Direction A/B counts, and `needs_review`/`unresolved` transparency).
3. **`knowledge_graph.json`** (`KnowledgeGraph` connecting paper → experiment →
   dependencies/configurations with epistemic separation; never fabricates
   `independently_verified_conclusion`).

## Non-Negotiable Evidence Rules

- Paper values require verbatim quotes and locators.
- Code values require real file paths and line/element locators.
- README text is **never** treated as proof of paper methodology.
- Missing or ambiguous values are never fabricated into matches.
