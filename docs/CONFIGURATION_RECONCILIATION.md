# Configuration Reconciliation

Implemented in `src/scientist_bot/analysis/reconciliation.py`, the
reconciliation engine compares a frozen paper `TargetContract` against a static
`RepositoryIntelligenceReport` in **both directions**:

## Direction A — Paper → Code

Every requirement's paper evidence is independently verified against the run's
parsed `StructuredPaper` (`source_sha256` match, verbatim quote match, and
locator agreement). Caller-supplied `verified: true` flags are **never trusted**.
Synthetic `StructuredPaper` artifacts are rejected for real-reproduction targets.

For each `ScientificRequirement`:
- **`match`**: Paper evidence is verified AND static literal value equals the
  paper requirement.
  - Marked `resolved` and counted in `direction_a_matched` **only** when there
    are no conflicting literals across files AND `evidence_state == "confirmed_consumed"`.
  - Marked `needs_review` and counted in `direction_a_candidate_matches` when
    the code setting is only `declared` or `referenced`, or when multiple
    conflicting literals exist.
- **`conflict_detected`**: Paper and static code literal disagree
  (`resolution_status="needs_review"`).
- **`paper_partially_implemented`**: Paper evidence failed verification (even
  if a code candidate matches!), or the code value is a computed expression,
  environment variable, unresolved, or a metric function candidate requiring review.
- **`paper_not_implemented`**: No static evidence found in inspected files.
  **Honesty rule:** explicitly notes this does not prove runtime absence.

## Direction B — Code → Paper

For scientific repository settings (`seed`, `dataset`, `preprocessing`, `model`,
`checkpoint`, `optimization`, `training`, `inference`, `metric`, `sample_count`,
`threshold`, `aggregation`) not matched by any paper requirement:
- Emits **`paper_missing`** with exact file path, line/element locator, value
  kind, and evidence state (`resolved` only when `literal` AND
  `confirmed_consumed`; otherwise `needs_review`).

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
