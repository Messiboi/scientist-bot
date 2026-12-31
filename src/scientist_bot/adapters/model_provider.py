"""Model-provider protocol to avoid lock-in to any single LLM vendor."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class CompletionRequest:
    """Vendor-neutral structured reasoning request."""

    prompt: str
    system_prompt: str = ""
    json_schema: dict[str, object] | None = None
    max_tokens: int = 2048
    temperature: float = 0.0
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CompletionResponse:
    """Vendor-neutral response returned by a model provider."""

    provider_name: str
    model_name: str
    text: str
    raw_metadata: dict[str, object] = field(default_factory=dict)


@runtime_checkable
class ModelProvider(Protocol):
    """Interface for commercial or local LLM providers."""

    name: str

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Execute a completion request."""
        ...


class NullModelProvider:
    """Offline placeholder provider used when no LLM is configured."""

    name = "none"

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        raise NotImplementedError(
            "No LLM provider is configured in Scientist Bot v0.1 core. "
            "Configure a ModelProvider implementation when enabling AI-assisted stages."
        )
