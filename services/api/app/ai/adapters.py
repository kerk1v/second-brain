"""External provider adapters for credential verification.

External providers are used for chat/reasoning features (Phase 5) only.
Embeddings and reranking run locally on CPU (ADR 0029 / ADR 0030), so no
external embedding or rerank HTTP calls exist here.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.ai.registry import get_provider
from app.config import Settings

VERIFIABLE_PROVIDERS = (
    "openai",
    "anthropic",
    "deepseek",
    "google",
    "mistral",
    "openrouter",
)


class ProviderCallError(Exception):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def provider_base_url(settings: Settings, provider: str) -> str:
    mapping = {
        "openai": settings.ai_openai_base_url,
        "anthropic": settings.ai_anthropic_base_url,
        "deepseek": settings.ai_deepseek_base_url,
        "google": settings.ai_google_base_url,
        "mistral": settings.ai_mistral_base_url,
        "openrouter": settings.ai_openrouter_base_url,
    }
    if provider not in mapping:
        raise ProviderCallError(f"Unsupported provider {provider!r}")
    return mapping[provider].rstrip("/")


def _headers(provider: str, api_key: str) -> dict[str, str]:
    if provider == "anthropic":
        return {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
    if provider == "google":
        return {"x-goog-api-key": api_key, "content-type": "application/json"}
    headers = {"authorization": f"Bearer {api_key}", "content-type": "application/json"}
    if provider == "openrouter":
        headers["x-title"] = "Second Brain"
    return headers


def _error_from_response(provider: str, response: httpx.Response) -> ProviderCallError:
    detail = "Provider request failed"
    try:
        payload = response.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict) and isinstance(error.get("message"), str):
                detail = error["message"][:200]
            elif isinstance(error, str):
                detail = error[:200]
            elif isinstance(payload.get("message"), str):
                detail = payload["message"][:200]
    except Exception:  # noqa: BLE001
        pass
    return ProviderCallError(
        f"{provider} request failed ({response.status_code}): {detail}",
        status_code=response.status_code,
    )


async def _request_json(
    settings: Settings,
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    json_body: dict[str, Any] | None,
    transport: httpx.AsyncBaseTransport | None,
) -> dict[str, Any]:
    timeout = httpx.Timeout(settings.ai_provider_timeout_seconds)
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            response = await client.request(method, url, headers=headers, json=json_body)
    except httpx.HTTPError as exc:
        raise ProviderCallError("Provider is unreachable", status_code=None) from exc
    if response.status_code >= 400:
        raise _error_from_response("provider", response)
    try:
        payload = response.json()
    except Exception as exc:  # noqa: BLE001
        raise ProviderCallError("Provider returned an invalid response") from exc
    if not isinstance(payload, dict):
        raise ProviderCallError("Provider returned an invalid response")
    return payload


async def list_models(
    settings: Settings,
    provider: str,
    api_key: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[str]:
    if provider not in VERIFIABLE_PROVIDERS:
        raise ProviderCallError(f"Provider {provider!r} cannot list models")
    spec = get_provider(provider)
    _ = spec
    base = provider_base_url(settings, provider)
    headers = _headers(provider, api_key)
    if provider == "anthropic":
        url = f"{base}/v1/models"
    else:
        url = f"{base}/models"
    payload = await _request_json(
        settings, method="GET", url=url, headers=headers, json_body=None, transport=transport
    )
    if provider == "google":
        models: list[str] = []
        raw_models = payload.get("models")
        if isinstance(raw_models, list):
            for item in raw_models:
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    name = item["name"]
                    models.append(name.split("/", 1)[-1] if name.startswith("models/") else name)
        return models
    data = payload.get("data")
    models = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                model_id = item.get("id") or item.get("name")
                if isinstance(model_id, str):
                    models.append(model_id)
    return models


async def verify_credential(
    settings: Settings,
    provider: str,
    api_key: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[str]:
    return await list_models(settings, provider, api_key, transport=transport)


class LatencyTimer:
    def __enter__(self) -> LatencyTimer:
        self.started = time.monotonic()
        self.latency_ms = 0
        return self

    def __exit__(self, *exc: object) -> None:
        self.latency_ms = int((time.monotonic() - self.started) * 1000)
