from __future__ import annotations

import uuid

from sqlalchemy import insert

from app.models import memberships, tenants
from tests.helpers import FakeStorage, api_upload
from tests.test_phase6_accounts import bearer, local_client, register

ADMIN_EMAIL = "volker@kerkhoff.es"
ADMIN_PASSWORD = "[redacted]"


async def _operator(local) -> dict[str, str]:
    login = await local.post(
        "/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert login.status_code == 200, login.text
    return bearer(login.json()["access_token"])


async def _add_workspace(admin_engine, user_id: uuid.UUID, name: str = "Second") -> str:
    tenant_id = uuid.uuid4()
    async with admin_engine.begin() as conn:
        await conn.execute(
            insert(tenants).values(
                id=tenant_id,
                slug=f"ws-{tenant_id.hex[:10]}",
                name=name,
                settings={},
            )
        )
        await conn.execute(
            insert(memberships).values(
                tenant_id=tenant_id,
                user_id=user_id,
                role="owner",
                status="active",
            )
        )
    return str(tenant_id)


async def test_plan_applies_to_sum_of_all_owned_workspaces(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (app, local):
        app.state.s3_storage = FakeStorage()
        operator = await _operator(local)
        registered = await register(local, "scope@example.test", name="Scope Owner")
        headers = bearer(registered.json()["access_token"])
        user_id = uuid.UUID(registered.json()["user"]["id"])
        primary = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]
        second = await _add_workspace(admin_engine, user_id, name="Second")

        # Plan assignment on one owned workspace changes the user's plan for all.
        assigned = await local.patch(
            f"/v1/admin/tenants/{primary}",
            json={
                "plan": "free",
                "reason": "Scope test",
                "overrides": {
                    "max_documents": 1,
                    "max_members": 2,
                    "storage_bytes": 10,
                },
            },
            headers=operator,
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["plan"] == "free"
        status = await local.get(f"/v1/workspaces/{second}/billing", headers=headers)
        assert status.status_code == 200, status.text
        body = status.json()
        assert body["plan"] == "free"
        assert body["owned_workspaces"] == 2
        # Distinct people across both workspaces: only the owner so far.
        assert body["usage"]["members"] == 1
        assert body["can_manage"] is True
        assert body["owner_email"] == "scope@example.test"
        assert body["owner_name"] == "Scope Owner"
        assert body["max_documents"] == 1

        # Document limit counts the sum of both owned workspaces.
        first_doc = await local.post(
            f"/v1/workspaces/{primary}/documents",
            json={"title": "First"},
            headers=headers,
        )
        assert first_doc.status_code == 201, first_doc.text
        blocked = await local.post(
            f"/v1/workspaces/{second}/documents",
            json={"title": "Second"},
            headers=headers,
        )
        assert blocked.status_code == 403
        assert blocked.json()["type"].endswith("plan-limit-reached")

        # Storage usage and quota also sum across owned workspaces.
        first_upload = await api_upload(
            local,
            f"/v1/workspaces/{primary}/attachments",
            headers,
            filename="a.txt",
            data=b"123456",
            content_type="text/plain",
        )
        assert first_upload.status_code == 201, first_upload.text
        over_quota = await api_upload(
            local,
            f"/v1/workspaces/{second}/attachments",
            headers,
            filename="b.txt",
            data=b"12345",
            content_type="text/plain",
        )
        assert over_quota.status_code == 409
        assert over_quota.json()["type"].endswith("storage-quota-exceeded")

        # Member limit counts distinct people across all owned workspaces.
        # One member (the owner) + one pending invitation reaches the limit of 2.
        invite = await local.post(
            f"/v1/workspaces/{second}/invitations",
            json={"email": "new-member@example.test", "role": "member"},
            headers=headers,
        )
        assert invite.status_code == 201, invite.text
        second_invite = await local.post(
            f"/v1/workspaces/{primary}/invitations",
            json={"email": "another-member@example.test", "role": "member"},
            headers=headers,
        )
        assert second_invite.status_code == 403
        assert second_invite.json()["type"].endswith("plan-limit-reached")

        # Raising the plan through either workspace applies everywhere.
        upgraded = await local.patch(
            f"/v1/admin/tenants/{second}",
            json={
                "plan": "team",
                "overrides": {
                    "max_documents": None,
                    "max_members": None,
                    "storage_bytes": None,
                },
            },
            headers=operator,
        )
        assert upgraded.status_code == 200, upgraded.text
        for workspace in (primary, second):
            billing = await local.get(
                f"/v1/workspaces/{workspace}/billing", headers=headers
            )
            assert billing.status_code == 200
            assert billing.json()["plan"] == "team"
            assert billing.json()["max_documents"] == 50_000
        allowed = await local.post(
            f"/v1/workspaces/{second}/documents",
            json={"title": "Now allowed"},
            headers=headers,
        )
        assert allowed.status_code == 201, allowed.text

        # The admin workspace list identifies the owner and both workspaces.
        tenants_list = await local.get("/v1/admin/tenants", headers=operator)
        assert tenants_list.status_code == 200
        owned = [
            item
            for item in tenants_list.json()["items"]
            if item["owner_email"] == "scope@example.test"
        ]
        assert {item["id"] for item in owned} == {primary, second}
        assert all(item["owner_name"] == "Scope Owner" for item in owned)
        assert all(item["plan"] == "team" for item in owned)


async def test_only_the_workspace_owner_can_manage_the_user_plan(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (app, local):
        operator = await _operator(local)
        owner = await register(local, "real-owner@example.test", name="Real Owner")
        owner_headers = bearer(owner.json()["access_token"])
        workspace = (await local.get("/v1/me", headers=owner_headers)).json()["workspaces"][0][
            "id"
        ]
        admin_user = await register(local, "workspace-admin@example.test", name="Workspace Admin")
        admin_headers = bearer(admin_user.json()["access_token"])
        async with admin_engine.begin() as conn:
            await conn.execute(
                insert(memberships).values(
                    tenant_id=uuid.UUID(workspace),
                    user_id=uuid.UUID(admin_user.json()["user"]["id"]),
                    role="admin",
                    status="active",
                )
            )
        await local.patch(
            f"/v1/admin/tenants/{workspace}",
            json={"plan": "pro"},
            headers=operator,
        )

        # The admin member sees the owner's plan but cannot change it.
        admin_status = await local.get(
            f"/v1/workspaces/{workspace}/billing", headers=admin_headers
        )
        assert admin_status.status_code == 200
        assert admin_status.json()["plan"] == "pro"
        assert admin_status.json()["can_manage"] is False
        assert admin_status.json()["owner_email"] == "real-owner@example.test"
        denied_checkout = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "pro", "interval": "month"},
            headers=admin_headers,
        )
        assert denied_checkout.status_code == 403
        assert denied_checkout.json()["type"].endswith("workspace-owner-required")
        denied_activate = await local.post(
            f"/v1/workspaces/{workspace}/billing/activate",
            json={"plan": "free"},
            headers=admin_headers,
        )
        assert denied_activate.status_code == 403
        assert denied_activate.json()["type"].endswith("workspace-owner-required")

        # The owner can activate a free plan and it persists on their user row.
        owner_status = await local.get(
            f"/v1/workspaces/{workspace}/billing", headers=owner_headers
        )
        assert owner_status.json()["can_manage"] is True
        activated = await local.post(
            f"/v1/workspaces/{workspace}/billing/activate",
            json={"plan": "free"},
            headers=owner_headers,
        )
        assert activated.status_code == 200, activated.text
        after = await local.get(
            f"/v1/workspaces/{workspace}/billing", headers=owner_headers
        )
        assert after.json()["plan"] == "free"


async def test_admin_assigns_plan_on_the_user_not_a_workspace(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (_app, local):
        operator = await _operator(local)
        registered = await register(local, "plan-owner@example.test", name="Plan Owner")
        headers = bearer(registered.json()["access_token"])
        user_id = registered.json()["user"]["id"]
        primary = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]
        second = await _add_workspace(admin_engine, uuid.UUID(user_id), name="Second")

        listed = await local.get(
            "/v1/admin/users", params={"q": "plan-owner@example.test"}, headers=operator
        )
        assert listed.status_code == 200, listed.text
        item = listed.json()["items"][0]
        assert item["id"] == user_id
        assert item["plan"] == "free"
        assert item["plan_label"] == "Free"
        assert item["owned_workspaces"] == 2
        assert item["usage"]["members"] == 1
        assert item["entitlements"]["max_documents"] == 500

        # The operator assigns the plan to the user, not to an individual workspace.
        updated = await local.patch(
            f"/v1/admin/users/{user_id}",
            json={"plan": "team", "reason": "Upgrade for owner"},
            headers=operator,
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["plan"] == "team"
        assert body["plan_label"] == "Team"
        assert body["plan_source"] == "operator"
        assert body["owned_workspaces"] == 2
        assert body["entitlements"]["max_documents"] == 50_000

        # Both owned workspaces immediately reflect the user's plan.
        for workspace in (primary, second):
            billing = await local.get(
                f"/v1/workspaces/{workspace}/billing", headers=headers
            )
            assert billing.status_code == 200, billing.text
            assert billing.json()["plan"] == "team"
            assert billing.json()["owner_id"] == user_id
            assert billing.json()["owned_workspaces"] == 2
            assert billing.json()["can_manage"] is True

        tenants_list = await local.get("/v1/admin/tenants", headers=operator)
        owned = [
            tenant
            for tenant in tenants_list.json()["items"]
            if tenant["owner_id"] == user_id
        ]
        assert {tenant["id"] for tenant in owned} == {primary, second}
        assert all(tenant["plan"] == "team" for tenant in owned)

        audit = await local.get("/v1/admin/audit?limit=100", headers=operator)
        assigned = [
            event
            for event in audit.json()["items"]
            if event["action"] == "operator.plan_assigned"
            and event["target_type"] == "user"
            and event["target_id"] == user_id
        ]
        assert assigned
        assert assigned[0]["metadata"]["plan"] == "team"
        assert assigned[0]["metadata"]["reason"] == "Upgrade for owner"

        invalid = await local.patch(
            f"/v1/admin/users/{user_id}",
            json={"plan": "does-not-exist"},
            headers=operator,
        )
        assert invalid.status_code == 422
        assert invalid.json()["type"].endswith("invalid-plan")

        not_operator = await local.patch(
            f"/v1/admin/users/{user_id}",
            json={"plan": "free"},
            headers=headers,
        )
        assert not_operator.status_code == 403
        assert not_operator.json()["type"].endswith("operator-required")
