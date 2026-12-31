"""Model-provider protocol to avoid lock-in to any single LLM vendor."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ModelProviderDescriptor:
    """Zero-cost and privacy metadata describing a model provider."""

    provider_id: str
    display_name: str
    is_local: bool
    zero_cost_compliant: bool
    requires_api_key: bool = False
    requires_paid_api: bool = False
    requires_kyc: bool = False
    auto_download_allowed: bool = False
    supports_structured_output: bool = False
    notes: str = ""

    def validate_zero_cost_policy(self) -> list[str]:
        """Return policy violations preventing use under Scientist Bot's zero-cost rules."""
        violations: list[str] = []
        if self.requires_paid_api:
            violations.append("provider requires a paid API")
        if self.requires_kyc:
            violations.append("provider requires KYC or identity verification")
        if self.auto_download_allowed:
            violations.append("automatic model weight download is forbidden")
        if not self.zero_cost_compliant:
            violations.append("provider is not marked zero_cost_compliant")
        return violations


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
    """Interface for local, open-weight, or zero-cost-compliant LLM providers."""

    name: str

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Execute a completion request."""
        ...


class NullModelProvider:
    """Offline placeholder provider used when no LLM is configured."""

    name = "none"
    descriptor = ModelProviderDescriptor(
        provider_id="none",
        display_name="Offline Null Provider",
        is_local=True,
        zero_cost_compliant=True,
        requires_api_key=False,
        requires_paid_api=False,
        requires_kyc=False,
        auto_download_allowed=False,
        supports_structured_output=False,
        notes="No model configured; deterministic checks still run normally.",
    )

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        raise NotImplementedError(
            "No LLM provider is configured in Scientist Bot core. "
            "Configure a zero-cost local or compliant ModelProvider when enabling "
            "AI-assisted stages."
        )
