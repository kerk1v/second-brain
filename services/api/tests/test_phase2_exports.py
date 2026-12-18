from __future__ import annotations

import uuid

from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user


async def test_export_permissions_own_vs_workspace_and_viewer_denied(client, admin_engine) -> None:
    tenant_id = await seed_tenant(admin_engine, name="Export", slug=f"exp-{uuid.uuid4().hex[:8]}")
    owner = await seed_user(admin_engine, "exp-owner@example.test")
    member = await seed_user(admin_engine, "exp-member@example.test")
    viewer = await seed_user(admin_engine, "exp-viewer@example.test")
    await seed_membership(admin_engine, tenant_id, owner, "owner")
    await seed_membership(admin_engine, tenant_id, member, "member")
    await seed_membership(admin_engine, tenant_id, viewer, "viewer")

    owner_headers = await auth_headers(client, "exp-owner@example.test")
    member_headers = await auth_headers(client, "exp-member@example.test")
    viewer_headers = await auth_headers(client, "exp-viewer@example.test")
    base = f"/v1/workspaces/{tenant_id}"

    await client.post(f"{base}/documents", json={"title": "Owner note"}, headers=owner_headers)
    await client.post(f"{base}/documents", json={"title": "Member note"}, headers=member_headers)

    viewer_export = await client.get(f"{base}/export", headers=viewer_headers)
    assert viewer_export.status_code == 403

    member_export = await client.get(f"{base}/export", headers=member_headers)
    assert member_export.status_code == 200
    body = member_export.json()
    assert body["scope"] == "own"
    assert [d["title"] for d in body["documents"]] == ["Member note"]

    owner_export = await client.get(f"{base}/export", headers=owner_headers)
    assert owner_export.status_code == 200
    body = owner_export.json()
    assert body["scope"] == "workspace"
    assert sorted(d["title"] for d in body["documents"]) == ["Member note", "Owner note"]
    assert body["attachments"] == []
