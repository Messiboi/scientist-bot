"""Offline unit tests for the local-only OllamaModelProvider (no network or downloads)."""

from __future__ import annotations

import json
import urllib.error

import pytest

from scientist_bot.adapters.model_provider import CompletionRequest
from scientist_bot.adapters.ollama_provider import (
    OllamaEndpointError,
    OllamaModelNotInstalledError,
    OllamaModelProvider,
    OllamaResponseError,
    OllamaUnavailableError,
    validate_local_ollama_endpoint,
)


@pytest.mark.parametrize(
    "bad_endpoint",
    [
        "https://api.openai.com/v1",
        "http://example.com:11434",
        "http://user:pass@127.0.0.1:11434",
        "ftp://127.0.0.1:11434",
    ],
)
def test_rejects_non_loopback_ollama_endpoints(bad_endpoint: str) -> None:
    with pytest.raises(OllamaEndpointError):
        validate_local_ollama_endpoint(bad_endpoint)


def test_accepts_loopback_endpoints_and_zero_cost_descriptor() -> None:
    assert validate_local_ollama_endpoint("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    assert validate_local_ollama_endpoint("http://localhost:11434") == "http://localhost:11434"
    provider = OllamaModelProvider("qwen3.5:4b")
    assert provider.descriptor.validate_zero_cost_policy() == []
    assert provider.descriptor.auto_download_allowed is False


def test_ollama_unavailable_reports_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail(*args: object, **kwargs: object) -> object:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", _fail)
    with pytest.raises(OllamaUnavailableError, match="unavailable"):
        OllamaModelProvider("qwen3.5:4b").complete(CompletionRequest(prompt="hi"))


def test_ollama_model_missing_never_pulls(monkeypatch: pytest.MonkeyPatch) -> None:
    called_urls: list[str] = []

    class _FakeResp:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def read(self, _n: int = -1) -> bytes:
            return self._data

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def _fake_urlopen(req: object, timeout: float = 0) -> _FakeResp:
        url = getattr(req, "full_url", str(req))
        called_urls.append(url)
        return _FakeResp(json.dumps({"models": [{"name": "other-model:1b"}]}).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", _fake_urlopen)
    with pytest.raises(OllamaModelNotInstalledError, match="will NOT pull"):
        OllamaModelProvider("qwen3.5:4b").complete(CompletionRequest(prompt="hi"))
    assert all("/api/pull" not in u for u in called_urls)


def test_ollama_malformed_and_oversized_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeResp:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def read(self, _n: int = -1) -> bytes:
            return self._data

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=0: _FakeResp(b"{bad json"))
    with pytest.raises(OllamaResponseError, match="Malformed JSON"):
        OllamaModelProvider("qwen3.5:4b").list_installed_models()

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=0: _FakeResp(b"x" * 1024))
    with pytest.raises(OllamaResponseError, match="max_response_bytes"):
        OllamaModelProvider("qwen3.5:4b", max_response_bytes=128).list_installed_models()


def test_ollama_mocked_completion_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    called_urls: list[str] = []

    class _FakeResp:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def read(self, _n: int = -1) -> bytes:
            return self._data

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def _fake_urlopen(req: object, timeout: float = 0) -> _FakeResp:
        url = getattr(req, "full_url", str(req))
        called_urls.append(url)
        if url.endswith("/api/tags"):
            return _FakeResp(json.dumps({"models": [{"name": "qwen3.5:4b"}]}).encode("utf-8"))
        return _FakeResp(
            json.dumps({"response": '{"ok": true}', "done": True, "eval_count": 12}).encode("utf-8")
        )

    monkeypatch.setattr("urllib.request.urlopen", _fake_urlopen)
    resp = OllamaModelProvider("qwen3.5:4b").complete(
        CompletionRequest(prompt="test", json_schema={"type": "object"})
    )
    assert resp.provider_name == "ollama_local"
    assert resp.text == '{"ok": true}'
    assert all("/api/pull" not in u for u in called_urls)
