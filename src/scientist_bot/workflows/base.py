"""Extensible domain workflow pack protocol and registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class WorkflowPackMetadata:
    """Metadata describing a scientific domain workflow pack."""

    pack_id: str
    display_name: str
    domain: str
    version: str
    description: str
    requires_gpu: bool = False
    tags: tuple[str, ...] = field(default_factory=tuple)


@runtime_checkable
class DomainWorkflowPack(Protocol):
    """Contract for future domain-specific scientific reproduction packs."""

    metadata: WorkflowPackMetadata

    def describe_requirements(self) -> list[str]:
        """List required inputs, datasets, and compute resources."""
        ...


class WorkflowRegistry:
    """Simple in-memory registry for domain workflow packs."""

    def __init__(self) -> None:
        self._packs: dict[str, DomainWorkflowPack] = {}

    def register(self, pack: DomainWorkflowPack) -> None:
        pack_id = pack.metadata.pack_id
        if pack_id in self._packs:
            raise ValueError(f"workflow pack already registered: {pack_id}")
        self._packs[pack_id] = pack

    def get(self, pack_id: str) -> DomainWorkflowPack:
        if pack_id not in self._packs:
            raise KeyError(f"unknown workflow pack: {pack_id}")
        return self._packs[pack_id]

    def list_packs(self) -> list[WorkflowPackMetadata]:
        return [self._packs[key].metadata for key in sorted(self._packs)]
