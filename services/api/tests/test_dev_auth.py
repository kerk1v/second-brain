from __future__ import annotations

import httpx
import pytest
from asgi_lifespan import LifespanManager
from sqlalchemy import func, select

from app.auth.seed import seed_dev_data
from app.config import Settings
from app.main import create_app
from app.models import documents, memberships, tenants, users
from tests.conftest import MIGRATION_URL, RUNTIME_URL
from tests.helpers import seed_membership, seed_tenant, seed_user


async def test_dev_signup_creates_personal_workspace(client, admin_engine) -> None:
    response = await client.post(
        "/v1/dev/session",
        json={"email": "Alice@Example.test", "display_name": "Alice"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created"] is True
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "alice@example.test"

    me = await client.get("/v1/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    data = me.json()
    assert data["user"]["display_name"] == "Alice"
    assert len(data["workspaces"]) == 1
    assert data["workspaces"][0]["name"] == "Personal"
    assert data["workspaces"][0]["role"] == "owner"

    again = await client.post("/v1/dev/session", json={"email": "alice@example.test"})
    assert again.status_code == 200
    assert again.json()["created"] is False
    me2 = await client.get(
        "/v1/me", headers={"Authorization": f"Bearer {again.json()['access_token']}"}
    )
    assert len(me2.json()["workspaces"]) == 1


async def test_dev_signin_existing_user_returns_workspaces(client, admin_engine) -> None:
    user_id = await seed_user(admin_engine, "bob@example.test", display_name="Bob")
    tenant_id = await seed_tenant(admin_engine, name="Bob Workspace", slug="bob-ws")
    await seed_membership(admin_engine, tenant_id, user_id, role="owner")

    response = await client.post("/v1/dev/session", json={"email": "bob@example.test"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = await client.get("/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    workspaces = me.json()["workspaces"]
    assert [(w["id"], w["role"]) for w in workspaces] == [(str(tenant_id), "owner")]


async def test_dev_options(client) -> None:
    response = await client.get("/v1/dev/options")
    assert response.status_code == 200
    assert response.json()["enabled"] is True
    assert response.json()["allow_signup"] is True


async def test_signup_disabled_blocks_unknown_email_but_allows_existing(
    admin_engine,
) -> None:
    await seed_user(admin_engine, "existing@example.test")
    settings = Settings(
        app_env="test",
        database_url=RUNTIME_URL,
        database_migration_url=MIGRATION_URL,
        auth_mode="dev",
        dev_session_secret="test-session-secret-not-for-production",
        dev_allow_signup=False,
        dev_seed=False,
    )
    application = create_app(settings)
    async with LifespanManager(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            blocked = await client.post("/v1/dev/session", json={"email": "new@example.test"})
            assert blocked.status_code == 403
            assert blocked.json()["type"] == "urn:secondbrain:problem:signup-disabled"

            allowed = await client.post("/v1/dev/session", json={"email": "existing@example.test"})
            assert allowed.status_code == 200


async def test_seed_dev_data_is_idempotent(admin_engine, settings) -> None:
    seeded_settings = settings.model_copy(
        update={"dev_seed": True, "dev_demo_email": "demo@secondbrain.test"}
    )
    await seed_dev_data(admin_engine, seeded_settings)
    await seed_dev_data(admin_engine, seeded_settings)
    async with admin_engine.connect() as conn:
        user_count = await conn.scalar(
            select(func.count()).select_from(users).where(users.c.email == "demo@secondbrain.test")
        )
        tenant_count = await conn.scalar(select(func.count()).select_from(tenants))
        membership_count = await conn.scalar(select(func.count()).select_from(memberships))
        doc_count = await conn.scalar(select(func.count()).select_from(documents))
    assert user_count == 1
    assert tenant_count == 2
    assert membership_count == 2
    assert doc_count == 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"app_env": "production", "auth_mode": "dev"},
        {
            "app_env": "test",
            "auth_mode": "clerk",
            "clerk_issuer": "https://clerk.example.test",
        },
    ],
)
def test_invalid_auth_settings_rejected(kwargs) -> None:
    with pytest.raises(ValueError):
        Settings(**kwargs)
