from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import httpx
from sqlalchemy import insert, select

from app.ai.crypto import CredentialCipher
from app.ai.service import month_bounds
from app.models import ai_provider_configs, ai_usage
from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user

VALID_TENANT_KEY = "valid-tenant-key-123456"
VALID_PERSONAL_KEY = "valid-personal-key-abcdef"


def make_provider_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        auth = request.headers.get("authorization", "")
        api_key = request.headers.get("x-api-key", "")
        if path.endswith("/embeddings"):
            if not auth.startswith("Bearer valid-"):
                return httpx.Response(401, json={"error": {"message": "invalid api key"}})
            body = json.loads(request.content)
            dims = int(body.get("dimensions", 1536))
            inputs = body["input"]
            data = [
                {"index": index, "embedding": [1.0] + [0.0] * (dims - 1)}
                for index in range(len(inputs))
            ]
            tokens = sum(max(1, len(text) // 4) for text in inputs)
            return httpx.Response(
                200,
                json={"data": data, "usage": {"prompt_tokens": tokens, "total_tokens": tokens}},
            )
        if path.endswith("/models"):
            if api_key:
                if not api_key.startswith("valid-"):
                    return httpx.Response(401, json={"error": {"message": "invalid api key"}})
            elif not auth.startswith("Bearer valid-"):
                return httpx.Response(401, json={"error": {"message": "invalid api key"}})
            return httpx.Response(200, json={"data": [{"id": "test-model"}]})
        if path.endswith("/rerank"):
            if not auth.startswith("Bearer valid-"):
                return httpx.Response(401, json={"error": {"message": "invalid api key"}})
            body = json.loads(request.content)
            documents = body["documents"]
            results = [
                {"index": index, "relevance_score": round(1.0 - index * 0.1, 2)}
                for index in range(len(documents))
            ]
            if path.startswith("/v1/"):
                return httpx.Response(
                    200,
                    json={"data": results, "usage": {"total_tokens": 42}},
                )
            return httpx.Response(
                200,
                json={"results": results, "meta": {"billed_units": {"search_units": 1}}},
            )
        return httpx.Response(404, json={"error": {"message": "not found"}})

    return httpx.MockTransport(handler)


async def _setup_workspace(client, admin_engine):
    suffix = uuid.uuid4().hex[:8]
    owner_id = await seed_user(admin_engine, f"owner-{suffix}@example.test")
    member_id = await seed_user(admin_engine, f"member-{suffix}@example.test")
    other_id = await seed_user(admin_engine, f"other-{suffix}@example.test")
    viewer_id = await seed_user(admin_engine, f"viewer-{suffix}@example.test")
    tenant_id = await seed_tenant(admin_engine, name="AI WS", slug=f"ai-{suffix}")
    await seed_membership(admin_engine, tenant_id, owner_id, "owner")
    await seed_membership(admin_engine, tenant_id, member_id, "member")
    await seed_membership(admin_engine, tenant_id, other_id, "member")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    return {
        "tenant_id": tenant_id,
        "owner": await auth_headers(client, f"owner-{suffix}@example.test"),
        "member": await auth_headers(client, f"member-{suffix}@example.test"),
        "other": await auth_headers(client, f"other-{suffix}@example.test"),
        "viewer": await auth_headers(client, f"viewer-{suffix}@example.test"),
        "owner_id": owner_id,
        "member_id": member_id,
        "other_id": other_id,
    }


async def test_provider_catalog_and_viewer_denied(client, admin_engine) -> None:
    ids = await _setup_workspace(client, admin_engine)
    base = f"/v1/workspaces/{ids['tenant_id']}/ai"
    response = await client.get(f"{base}/providers", headers=ids["member"])
    assert response.status_code == 200, response.text
    providers = {item["id"]: item for item in response.json()["providers"]}
    assert {"openai", "anthropic", "deepseek", "cohere", "voyage"} <= set(providers)
    assert "embeddings" in providers["openai"]["capabilities"]
    assert "rerank" in providers["cohere"]["capabilities"]
    assert any(
        model["model"] == "text-embedding-3-large" and 1536 in model["dimensions"]
        for model in providers["openai"]["models"]
    )
    assert providers["anthropic"]["label"] == "Anthropic"

    for path in ("/providers", "/credentials", "/settings", "/usage"):
        denied = await client.get(f"{base}{path}", headers=ids["viewer"])
        assert denied.status_code == 403, path


async def test_credential_crud_scopes_write_only_and_verify(app, client, admin_engine) -> None:
    app.state.ai_transport = make_provider_transport()
    ids = await _setup_workspace(client, admin_engine)
    base = f"/v1/workspaces/{ids['tenant_id']}/ai"

    created = await client.post(
        f"{base}/credentials",
        json={
            "provider": "openai",
            "api_key": VALID_TENANT_KEY,
            "scope": "tenant",
            "label": "Workspace OpenAI",
            "default_model": "text-embedding-3-small",
        },
        headers=ids["owner"],
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["scope"] == "tenant"
    assert body["credential_hint"] == "val…3456"
    assert "api_key" not in body
    assert body["config"]["default_model"] == "text-embedding-3-small"
    credential_id = body["id"]

    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                select(ai_provider_configs).where(
                    ai_provider_configs.c.id == uuid.UUID(credential_id)
                )
            )
        ).mappings().one()
        assert VALID_TENANT_KEY.encode() not in bytes(row["encrypted_credentials"])
        cipher = CredentialCipher.from_settings(app.state.settings)
        assert cipher.decrypt(bytes(row["encrypted_credentials"])) == VALID_TENANT_KEY

    # Members cannot add tenant credentials.
    forbidden = await client.post(
        f"{base}/credentials",
        json={"provider": "anthropic", "api_key": VALID_TENANT_KEY, "scope": "tenant"},
        headers=ids["member"],
    )
    assert forbidden.status_code == 403

    # Members can add a personal credential, visible only to themselves.
    personal = await client.post(
        f"{base}/credentials",
        json={
            "provider": "openai",
            "api_key": VALID_PERSONAL_KEY,
            "scope": "user",
            "default_model": "gpt-4.1",
        },
        headers=ids["member"],
    )
    assert personal.status_code == 201, personal.text
    personal_id = personal.json()["id"]

    owner_list = await client.get(f"{base}/credentials", headers=ids["owner"])
    assert [item["id"] for item in owner_list.json()["items"]] == [credential_id]
    other_list = await client.get(f"{base}/credentials", headers=ids["other"])
    assert [item["id"] for item in other_list.json()["items"]] == [credential_id]
    member_list = await client.get(f"{base}/credentials", headers=ids["member"])
    assert {item["id"] for item in member_list.json()["items"]} == {credential_id, personal_id}
    assert "api_key" not in json.dumps(member_list.json())

    # Other users and admins cannot see or manage someone else's personal credential.
    assert (
        await client.post(f"{base}/credentials/{personal_id}/verify", headers=ids["owner"])
    ).status_code == 404
    assert (
        await client.delete(f"{base}/credentials/{personal_id}", headers=ids["owner"])
    ).status_code == 404
    assert (
        await client.delete(f"{base}/credentials/{personal_id}", headers=ids["other"])
    ).status_code == 404

    # Verification calls the provider with the decrypted key.
    verified = await client.post(
        f"{base}/credentials/{personal_id}/verify", headers=ids["member"]
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "verified"
    assert verified.json()["models"] == ["test-model"]

    # A rejected key marks the credential invalid.
    bad = await client.post(
        f"{base}/credentials",
        json={"provider": "deepseek", "api_key": "invalid-key-123456", "scope": "user"},
        headers=ids["member"],
    )
    assert bad.status_code == 201
    bad_id = bad.json()["id"]
    failed = await client.post(f"{base}/credentials/{bad_id}/verify", headers=ids["member"])
    assert failed.status_code == 400
    assert failed.json()["type"].endswith("provider-verification-failed")
    listed = await client.get(f"{base}/credentials", headers=ids["member"])
    statuses = {item["id"]: item["status"] for item in listed.json()["items"]}
    assert statuses[bad_id] == "invalid"

    # Deleting purges encrypted material.
    deleted = await client.delete(f"{base}/credentials/{personal_id}", headers=ids["member"])
    assert deleted.status_code == 204
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                select(ai_provider_configs).where(
                    ai_provider_configs.c.id == uuid.UUID(personal_id)
                )
            )
        ).mappings().one()
        assert bytes(row["encrypted_credentials"]) == b""
        assert row["deleted_at"] is not None
    # Re-adding the same provider works after deletion.
    again = await client.post(
        f"{base}/credentials",
        json={"provider": "openai", "api_key": VALID_PERSONAL_KEY, "scope": "user"},
        headers=ids["member"],
    )
    assert again.status_code == 201


