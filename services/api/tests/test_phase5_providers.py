from __future__ import annotations

import httpx
import pytest

from app.ai.adapters import ProviderCallError, list_models, verify_credential
from app.ai.pricing import PricingError, get_price
from app.ai.registry import PROVIDERS, get_provider, models_for_capability, validate_model_selection
from app.config import Settings


def test_phase5_provider_presets_are_registered_with_models_and_prices() -> None:
    for provider_id in ("google", "mistral", "openrouter"):
        spec = get_provider(provider_id)
        assert spec.requires_credentials is True
        assert "chat" in spec.capabilities
        assert "embeddings" not in spec.capabilities
        assert "rerank" not in spec.capabilities
        assert spec.models, provider_id
        assert spec.default_models["chat"] in {model.model for model in spec.models}
        for model in spec.models:
            assert "chat" in model.capabilities
            assert model.context_window and model.context_window > 0
            price = get_price(provider_id, model.model, "chat")
            assert price.currency == "USD"
            assert price.input_price_per_million > 0
            assert price.output_price_per_million > 0

    chat_models = {(m.model) for m in models_for_capability("chat")}
    assert "gemini-2.5-pro" in chat_models
    assert "mistral-large-latest" in chat_models
    assert "openrouter/auto" in chat_models

    # Existing presets are still priced for chat usage recorded by the assistant.
    for provider_id, model_id in (
        ("openai", "gpt-4.1"),
        ("openai", "o4-mini"),
        ("anthropic", "claude-sonnet-4-5"),
        ("anthropic", "claude-haiku-4-5"),
        ("deepseek", "deepseek-chat"),
        ("deepseek", "deepseek-reasoner"),
    ):
        assert get_price(provider_id, model_id, "chat").input_price_per_million > 0

    # External providers still never offer embeddings or reranking.
    assert all(
        "embeddings" not in spec.capabilities and "rerank" not in spec.capabilities
        for provider_id, spec in PROVIDERS.items()
        if provider_id != "local"
    )
    with pytest.raises(PricingError):
        get_price("local", "intfloat/multilingual-e5-small", "chat")


def test_reasoning_capabilities_for_new_presets() -> None:
    validate_model_selection("google", "gemini-2.5-pro", "high")
    validate_model_selection("google", "gemini-2.5-flash", "low")
    validate_model_selection("mistral", "mistral-large-latest", None)
    validate_model_selection("openrouter", "anthropic/claude-sonnet-4.5", "medium")
    with pytest.raises(ValueError):
        validate_model_selection("mistral", "mistral-large-latest", "high")
    with pytest.raises(ValueError):
        validate_model_selection("openrouter", "no-such-model", None)


def _settings() -> Settings:
    return Settings(app_env="test", auth_mode="dev", dev_session_secret="test-secret")


def _mock_transport() -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "generativelanguage.googleapis.com":
            assert request.headers.get("x-goog-api-key") == "valid-google-key"
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "models/gemini-2.5-pro"},
                        {"name": "models/gemini-2.5-flash"},
                    ]
                },
            )
        auth = request.headers.get("authorization", "")
        if auth != "Bearer valid-key":
            return httpx.Response(401, json={"error": {"message": "bad key"}})
        if request.url.host == "openrouter.ai":
            assert request.headers.get("x-title") == "Second Brain"
        return httpx.Response(200, json={"data": [{"id": "m-1"}, {"id": "m-2"}]})

    return httpx.MockTransport(handler), seen


async def test_list_models_for_google_mistral_and_openrouter() -> None:
    transport, seen = _mock_transport()
    models = await list_models(_settings(), "google", "valid-google-key", transport=transport)
    assert models == ["gemini-2.5-pro", "gemini-2.5-flash"]
    assert any(req.url.path.endswith("/models") for req in seen)

    assert await list_models(_settings(), "mistral", "valid-key", transport=transport) == [
        "m-1",
        "m-2",
    ]
    assert await list_models(_settings(), "openrouter", "valid-key", transport=transport) == [
        "m-1",
        "m-2",
    ]
    with pytest.raises(ProviderCallError):
        await list_models(_settings(), "mistral", "bad-key", transport=transport)


async def test_verify_credential_uses_new_presets() -> None:
    transport, _ = _mock_transport()
    models = await verify_credential(
        _settings(), "google", "valid-google-key", transport=transport
    )
    assert models == ["gemini-2.5-pro", "gemini-2.5-flash"]
