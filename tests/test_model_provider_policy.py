"""Tests for model-provider zero-cost policy enforcement."""

from __future__ import annotations

from scientist_bot.adapters.model_provider import (
    CompletionRequest,
    ModelProviderDescriptor,
    NullModelProvider,
)


def test_null_provider_is_zero_cost_and_offline() -> None:
    provider = NullModelProvider()
    assert provider.descriptor.validate_zero_cost_policy() == []
    try:
        provider.complete(CompletionRequest(prompt="test"))
    except NotImplementedError:
        pass
    else:
        raise AssertionError("NullModelProvider.complete must raise NotImplementedError")


def test_paid_kyc_and_autodownload_providers_flagged() -> None:
    bad = ModelProviderDescriptor(
        provider_id="paid-cloud",
        display_name="Paid Cloud LLM",
        is_local=False,
        zero_cost_compliant=False,
        requires_api_key=True,
        requires_paid_api=True,
        requires_kyc=True,
        auto_download_allowed=True,
    )
    violations = bad.validate_zero_cost_policy()
    assert len(violations) == 4
