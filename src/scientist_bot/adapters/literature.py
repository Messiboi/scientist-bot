"""Literature retrieval adapter interface (future PaperQA integration point)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class LiteratureHit:
    """Citation-bearing retrieval hit returned by a literature retriever."""

    document_id: str
    title: str
    locator: str
    excerpt: str
    score: float


@runtime_checkable
class LiteratureRetriever(Protocol):
    """Interface for retrieving cited passages across scientific documents."""

    name: str

    def search(self, query: str, *, limit: int = 5) -> list[LiteratureHit]:
        """Search indexed scientific literature."""
        ...


class NullLiteratureRetriever:
    """Placeholder until an optional retrieval backend (e.g. PaperQA) is configured."""

    name = "none"

    def search(self, query: str, *, limit: int = 5) -> list[LiteratureHit]:
        raise NotImplementedError(
            "Literature retrieval is not yet implemented in Scientist Bot v0.1. "
            "Future adapter target: Future-House/paper-qa (Apache-2.0)."
        )
