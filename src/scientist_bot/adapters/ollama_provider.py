"""Optional local-only Ollama implementation of the ``ModelProvider`` protocol.

Zero-cost & safety guarantees:
- Loopback endpoints ONLY (``127.0.0.1``, ``localhost``, ``::1``). Never contacts
  remote servers, commercial APIs, or cloud services.
- Verifies explicitly configured model exists via ``GET /api/tags`` before inference.
- NEVER calls ``/api/pull`` or downloads model weights automatically.
- Uses stdlib ``urllib.request`` only (zero new dependencies).
- Enforces timeouts and response-size caps.
- Model output is ALWAYS untrusted candidate content requiring strict schema validation.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .model_provider import CompletionRequest, CompletionResponse, ModelProviderDescriptor

DEFAULT_OLLAMA_ENDPOINT = "http://127.0.0.1:11434"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class OllamaError(RuntimeError):
    """Base error for local Ollama provider failures."""


class OllamaEndpointError(ValueError):
    """Raised when a configured Ollama endpoint violates the local-only restriction."""


class OllamaUnavailableError(OllamaError):
    """Raised when the local Ollama server cannot be reached."""


class OllamaModelNotInstalledError(OllamaError):
    """Raised when the requested model is not already installed locally."""


class OllamaResponseError(OllamaError):
    """Raised when Ollama returns malformed, oversized, or incomplete JSON."""


def validate_local_ollama_endpoint(endpoint: str) -> str:
    """Validate that ``endpoint`` targets a local loopback HTTP address only."""
    cleaned = endpoint.strip().rstrip("/")
    parts = urlsplit(cleaned)
    if parts.scheme not in {"http", "https"}:
        raise OllamaEndpointError(
            f"Ollama endpoint must use http/https loopback URL, got scheme {parts.scheme!r}"
        )
    if parts.username is not None or parts.password is not None:
        raise OllamaEndpointError("Ollama endpoint must not contain embedded credentials")
    if parts.hostname not in _LOOPBACK_HOSTS:
        raise OllamaEndpointError(
            f"Only loopback Ollama endpoints are permitted ({sorted(_LOOPBACK_HOSTS)}); "
            f"refused host {parts.hostname!r}"
        )
    return cleaned


class OllamaModelProvider:
    """Zero-cost local-only ``ModelProvider`` backed by an already-running Ollama server."""

    name = "ollama_local"

    def __init__(
        self,
        model_name: str,
        *,
        endpoint: str = DEFAULT_OLLAMA_ENDPOINT,
        timeout_seconds: float = 30.0,
        max_response_bytes: int = 512 * 1024,
    ) -> None:
        if not model_name or not model_name.strip():
            raise ValueError("model_name must be an explicit, non-empty installed model name")
        self.model_name = model_name.strip()
        self.endpoint = validate_local_ollama_endpoint(endpoint)
        self.timeout_seconds = timeout_seconds
        self.max_response_bytes = max_response_bytes
        self.descriptor = ModelProviderDescriptor(
            provider_id="ollama_local",
            display_name=f"Local Ollama ({self.model_name})",
            is_local=True,
            zero_cost_compliant=True,
            requires_api_key=False,
            requires_paid_api=False,
            requires_kyc=False,
            auto_download_allowed=False,
            supports_structured_output=True,
            notes="Local loopback inference only; never pulls weights automatically.",
        )

    def _http_get_json(self, path: str) -> dict[str, object]:
        url = f"{self.endpoint}{path}"
        req = urllib.request.Request(url, method="GET")  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:  # noqa: S310
                raw = resp.read(self.max_response_bytes + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OllamaUnavailableError(
                f"Local Ollama server unavailable at {self.endpoint}: {exc}"
            ) from exc

        if len(raw) > self.max_response_bytes:
            raise OllamaResponseError(
                f"Ollama response exceeded max_response_bytes ({self.max_response_bytes})"
            )
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OllamaResponseError(f"Malformed JSON from Ollama {path}: {exc}") from exc
        if not isinstance(payload, dict):
            raise OllamaResponseError(f"Expected JSON object from Ollama {path}")
        return payload

    def _http_post_json(self, path: str, body: dict[str, object]) -> dict[str, object]:
        url = f"{self.endpoint}{path}"
        encoded = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(  # noqa: S310
            url,
            data=encoded,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:  # noqa: S310
                raw = resp.read(self.max_response_bytes + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OllamaUnavailableError(
                f"Local Ollama request failed at {self.endpoint}: {exc}"
            ) from exc

        if len(raw) > self.max_response_bytes:
            raise OllamaResponseError(
                f"Ollama response exceeded max_response_bytes ({self.max_response_bytes})"
            )
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OllamaResponseError(f"Malformed JSON from Ollama {path}: {exc}") from exc
        if not isinstance(payload, dict):
            raise OllamaResponseError(f"Expected JSON object from Ollama {path}")
        return payload

    def list_installed_models(self) -> list[str]:
        """Query local Ollama for already-installed model names (no downloads)."""
        payload = self._http_get_json("/api/tags")
        models_raw = payload.get("models")
        if not isinstance(models_raw, list):
            raise OllamaResponseError("Ollama /api/tags response missing 'models' list")
        names: list[str] = []
        for entry in models_raw:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                names.append(entry["name"])
        return names

    def ensure_model_available(self) -> None:
        """Verify ``self.model_name`` is already installed locally; never pulls weights."""
        installed = self.list_installed_models()
        candidates = {self.model_name}
        if ":" not in self.model_name:
            candidates.add(f"{self.model_name}:latest")
        if not any(name in candidates for name in installed):
            raise OllamaModelNotInstalledError(
                f"Model {self.model_name!r} is not installed in local Ollama. "
                f"Installed models: {installed}. Scientist Bot will NOT pull models automatically."
            )

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Run local generation against an already-installed Ollama model."""
        self.ensure_model_available()
        body: dict[str, object] = {
            "model": self.model_name,
            "prompt": request.prompt,
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }
        if request.system_prompt:
            body["system"] = request.system_prompt
        if request.json_schema is not None:
            body["format"] = "json"

        payload = self._http_post_json("/api/generate", body)
        response_text = payload.get("response")
        if not isinstance(response_text, str):
            raise OllamaResponseError("Ollama /api/generate response missing string 'response'")

        return CompletionResponse(
            provider_name=self.name,
            model_name=self.model_name,
            text=response_text,
            raw_metadata={
                "done": payload.get("done"),
                "endpoint": self.endpoint,
                "eval_count": payload.get("eval_count"),
            },
        )