async def test_credential_validation_and_personal_policy(app, client, admin_engine) -> None:
    ids = await _setup_workspace(client, admin_engine)
    base = f"/v1/workspaces/{ids['tenant_id']}/ai"
    valid = {"provider": "openai", "api_key": VALID_TENANT_KEY, "scope": "user"}

    assert (
        await client.post(
            f"{base}/credentials",
            json={**valid, "provider": "unknown-provider"},
            headers=ids["member"],
        )
    ).status_code == 422
    assert (
        await client.post(
            f"{base}/credentials",
            json={**valid, "default_model": "not-a-model"},
            headers=ids["member"],
        )
    ).status_code == 422
    assert (
        await client.post(
            f"{base}/credentials",
            json={
                **valid,
                "provider": "anthropic",
                "default_model": "claude-sonnet-4-5",
                "default_reasoning_effort": "extreme",
            },
            headers=ids["member"],
        )
    ).status_code == 422
    assert (
        await client.post(
            f"{base}/credentials",
            json={
                **valid,
                "default_model": "text-embedding-3-small",
                "default_reasoning_effort": "high",
            },
            headers=ids["member"],
        )
    ).status_code == 422
    ok = await client.post(
        f"{base}/credentials",
        json={
            **valid,
            "provider": "anthropic",
            "default_model": "claude-sonnet-4-5",
            "default_reasoning_effort": "high",
        },
        headers=ids["member"],
    )
    assert ok.status_code == 201
    duplicate = await client.post(
        f"{base}/credentials",
        json={"provider": "anthropic", "api_key": VALID_TENANT_KEY, "scope": "user"},
        headers=ids["member"],
    )
    assert duplicate.status_code == 409

    patched = await client.patch(
        f"{base}/settings",
        json={"allow_personal_credentials": False},
        headers=ids["owner"],
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["allow_personal_credentials"] is False
    blocked = await client.post(
        f"{base}/credentials",
        json={"provider": "openai", "api_key": VALID_TENANT_KEY, "scope": "user"},
        headers=ids["other"],
    )
    assert blocked.status_code == 403
    assert blocked.json()["type"].endswith("personal-credentials-disabled")


async def _add_tenant_credential(client, ids, base, provider, api_key=VALID_TENANT_KEY):
    response = await client.post(
        f"{base}/credentials",
        json={"provider": provider, "api_key": api_key, "scope": "tenant"},
        headers=ids["owner"],
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _outbox_events(admin_engine, tenant_id):
    from sqlalchemy import text

    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "select event_type, payload from outbox_events "
                    "where tenant_id = :tid order by created_at"
                ),
                {"tid": tenant_id},
            )
        ).mappings().all()
    return [(row["event_type"], row["payload"]) for row in rows]


