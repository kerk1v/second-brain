from __future__ import annotations

import base64
import json
import time

import httpx
import pytest
from asgi_lifespan import LifespanManager
from sqlalchemy import select

from app.config import Settings
from app.main import create_app
from app.models import memberships, tenants, users, webhook_events
from tests.conftest import sign_svix_headers

WEBHOOK_SECRET = "whsec_" + base64.b64encode(b"test-webhook-secret-key").decode()


@pytest.fixture
def webhook_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"clerk_webhook_secret": WEBHOOK_SECRET})


@pytest.fixture
async def webhook_client(webhook_settings: Settings):
    application = create_app(webhook_settings)
    async with LifespanManager(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            yield client


async def _post_event(
    client, event: dict, msg_id: str | None = None, *, timestamp: str | None = None
):
    body = json.dumps(event, separators=(",", ":")).encode()
    msg_id = msg_id or event["id"]
    timestamp = timestamp or str(int(time.time()))
    headers = sign_svix_headers(WEBHOOK_SECRET, msg_id, body, timestamp)
    return await client.post("/v1/webhooks/clerk", content=body, headers=headers)


def _user_event(event_id: str, event_type: str, clerk_user_id: str, email: str) -> dict:
    return {
        "id": event_id,
        "type": event_type,
        "data": {
            "id": clerk_user_id,
            "first_name": "Ada",
            "last_name": "Lovelace",
            "username": None,
            "primary_email_address_id": f"em_{clerk_user_id}",
            "email_addresses": [{"id": f"em_{clerk_user_id}", "email_address": email}],
        },
    }


def _org_event(event_id: str, event_type: str, org_id: str, name: str = "Research Lab") -> dict:
    return {
        "id": event_id,
        "type": event_type,
        "data": {"id": org_id, "name": name, "slug": "research-lab"},
    }


def _membership_event(event_id: str, event_type: str, org_id: str, user_id: str, role: str) -> dict:
    return {
        "id": event_id,
        "type": event_type,
        "data": {
            "organization": {"id": org_id},
            "public_user_data": {"user_id": user_id},
            "role": role,
        },
    }


async def test_clerk_webhook_syncs_users_organizations_and_memberships(
    webhook_client, admin_engine
) -> None:
    client = webhook_client
    r = await _post_event(
        client, _user_event("evt_1", "user.created", "user_1", "ada@example.test")
    )
    assert r.status_code == 200 and r.json() == {"status": "processed"}
    r = await _post_event(client, _org_event("evt_2", "organization.created", "org_1"))
    assert r.status_code == 200

    r = await _post_event(
        client,
        _membership_event(
            "evt_3", "organizationMembership.created", "org_1", "user_1", "org:admin"
        ),
    )
    assert r.status_code == 200

    async with admin_engine.connect() as conn:
        user_row = (
            (await conn.execute(select(users).where(users.c.clerk_user_id == "user_1")))
            .mappings()
            .one()
        )
        tenant_row = (
            (await conn.execute(select(tenants).where(tenants.c.clerk_org_id == "org_1")))
            .mappings()
            .one()
        )
        membership = (
            (
                await conn.execute(
                    select(memberships).where(
                        memberships.c.tenant_id == tenant_row["id"],
                        memberships.c.user_id == user_row["id"],
                    )
                )
            )
            .mappings()
            .one()
        )
    assert user_row["email"] == "ada@example.test"
    assert user_row["display_name"] == "Ada Lovelace"
    assert tenant_row["name"] == "Research Lab"
    assert membership["role"] == "owner"
    assert membership["status"] == "active"

    duplicate = await _post_event(
        client,
        _membership_event(
            "evt_3", "organizationMembership.created", "org_1", "user_1", "org:admin"
        ),
    )
    assert duplicate.status_code == 200
    assert duplicate.json() == {"status": "duplicate"}

    # Second user joins as member; second admin becomes admin (owner already exists).
    await _post_event(client, _user_event("evt_4", "user.created", "user_2", "grace@example.test"))
    await _post_event(
        client,
        _membership_event(
            "evt_5", "organizationMembership.created", "org_1", "user_2", "org:member"
        ),
    )
    await _post_event(
        client,
        _membership_event(
            "evt_6", "organizationMembership.updated", "org_1", "user_2", "org:admin"
        ),
    )
    async with admin_engine.connect() as conn:
        user2_id = await conn.scalar(select(users.c.id).where(users.c.clerk_user_id == "user_2"))
        tenant_id = await conn.scalar(select(tenants.c.id).where(tenants.c.clerk_org_id == "org_1"))
        role2 = await conn.scalar(
            select(memberships.c.role).where(
                memberships.c.tenant_id == tenant_id, memberships.c.user_id == user2_id
            )
        )
    assert role2 == "admin"

    # User update and delete.
    updated = _user_event("evt_7", "user.updated", "user_2", "grace.hopper@example.test")
    updated["data"]["first_name"] = "Grace"
    updated["data"]["last_name"] = "Hopper"
    assert (await _post_event(client, updated)).status_code == 200
    async with admin_engine.connect() as conn:
        u2 = (
            (await conn.execute(select(users).where(users.c.clerk_user_id == "user_2")))
            .mappings()
            .one()
        )
    assert u2["email"] == "grace.hopper@example.test"
    assert u2["display_name"] == "Grace Hopper"

    # Membership removal marks removed, not deletes.
    assert (
        await _post_event(
            client,
            _membership_event(
                "evt_8", "organizationMembership.deleted", "org_1", "user_2", "org:admin"
            ),
        )
    ).status_code == 200
    async with admin_engine.connect() as conn:
        status2 = await conn.scalar(
            select(memberships.c.status).where(
                memberships.c.tenant_id == tenant_id, memberships.c.user_id == user2_id
            )
        )
    assert status2 == "removed"

    # Organization deletion soft-deletes tenant and marks memberships removed.
    assert (
        await _post_event(client, _org_event("evt_9", "organization.deleted", "org_1"))
    ).status_code == 200
    async with admin_engine.connect() as conn:
        deleted_at = await conn.scalar(
            select(tenants.c.deleted_at).where(tenants.c.id == tenant_id)
        )
        statuses = (
            (
                await conn.execute(
                    select(memberships.c.status).where(memberships.c.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        )
    assert deleted_at is not None
    assert set(statuses) == {"removed"}

    # User delete soft-deletes.
    assert (
        await _post_event(
            client, _user_event("evt_10", "user.deleted", "user_2", "grace.hopper@example.test")
        )
    ).status_code == 200
    async with admin_engine.connect() as conn:
        deleted_user = await conn.scalar(select(users.c.deleted_at).where(users.c.id == user2_id))
    assert deleted_user is not None


async def test_webhook_rejects_invalid_signature(client, webhook_settings) -> None:
    # `client` fixture uses settings without webhook secret; build one with the secret.
    application = create_app(webhook_settings)
    async with LifespanManager(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as webhook_client:
            body = json.dumps(
                _user_event("evt_bad", "user.created", "user_x", "x@example.test")
            ).encode()
            headers = sign_svix_headers(WEBHOOK_SECRET, "evt_bad", body, str(int(time.time())))
            headers["svix-signature"] = "v1,invalid"
            response = await webhook_client.post(
                "/v1/webhooks/clerk", content=body, headers=headers
            )
            assert response.status_code == 400
            assert response.json()["type"] == "urn:secondbrain:problem:invalid-webhook-signature"


async def test_webhook_not_configured_returns_503(client) -> None:
    response = await client.post("/v1/webhooks/clerk", content=b"{}")
    assert response.status_code == 503
    assert response.json()["type"] == "urn:secondbrain:problem:webhook-not-configured"


async def test_webhook_retries_after_entity_not_synced(webhook_client, admin_engine) -> None:
    client = webhook_client
    event = _membership_event(
        "evt_early", "organizationMembership.created", "org_9", "user_9", "org:admin"
    )
    early = await _post_event(client, event)
    assert early.status_code == 503
    assert early.json()["type"] == "urn:secondbrain:problem:entity-not-synced"
    async with admin_engine.connect() as conn:
        stored = await conn.scalar(
            select(webhook_events.c.event_id).where(webhook_events.c.event_id == "evt_early")
        )
    assert stored is None

    assert (
        await _post_event(
            client, _user_event("evt_u9", "user.created", "user_9", "nine@example.test")
        )
    ).status_code == 200
    assert (
        await _post_event(client, _org_event("evt_o9", "organization.created", "org_9", "Nine"))
    ).status_code == 200
    retry = await _post_event(client, event)
    assert retry.status_code == 200
    assert retry.json() == {"status": "processed"}
