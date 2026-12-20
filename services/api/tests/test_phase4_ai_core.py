from __future__ import annotations

import base64

import pytest

from app.ai.chunking import chunk_text, estimate_tokens
from app.ai.crypto import CredentialCipher, CredentialCipherError, credential_hint
from app.ai.pricing import PricingError, compute_cost, get_price, load_catalog
from app.ai.registry import (
    PROVIDERS,
    get_provider,
    models_for_capability,
    validate_model_selection,
)
from app.errors import ProblemException


def _key(byte: int) -> str:
    return base64.b64encode(bytes([byte]) * 32).decode()


def test_credential_cipher_roundtrip_tamper_and_rotation() -> None:
    cipher_v1 = CredentialCipher(keys={"v1": _key(1)}, primary_key_id="v1")
    secret = "sk-test-abcdef123456"
    blob = cipher_v1.encrypt(secret)
    assert secret.encode() not in blob
    assert blob.startswith(b"v1:v1:")
    assert cipher_v1.decrypt(blob) == secret
    assert credential_hint(secret) == "sk-…3456"
    assert credential_hint("short") == "••••"

    tampered = blob[:-2] + (b"AA" if not blob.endswith(b"AA") else b"BB")
    with pytest.raises(CredentialCipherError):
        cipher_v1.decrypt(tampered)

    cipher_v2 = CredentialCipher(
        keys={"v2": _key(2), "v1": _key(1)}, primary_key_id="v2"
    )
    assert cipher_v2.decrypt(blob) == secret
    new_blob = cipher_v2.encrypt(secret)
    assert new_blob.startswith(b"v1:v2:")
    with pytest.raises(CredentialCipherError):
        cipher_v1.decrypt(new_blob)


def test_credential_cipher_rejects_missing_or_invalid_key() -> None:
    with pytest.raises(CredentialCipherError):
        CredentialCipher(keys={}, primary_key_id="v1")
    with pytest.raises(CredentialCipherError):
        CredentialCipher(keys={"v1": "not-base64-32-bytes"}, primary_key_id="v1")
    with pytest.raises(CredentialCipherError):
        CredentialCipher(keys={"v1": _key(1)}, primary_key_id="v9")


def test_cipher_from_settings_reports_unconfigured() -> None:
    class FakeSettings:
        ai_credential_encryption_key = None
        ai_credential_key_id = "v1"
        ai_credential_previous_keys = None

    with pytest.raises(ProblemException) as exc:
        CredentialCipher.from_settings(FakeSettings())
    assert exc.value.status == 503
    assert exc.value.code == "ai-credentials-unconfigured"

    class GoodSettings:
        ai_credential_encryption_key = _key(3)
        ai_credential_key_id = "v2"
        ai_credential_previous_keys = f'{{"v1": "{_key(1)}"}}'

    cipher = CredentialCipher.from_settings(GoodSettings())
    old = CredentialCipher(keys={"v1": _key(1)}, primary_key_id="v1").encrypt("x")
    assert cipher.decrypt(old) == "x"


def test_provider_registry_capabilities_and_model_validation() -> None:
    assert set(PROVIDERS) == {
        "openai",
        "anthropic",
        "deepseek",
        "google",
        "mistral",
        "openrouter",
        "local",
    }
    assert "cohere" not in PROVIDERS and "voyage" not in PROVIDERS
    assert "embeddings" not in get_provider("openai").capabilities
    assert "rerank" not in get_provider("openai").capabilities
    assert get_provider("openai").requires_credentials is True
    assert "chat" in get_provider("anthropic").capabilities
    assert "chat" in get_provider("deepseek").capabilities
    local = get_provider("local")
    assert local.requires_credentials is False
    assert {"embeddings", "rerank"} <= local.capabilities

    embedding_models = {m.model for m in models_for_capability("embeddings")}
    assert embedding_models == {"intfloat/multilingual-e5-small"}
    rerank_models = {m.model for m in models_for_capability("rerank")}
    assert rerank_models == {"ms-marco-MiniLM-L-6-v2"}

    small = local.model("intfloat/multilingual-e5-small")
    assert small.dimensions == (384,)
    assert "rerank" in local.model("ms-marco-MiniLM-L-6-v2").capabilities

    validate_model_selection("local", "intfloat/multilingual-e5-small", None)
    validate_model_selection("local", "ms-marco-MiniLM-L-6-v2", None)
    validate_model_selection("anthropic", "claude-sonnet-4-5", "high")
    with pytest.raises(ValueError):
        validate_model_selection("openai", "text-embedding-3-small", None)
    with pytest.raises(ValueError):
        validate_model_selection("local", "text-embedding-3-small", None)
    with pytest.raises(ValueError):
        validate_model_selection("openai", "no-such-model", None)
    with pytest.raises(ValueError):
        validate_model_selection("nope", "x", None)
    with pytest.raises(ValueError):
        validate_model_selection("anthropic", "claude-sonnet-4-5", "extreme")


def test_pricing_catalog_and_cost_calculation() -> None:
    catalog = load_catalog()
    assert catalog["version"]
    assert catalog["currency"] == "USD"
    price = get_price("local", "intfloat/multilingual-e5-small", "embeddings")
    assert float(price.input_price_per_million) == 0.0
    assert price.currency == "USD"
    assert float(compute_cost(price, input_tokens=1_000_000)) == 0.0

    rerank_price = get_price("local", "ms-marco-MiniLM-L-6-v2", "rerank")
    rerank_cost = compute_cost(rerank_price, input_tokens=0, request_units=1)
    assert float(rerank_cost) == 0.0

    with pytest.raises(PricingError):
        get_price("openai", "text-embedding-3-small", "embeddings")
    with pytest.raises(PricingError):
        get_price("openai", "unknown-model", "embeddings")


def test_chunking_is_deterministic_bounded_and_overlapping() -> None:
    assert chunk_text("") == []
    short = chunk_text("One short note.")
    assert len(short) == 1
    assert short[0].text == "One short note."
    assert short[0].token_count == estimate_tokens("One short note.")

    paragraphs = "\n\n".join(
        f"Paragraph {i}. " + ("word " * 120) for i in range(6)
    )
    chunks = chunk_text(paragraphs, max_tokens=120, overlap_percent=10)
    assert len(chunks) > 3
    assert all(chunk.token_count <= 140 for chunk in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(len(c.content_hash) == 64 for c in chunks)
    # Overlap: the start of a later chunk appears at the end of the previous chunk.
    overlap_found = any(
        chunks[i].text[-40:] in chunks[i + 1].text for i in range(len(chunks) - 1)
    )
    assert overlap_found
    again = chunk_text(paragraphs, max_tokens=120, overlap_percent=10)
    assert [(c.text, c.content_hash) for c in chunks] == [
        (c.text, c.content_hash) for c in again
    ]