async def test_workspace_settings_enable_semantic_and_reembed_events(
    app, client, admin_engine
) -> None:
    ids = await _setup_workspace(client, admin_engine)
    base = f"/v1/workspaces/{ids['tenant_id']}/ai"

    defaults = await client.get(f"{base}/settings", headers=ids["member"])
    assert defaults.status_code == 200
    data = defaults.json()
    assert data["semantic_enabled"] is False
    assert data["embedding_dimensions"] == 1536
    assert data["allow_personal_credentials"] is True
    assert data["user_monthly_budget_usd"] is None

    member_patch = await client.patch(
        f"{base}/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-small",
        },
        headers=ids["member"],
    )
    assert member_patch.status_code == 403

    no_credential = await client.patch(
        f"{base}/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-small",
        },
        headers=ids["owner"],
    )
    assert no_credential.status_code == 422
    assert no_credential.json()["type"].endswith("provider-not-configured")

    await _add_tenant_credential(client, ids, base, "openai")
    invalid_model = await client.patch(
        f"{base}/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "gpt-4.1",
        },
        headers=ids["owner"],
    )
    assert invalid_model.status_code == 422

    enabled = await client.patch(
        f"{base}/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-small",
            "monthly_budget_usd": 10,
            "soft_warning_percent": 75,
        },
        headers=ids["owner"],
    )
    assert enabled.status_code == 200, enabled.text
    body = enabled.json()
    assert body["semantic_enabled"] is True
    assert body["embedding_model"] == "text-embedding-3-small"
    assert body["embedding_dimensions"] == 1536
    assert body["monthly_budget_usd"] == 10.0
    assert body["soft_warning_percent"] == 75
    assert body["embedding_credential_configured"] is True
    first_generation = body["embedding_generation"]
    events = await _outbox_events(admin_engine, ids["tenant_id"])
    assert [event for event, _ in events] == ["semantic.backfill"]
    assert events[0][1]["generation"] == first_generation
    assert events[0][1]["model"] == "text-embedding-3-small"

    # Changing the model starts a re-embed; active model and generation stay until completion.
    changed = await client.patch(
        f"{base}/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-large",
        },
        headers=ids["owner"],
    )
    assert changed.status_code == 200, changed.text
    changed_body = changed.json()
    assert changed_body["embedding_model"] == "text-embedding-3-small"
    assert changed_body["embedding_generation"] == first_generation
    assert changed_body["reembed_status"] == "pending"
    assert changed_body["reembed_target_model"] == "text-embedding-3-large"
    assert changed_body["reembed_target_generation"] != first_generation
    events = await _outbox_events(admin_engine, ids["tenant_id"])
    assert [event for event, _ in events] == ["semantic.backfill", "semantic.reembed"]
    assert events[1][1]["model"] == "text-embedding-3-large"
    assert events[1][1]["generation"] == changed_body["reembed_target_generation"]

    # Re-sending the same request while pending does not enqueue another re-embed.
    repeated = await client.patch(
        f"{base}/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-large",
        },
        headers=ids["owner"],
    )
    assert repeated.status_code == 200
    assert len(await _outbox_events(admin_engine, ids["tenant_id"])) == 2

    backfill = await client.post(f"{base}/semantic/backfill", headers=ids["owner"])
    assert backfill.status_code == 202
    denied = await client.post(f"{base}/semantic/backfill", headers=ids["member"])
    assert denied.status_code == 403

    disabled = await client.patch(
        f"{base}/settings", json={"semantic_enabled": False}, headers=ids["owner"]
    )
    assert disabled.status_code == 200
    assert disabled.json()["semantic_enabled"] is False
    assert disabled.json()["reembed_status"] is None


