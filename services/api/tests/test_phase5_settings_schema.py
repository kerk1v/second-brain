from __future__ import annotations

import uuid

from sqlalchemy import text

from tests.test_phase4_ai_api import _setup_workspace


async def test_phase5_tables_exist_with_forced_rls(admin_engine) -> None:
    async with admin_engine.connect() as conn:
        tables = {
            "ai_threads",
            "ai_messages",
            "ai_pending_actions",
            "ai_stream_sessions",
        }
        for table in tables:
            row = (
                await conn.execute(
                    text(
                        "select c.relrowsecurity, c.relforcerowsecurity "
                        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                        "where n.nspname = 'public' and c.relname = :t"
                    ),
                    {"t": table},
                )
            ).one()
            assert row.relrowsecurity is True, table
            assert row.relforcerowsecurity is True, table
        columns = (
            await conn.execute(
                text(
                    "select table_name, column_name from information_schema.columns "
                    "where table_schema = 'public' and ("
                    "(table_name = 'ai_workspace_settings' and column_name in "
                    "('assistant_enabled','default_provider','default_model',"
                    "'default_reasoning_effort')) "
                    "or (table_name = 'ai_user_settings' and column_name in "
                    "('default_provider','default_model','default_reasoning_effort','assistant_opt_out')))"
                )
            )
        ).all()
        pairs = {(row[0], row[1]) for row in columns}
        assert ("ai_workspace_settings", "assistant_enabled") in pairs
        assert ("ai_workspace_settings", "default_provider") in pairs
        assert ("ai_user_settings", "assistant_opt_out") in pairs
        assert ("ai_user_settings", "default_model") in pairs


async def test_assistant_settings_validation_and_defaults(client, admin_engine) -> None:
    ids = await _setup_workspace(client, admin_engine)
    base = f"/v1/workspaces/{ids['tenant_id']}/ai"

    defaults = await client.get(f"{base}/settings", headers=ids["member"])
    assert defaults.status_code == 200
    data = defaults.json()
    assert data["assistant_enabled"] is False
    assert data["default_provider"] is None
    assert data["default_model"] is None
    assert data["default_reasoning_effort"] is None

    user_defaults = await client.get(f"{base}/user-settings", headers=ids["member"])
    assert user_defaults.status_code == 200
    assert user_defaults.json() == {
        "monthly_budget_usd": None,
        "default_provider": None,
        "default_model": None,
        "default_reasoning_effort": None,
        "assistant_opt_out": False,
    }

    # Members cannot change workspace defaults or enable the assistant.
    denied = await client.patch(
        f"{base}/settings",
        json={"assistant_enabled": True, "default_provider": "google"},
        headers=ids["member"],
    )
    assert denied.status_code == 403

    # Unknown/non-chat providers and unsupported reasoning are rejected.
    for payload in (
        {"default_provider": "cohere"},
        {"default_provider": "local"},
        {"default_provider": "google", "default_model": "no-such-model"},
        {
            "default_provider": "google",
            "default_model": "gemini-2.5-pro",
            "default_reasoning_effort": "extreme",
        },
        {
            "default_provider": "google",
            "default_model": "gemini-2.5-pro",
            "default_reasoning_effort": "none",
        },
        {"default_model": "gemini-2.5-flash"},
    ):
        response = await client.patch(f"{base}/settings", json=payload, headers=ids["owner"])
        assert response.status_code == 422, (payload, response.text)

    enabled = await client.patch(
        f"{base}/settings",
        json={
            "assistant_enabled": True,
            "default_provider": "google",
            "default_model": "gemini-2.5-pro",
            "default_reasoning_effort": "high",
        },
        headers=ids["owner"],
    )
    assert enabled.status_code == 200, enabled.text
    body = enabled.json()
    assert body["assistant_enabled"] is True
    assert body["default_provider"] == "google"
    assert body["default_model"] == "gemini-2.5-pro"
    assert body["default_reasoning_effort"] == "high"

    # Partial update with only the provider switches to that provider's default model.
    changed = await client.patch(
        f"{base}/settings", json={"default_provider": "mistral"}, headers=ids["owner"]
    )
    assert changed.status_code == 200
    assert changed.json()["default_provider"] == "mistral"
    assert changed.json()["default_model"] == "mistral-large-latest"
    assert changed.json()["default_reasoning_effort"] is None
    assert changed.json()["assistant_enabled"] is True

    # Clearing defaults is allowed.
    cleared = await client.patch(
        f"{base}/settings",
        json={"default_provider": None, "default_model": None, "default_reasoning_effort": None},
        headers=ids["owner"],
    )
    assert cleared.status_code == 200
    assert cleared.json()["default_provider"] is None
    assert cleared.json()["default_model"] is None

    # User defaults and opt-out are per user and validated.
    patched = await client.patch(
        f"{base}/user-settings",
        json={
            "default_provider": "anthropic",
            "default_model": "claude-haiku-4-5",
            "default_reasoning_effort": "low",
            "assistant_opt_out": True,
        },
        headers=ids["member"],
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["default_provider"] == "anthropic"
    assert patched.json()["default_model"] == "claude-haiku-4-5"
    assert patched.json()["assistant_opt_out"] is True
    assert patched.json()["monthly_budget_usd"] is None

    other = await client.get(f"{base}/user-settings", headers=ids["other"])
    assert other.json()["default_provider"] is None
    assert other.json()["assistant_opt_out"] is False

    bad = await client.patch(
        f"{base}/user-settings",
        json={"default_provider": "openai", "default_model": "gemini-2.5-flash"},
        headers=ids["member"],
    )
    assert bad.status_code == 422

    # Budget-only updates keep the defaults.
    budget = await client.patch(
        f"{base}/user-settings", json={"monthly_budget_usd": 4}, headers=ids["member"]
    )
    assert budget.status_code == 200
    assert budget.json()["monthly_budget_usd"] == 4.0
    assert budget.json()["default_provider"] == "anthropic"
    assert budget.json()["assistant_opt_out"] is True
    _ = uuid
