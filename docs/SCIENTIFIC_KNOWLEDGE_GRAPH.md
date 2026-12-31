# Scientific Knowledge Graph

Scientist Bot models scientific evidence as a directed, typed, provenance-rich
knowledge graph implemented in
[`src/scientist_bot/schemas/knowledge_graph.py`](../src/scientist_bot/schemas/knowledge_graph.py).

## Entity Chain

```text
paper -> claim -> hypothesis -> method -> dataset -> software
      -> configuration -> experiment -> output -> metric -> conclusion
```

Supported edge types: `proposes`, `tests`, `uses_method`, `uses_dataset`,
`implemented_by`, `configured_by`, `runs`, `produces`, `reports_metric`,
`supports`, `contradicts`, `verifies`, `derived_from`.

## Epistemic Separation (Mandatory)

Every node and edge carries an explicit `epistemic_category` so Scientist Bot
never confuses a paper's assertion with an independently verified observation:

1. `published_claim` — verbatim statement reported in a publication.
2. `author_interpretation` — authors' explanation or framing of results.
3. `repository_implementation` — behavior observed directly in source code.
4. `model_inference` — suggestion or extraction emitted by an LLM (never
   authoritative on its own).
5. `experimental_observation` — raw output recorded from an executed run.
6. `independently_verified_conclusion` — result confirmed by a deterministic
   evaluator. **Schema rule:** requires a `file_sha256` or `evidence_locator`.
7. `unknown_or_disputed` — unresolved conflict, missing setting, or ambiguity.

## Provenance Anchors

Each node supports optional structured provenance metadata:
- `doi`
- `source_url`
- `repository_commit`
- `dataset_accession`
- `software_version`
- `file_sha256` (strict lowercase 64-hex SHA-256)
- `license_spdx`
- `evidence_locator` (e.g., `page:1:el:8:bbox:71.6,434.6,522.4,495.4`)

## Maturity (Current)

- **Implemented:** Pydantic v2 graph schemas (`KGNode`, `KGEdge`,
  `ProvenanceMetadata`, `KnowledgeGraph`) with duplicate-ID, dangling-edge, and
  verified-conclusion anchor validation + unit tests.
- **Not yet implemented:** Automatic graph construction from parsed PDFs/repos,
  persistent graph storage, and graph query CLI.
