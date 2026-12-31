"""Scientific Knowledge Graph schemas preserving epistemic and provenance separation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import SHA256Str

KGNodeType = Literal[
    "paper",
    "claim",
    "hypothesis",
    "method",
    "dataset",
    "software",
    "configuration",
    "experiment",
    "output",
    "metric",
    "conclusion",
]

EpistemicCategory = Literal[
    "published_claim",
    "author_interpretation",
    "repository_implementation",
    "model_inference",
    "experimental_observation",
    "independently_verified_conclusion",
    "unknown_or_disputed",
]

KGEdgeType = Literal[
    "proposes",
    "tests",
    "uses_method",
    "uses_dataset",
    "implemented_by",
    "configured_by",
    "runs",
    "produces",
    "reports_metric",
    "supports",
    "contradicts",
    "verifies",
    "derived_from",
]


class ProvenanceMetadata(BaseModel):
    """Optional structured provenance anchors attached to any knowledge-graph entity."""

    model_config = ConfigDict(extra="forbid")

    doi: str | None = None
    source_url: str | None = None
    repository_commit: str | None = None
    dataset_accession: str | None = None
    software_version: str | None = None
    file_sha256: SHA256Str | None = None
    license_spdx: str | None = None
    evidence_locator: str | None = None


class KGNode(BaseModel):
    """One typed entity in the scientific knowledge graph."""

    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(..., min_length=1)
    node_type: KGNodeType
    epistemic_category: EpistemicCategory
    label: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    provenance: ProvenanceMetadata = Field(default_factory=ProvenanceMetadata)
    attributes: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_verification_anchor(self) -> KGNode:
        if self.epistemic_category == "independently_verified_conclusion" and (
            self.provenance.file_sha256 is None and self.provenance.evidence_locator is None
        ):
            raise ValueError(
                "independently_verified_conclusion requires file_sha256 or evidence_locator"
            )
        return self


class KGEdge(BaseModel):
    """Directed typed relationship between two knowledge-graph nodes."""

    model_config = ConfigDict(extra="forbid")

    edge_id: str = Field(..., min_length=1)
    source_id: str = Field(..., min_length=1)
    target_id: str = Field(..., min_length=1)
    edge_type: KGEdgeType
    epistemic_category: EpistemicCategory
    rationale: str = Field(..., min_length=1)
    evidence_locator: str | None = None


class KnowledgeGraph(BaseModel):
    """Validated provenance-aware scientific knowledge graph."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    graph_id: str = Field(..., min_length=1)
    is_synthetic: bool = False
    nodes: list[KGNode] = Field(default_factory=list)
    edges: list[KGEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_integrity(self) -> KnowledgeGraph:
        node_ids = [node.node_id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("knowledge graph node_id values must be unique")
        edge_ids = [edge.edge_id for edge in self.edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("knowledge graph edge_id values must be unique")
        id_set = set(node_ids)
        for edge in self.edges:
            if edge.source_id not in id_set:
                raise ValueError(
                    f"edge {edge.edge_id!r} references unknown source {edge.source_id!r}"
                )
            if edge.target_id not in id_set:
                raise ValueError(
                    f"edge {edge.edge_id!r} references unknown target {edge.target_id!r}"
                )
        return self
