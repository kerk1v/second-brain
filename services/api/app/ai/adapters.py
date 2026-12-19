from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.ai.registry import get_provider
from app.config import Settings


class ProviderCallError(Exception):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    input_tokens: int
    total_tokens: int
    estimated_tokens: bool = False


@dataclass(frozen=True)
class RerankItem:
    index: int
    relevance_score: float


@dataclass(frozen=True)
class RerankResult:
    items: list[RerankItem]
    input_tokens: int
    request_units: int
    estimated_tokens: bool = False


def provider_base_url(settings: Settings, provider: str) -> str:
    mapping = {
        "openai": settings.ai_openai_base_url,
        "anthropic": settings.ai_anthropic_base_url,
        "deepseek": settings.ai_deepseek_base_url,
        "cohere": settings.ai_cohere_base_url,
        "voyage": settings.ai_voyage_base_url,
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
    return {"authorization": f"Bearer {api_key}", "content-type": "application/json"}


def _estimate_tokens(texts: list[str]) -> int:
    return sum(max(1, (len(text) + 3) // 4) for text in texts)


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
    spec = get_provider(provider)
    base = provider_base_url(settings, provider)
    headers = _headers(provider, api_key)
    if provider == "anthropic":
        url = f"{base}/v1/models"
    elif provider in ("openai", "deepseek"):
        url = f"{base}/models"
    elif provider == "cohere":
        url = f"{base}/v1/models"
    else:
        raise ProviderCallError(f"Provider {spec.id!r} cannot list models")
    payload = await _request_json(
        settings, method="GET", url=url, headers=headers, json_body=None, transport=transport
    )
    data = payload.get("data")
    models: list[str] = []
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
    if provider == "voyage":
        base = provider_base_url(settings, provider)
        spec = get_provider(provider)
        model = spec.default_models["rerank"]
        payload = await _request_json(
            settings,
            method="POST",
            url=f"{base}/v1/rerank",
            headers=_headers(provider, api_key),
            json_body={"model": model, "query": "ping", "documents": ["ping"], "top_k": 1},
            transport=transport,
        )
        if "data" not in payload:
            raise ProviderCallError("Provider returned an invalid response")
        return [model]
    return await list_models(settings, provider, api_key, transport=transport)


async def embed_texts(
    settings: Settings,
    *,
    api_key: str,
    provider: str,
    model: str,
    inputs: list[str],
    dimensions: int,
    transport: httpx.AsyncBaseTransport | None = None,
) -> EmbeddingResult:
    if provider != "openai":
        raise ProviderCallError(f"Provider {provider!r} does not support embeddings in Phase 4")
    if not inputs:
        return EmbeddingResult(vectors=[], input_tokens=0, total_tokens=0)
    spec = get_provider(provider)
    model_spec = spec.model(model)
    if "embeddings" not in model_spec.capabilities:
        raise ProviderCallError(f"Model {model!r} does not support embeddings")
    base = provider_base_url(settings, provider)
    body: dict[str, Any] = {"model": model, "input": inputs}
    if model_spec.dimensions and dimensions in model_spec.dimensions:
        body["dimensions"] = dimensions
    try:
        payload = await _request_json(
            settings,
            method="POST",
            url=f"{base}/embeddings",
            headers=_headers(provider, api_key),
            json_body=body,
            transport=transport,
        )
    except ProviderCallError as exc:
        if exc.message.startswith("provider request failed"):
            raise ProviderCallError(
                f"{provider} request failed: {exc.message.split(': ', 1)[-1]}",
                status_code=exc.status_code,
            ) from exc
        raise
    data = payload.get("data")
    if not isinstance(data, list) or len(data) != len(inputs):
        raise ProviderCallError("Provider returned an unexpected embedding count")
    ordered: list[tuple[int, list[float]]] = []
    for position, item in enumerate(data):
        if not isinstance(item, dict) or not isinstance(item.get("embedding"), list):
            raise ProviderCallError("Provider returned an invalid embedding")
        index = item.get("index", position)
        vector = [float(value) for value in item["embedding"]]
        if len(vector) != dimensions:
            raise ProviderCallError("Provider returned an unexpected embedding dimension")
        ordered.append((int(index), vector))
    ordered.sort(key=lambda pair: pair[0])
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    input_tokens = int(usage.get("prompt_tokens") or usage.get("total_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or input_tokens)
    estimated = False
    if input_tokens <= 0:
        input_tokens = _estimate_tokens(inputs)
        total_tokens = input_tokens
        estimated = True
    return EmbeddingResult(
        vectors=[vector for _, vector in ordered],
        input_tokens=input_tokens,
        total_tokens=total_tokens,
        estimated_tokens=estimated,
    )


async def rerank_documents(
    settings: Settings,
    *,
    api_key: str,
    provider: str,
    model: str,
    query: str,
    documents: list[str],
    top_n: int,
    transport: httpx.AsyncBaseTransport | None = None,
) -> RerankResult:
    spec = get_provider(provider)
    model_spec = spec.model(model)
    if "rerank" not in model_spec.capabilities:
        raise ProviderCallError(f"Model {model!r} does not support rerank")
    if not documents:
        return RerankResult(items=[], input_tokens=0, request_units=0)
    base = provider_base_url(settings, provider)
    headers = _headers(provider, api_key)
    if provider == "cohere":
        payload = await _request_json(
            settings,
            method="POST",
            url=f"{base}/v2/rerank",
            headers=headers,
            json_body={"model": model, "query": query, "documents": documents, "top_n": top_n},
            transport=transport,
        )
        raw_results = payload.get("results")
        usage = payload.get("meta", {}).get("billed_units", {}) if isinstance(
            payload.get("meta"), dict
        ) else {}
        request_units = int(usage.get("search_units") or 1) if isinstance(usage, dict) else 1
        input_tokens = _estimate_tokens([query, *documents])
        estimated = True
    elif provider == "voyage":
        payload = await _request_json(
            settings,
            method="POST",
            url=f"{base}/v1/rerank",
            headers=headers,
            json_body={"model": model, "query": query, "documents": documents, "top_k": top_n},
            transport=transport,
        )
        raw_results = payload.get("data")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        request_units = 1
        input_tokens = int(usage.get("total_tokens") or 0)
        estimated = False
        if input_tokens <= 0:
            input_tokens = _estimate_tokens([query, *documents])
            estimated = True
    else:
        raise ProviderCallError(f"Provider {provider!r} does not support rerank in Phase 4")
    if not isinstance(raw_results, list):
        raise ProviderCallError("Provider returned invalid rerank results")
    items: list[RerankItem] = []
    for entry in raw_results:
        if not isinstance(entry, dict) or not isinstance(entry.get("index"), int):
            raise ProviderCallError("Provider returned invalid rerank results")
        items.append(
            RerankItem(
                index=int(entry["index"]),
                relevance_score=float(entry.get("relevance_score", 0.0)),
            )
        )
    items.sort(key=lambda item: item.relevance_score, reverse=True)
    return RerankResult(
        items=items[:top_n],
        input_tokens=input_tokens,
        request_units=request_units,
        estimated_tokens=estimated,
    )


class LatencyTimer:
    def __enter__(self) -> LatencyTimer:
        self.started = time.monotonic()
        self.latency_ms = 0
        return self

    def __exit__(self, *exc: object) -> None:
        self.latency_ms = int((time.monotonic() - self.started) * 1000)
