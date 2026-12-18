from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import update

from app.models import memberships, tenants
from tests.helpers import (
    auth_headers,
    seed_document,
    seed_membership,
    seed_tenant,
    seed_user,
)


async def _setup(admin_engine):
    tenant = await seed_tenant(admin_engine, name="Auth Workspace", slug="auth-ws")
    owner = await seed_user(admin_engine, "owner@example.test")
    admin = await seed_user(admin_engine, "admin@example.test")
    member = await seed_user(admin_engine, "member@example.test")
    viewer = await seed_user(admin_engine, "viewer@example.test")
    outsider = await seed_user(admin_engine, "outsider@example.test")
    await seed_membership(admin_engine, tenant, owner, "owner")
    await seed_membership(admin_engine, tenant, admin, "admin")
    await seed_membership(admin_engine, tenant, member, "member")
    await seed_membership(admin_engine, tenant, viewer, "viewer")
    doc = await seed_document(admin_engine, tenant, owner, title="Auth doc")
    return {
        "tenant": tenant,
        "owner": owner,
        "admin": admin,
        "member": member,
        "viewer": viewer,
        "outsider": outsider,
        "doc": doc,
    }


async def test_role_matrix_for_document_reads_and_writes(client, admin_engine) -> None:
    ids = await _setup(admin_engine)
    tenant = ids["tenant"]
    base = f"/v1/workspaces/{tenant}/documents"

    for email in (
        "owner@example.test",
        "admin@example.test",
        "member@example.test",
        "viewer@example.test",
    ):
        headers = await auth_headers(client, email)
        listed = await client.get(base, headers=headers)
        assert listed.status_code == 200, (email, listed.text)
        fetched = await client.get(f"{base}/{ids['doc']}", headers=headers)
        assert fetched.status_code == 200, (email, fetched.text)

    viewer_headers = await auth_headers(client, "viewer@example.test")
    assert (
        await client.post(base, json={"title": "nope"}, headers=viewer_headers)
    ).status_code == 403
    assert (
        await client.patch(
            f"{base}/{ids['doc']}",
            json={"title": "nope", "expected_version": 1},
            headers=viewer_headers,
        )
    ).status_code == 403
    assert (await client.delete(f"{base}/{ids['doc']}", headers=viewer_headers)).status_code == 403
    assert (await client.post(base, json={"title": "nope"}, headers=viewer_headers)).json()[
        "type"
    ] == "urn:secondbrain:problem:insufficient-role"

    member_headers = await auth_headers(client, "member@example.test")
    created = await client.post(base, json={"title": "Member note"}, headers=member_headers)
    assert created.status_code == 201
    doc_id = created.json()["id"]
    patched = await client.patch(
        f"{base}/{doc_id}",
        json={"title": "Member note edited", "expected_version": 1},
        headers=member_headers,
    )
    assert patched.status_code == 200
    assert (await client.delete(f"{base}/{doc_id}", headers=member_headers)).status_code == 204

    for email in ("owner@example.test", "admin@example.test"):
        headers = await auth_headers(client, email)
        r = await client.post(base, json={"title": f"{email} note"}, headers=headers)
        assert r.status_code == 201


async def test_outsider_cannot_access_workspace_or_documents(client, admin_engine) -> None:
    ids = await _setup(admin_engine)
    tenant = ids["tenant"]
    base = f"/v1/workspaces/{tenant}/documents"
    headers = await auth_headers(client, "outsider@example.test")

    me = await client.get("/v1/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["workspaces"] == []

    for response in (
        await client.get(base, headers=headers),
        await client.get(f"{base}/{ids['doc']}", headers=headers),
        await client.post(base, json={"title": "x"}, headers=headers),
        await client.patch(
            f"{base}/{ids['doc']}", json={"title": "x", "expected_version": 1}, headers=headers
        ),
        await client.delete(f"{base}/{ids['doc']}", headers=headers),
    ):
        assert response.status_code == 403
        assert response.json()["type"] == "urn:secondbrain:problem:workspace-access-denied"


async def test_removed_membership_is_denied(client, admin_engine) -> None:
    ids = await _setup(admin_engine)
    headers = await auth_headers(client, "member@example.test")
    async with admin_engine.begin() as conn:
        await conn.execute(
            update(memberships)
            .where(
                memberships.c.tenant_id == ids["tenant"],
                memberships.c.user_id == ids["member"],
            )
            .values(status="removed")
        )
    response = await client.get(f"/v1/workspaces/{ids['tenant']}/documents", headers=headers)
    assert response.status_code == 403
    me = await client.get("/v1/me", headers=headers)
    assert me.json()["workspaces"] == []


async def test_deleted_tenant_is_denied(client, admin_engine) -> None:
    ids = await _setup(admin_engine)
    headers = await auth_headers(client, "owner@example.test")
    async with admin_engine.begin() as conn:
        await conn.execute(
            update(tenants)
            .where(tenants.c.id == ids["tenant"])
            .values(deleted_at=datetime.now(UTC))
        )
    response = await client.get(f"/v1/workspaces/{ids['tenant']}/documents", headers=headers)
    assert response.status_code == 403