async def test_rerank_settings_validation(app, client, admin_engine) -> None:
    ids = await _setup_workspace(client, admin_engine)
    base = f"/v1/workspaces/{ids['tenant_id']}/ai"
    invalid_capability = await client.patch(
        f"{base}/settings",
        json={"rerank_enabled": True, "rerank_provider": "openai", "rerank_model": "gpt-4.1"},
        headers=ids["owner"],
    )
    assert invalid_capability.status_code == 422
    ok = await client.patch(
        f"{base}/settings",
        json={
            "rerank_enabled": True,
            "rerank_provider": "cohere",
            "rerank_model": "rerank-v3.5",
        },
        headers=ids["owner"],
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["rerank_enabled"] is True
    assert ok.json()["rerank_provider"] == "cohere"
    assert ok.json()["rerank_credential_configured"] is False

    await _add_tenant_credential(client, ids, base, "cohere")
    configured = await client.get(f"{base}/settings", headers=ids["owner"])
    assert configured.json()["rerank_credential_configured"] is True


async def test_user_budget_usage_privacy_and_budget_state(app, client, admin_engine) -> None:
    ids = await _setup_workspace(client, admin_engine)
    base = f"/v1/workspaces/{ids['tenant_id']}/ai"

    patched = await client.patch(
        f"{base}/user-settings", json={"monthly_budget_usd": 5}, headers=ids["member"]
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["monthly_budget_usd"] == 5.0
    settings = await client.get(f"{base}/settings", headers=ids["member"])
    assert settings.json()["user_monthly_budget_usd"] == 5.0

    await client.patch(
        f"{base}/settings",
        json={"monthly_budget_usd": 10, "soft_warning_percent": 80},
        headers=ids["owner"],
    )

    start, _ = month_bounds()
    created_at = start.replace(day=1) + (datetime.now(UTC) - start)
    async with admin_engine.begin() as conn:
        await conn.execute(
            insert(ai_usage).values(
                [
                    {
                        "id": uuid.uuid4(),
                        "tenant_id": ids["tenant_id"],
                        "user_id": ids["owner_id"],
                        "credential_scope": "tenant",
                        "feature": "embedding",
                        "provider": "openai",
                        "model": "text-embedding-3-small",
                        "input_tokens": 1000,
                        "total_tokens": 1000,
                        "estimated_cost": Decimal("2.000000"),
                        "currency": "USD",
                        "status": "ok",
                        "created_at": created_at,
                    },
                    {
                        "id": uuid.uuid4(),
                        "tenant_id": ids["tenant_id"],
                        "user_id": ids["owner_id"],
                        "credential_scope": "user",
                        "feature": "query_embedding",
                        "provider": "openai",
                        "model": "text-embedding-3-small",
                        "input_tokens": 500,
                        "total_tokens": 500,
                        "estimated_cost": Decimal("3.000000"),
                        "currency": "USD",
                        "status": "ok",
                        "created_at": created_at,
                    },
                    {
                        "id": uuid.uuid4(),
                        "tenant_id": ids["tenant_id"],
                        "user_id": ids["member_id"],
                        "credential_scope": "tenant",
                        "feature": "rerank",
                        "provider": "cohere",
                        "model": "rerank-v3.5",
                        "input_tokens": 0,
                        "total_tokens": 0,
                        "estimated_cost": Decimal("1.000000"),
                        "currency": "USD",
                        "status": "ok",
                        "created_at": created_at,
                    },
                ]
            )
        )

    member_usage = await client.get(f"{base}/usage", headers=ids["member"])
    assert member_usage.status_code == 200, member_usage.text
    body = member_usage.json()
    assert body["workspace"] is None
    assert body["user"]["requests"] == 1
    assert body["user"]["estimated_cost"] == 1.0
    assert body["user"]["budget"]["monthly_budget_usd"] == 5.0
    assert body["user"]["budget"]["hard_cap_reached"] is False

    owner_usage = await client.get(f"{base}/usage", headers=ids["owner"])
    owner_body = owner_usage.json()
    # User summary contains own rows (tenant + personal).
    assert owner_body["user"]["requests"] == 2
    assert owner_body["user"]["estimated_cost"] == 5.0
    # Workspace aggregate only exposes tenant-scoped usage (not personal usage).
    assert owner_body["workspace"]["requests"] == 2
    assert owner_body["workspace"]["estimated_cost"] == 3.0
    assert owner_body["workspace"]["budget"]["spent_usd"] == 3.0
    assert owner_body["workspace"]["budget"]["soft_limit_reached"] is False
    assert owner_body["estimated"] is True
    assert owner_body["pricing_version"]

    period = await client.get(f"{base}/usage", params={"period": "2026-01"}, headers=ids["owner"])
    assert period.status_code == 200
    assert period.json()["user"]["requests"] == 0
    invalid = await client.get(f"{base}/usage", params={"period": "2026-13"}, headers=ids["owner"])
    assert invalid.status_code == 422

    # Lowering the tenant budget to the spent amount triggers soft + hard caps.
    await client.patch(
        f"{base}/settings", json={"monthly_budget_usd": 3}, headers=ids["owner"]
    )
    capped = (await client.get(f"{base}/usage", headers=ids["owner"])).json()
    assert capped["workspace"]["budget"]["hard_cap_reached"] is True
    assert capped["workspace"]["budget"]["soft_limit_reached"] is True
