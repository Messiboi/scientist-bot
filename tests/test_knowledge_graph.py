"""Tests for Scientific Knowledge Graph schemas and epistemic separation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from scientist_bot.schemas.knowledge_graph import KGEdge, KGNode, KnowledgeGraph, ProvenanceMetadata


def test_knowledge_graph_end_to_end_chain() -> None:
    kg = KnowledgeGraph(
        graph_id="kg-synthetic-001",
        is_synthetic=True,
        nodes=[
            KGNode(
                node_id="paper_1",
                node_type="paper",
                epistemic_category="published_claim",
                label="Synthetic OLS Study",
                summary="Synthetic fixture paper.",
                provenance=ProvenanceMetadata(file_sha256="a" * 64, license_spdx="CC0-1.0"),
            ),
            KGNode(
                node_id="metric_1",
                node_type="metric",
                epistemic_category="experimental_observation",
                label="RMSE = 0.295258",
                summary="Computed from synthetic predictions.",
                provenance=ProvenanceMetadata(evidence_locator="page:1:el:8"),
            ),
            KGNode(
                node_id="conclusion_1",
                node_type="conclusion",
                epistemic_category="independently_verified_conclusion",
                label="OLS target matched",
                summary="Independently recomputed RMSE matched target within tolerance.",
                provenance=ProvenanceMetadata(file_sha256="b" * 64),
            ),
        ],
        edges=[
            KGEdge(
                edge_id="e1",
                source_id="paper_1",
                target_id="metric_1",
                edge_type="reports_metric",
                epistemic_category="published_claim",
                rationale="Reported in Table 1.",
                evidence_locator="page:1:el:8",
            ),
            KGEdge(
                edge_id="e2",
                source_id="metric_1",
                target_id="conclusion_1",
                edge_type="verifies",
                epistemic_category="independently_verified_conclusion",
                rationale="Matches deterministic evaluator.",
            ),
        ],
    )
    assert len(kg.nodes) == 3
    assert len(kg.edges) == 2


def test_verified_conclusion_requires_provenance_anchor() -> None:
    with pytest.raises(ValidationError, match="file_sha256 or evidence_locator"):
        KGNode(
            node_id="c_bad",
            node_type="conclusion",
            epistemic_category="independently_verified_conclusion",
            label="Unanchored claim",
            summary="Missing hash and locator.",
        )


def test_knowledge_graph_rejects_dangling_edge() -> None:
    with pytest.raises(ValidationError, match="unknown target"):
        KnowledgeGraph(
            graph_id="kg-bad",
            nodes=[
                KGNode(
                    node_id="n1",
                    node_type="paper",
                    epistemic_category="published_claim",
                    label="Paper",
                    summary="Summary",
                )
            ],
            edges=[
                KGEdge(
                    edge_id="e1",
                    source_id="n1",
                    target_id="missing_node",
                    edge_type="proposes",
                    epistemic_category="published_claim",
                    rationale="dangling",
                )
            ],
        )
