from __future__ import annotations

from sqlalchemy import select

from app.models import plan_catalog, user_billing
from tests.test_phase6_accounts import local_client, register

ADMIN_PASSWORD = 'root-admin-password-1'


async def _operator(local):
    login = await local.post(
        "/v1/auth/login",
        json={"email": "volker@kerkhoff.es", "password": "root-admin-password-1"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_plan_catalog_crud_and_pricing(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email="volker@kerkhoff.es",
        bootstrap_admin_password="root-admin-password-1",
    ) as (_app, local):
        operator = await _operator(local)
        regular = await register(local, "planner@example.test")
        regular_headers = {"Authorization": f"Bearer {regular.json()['access_token']}"}

        # Operators only.
        assert (await local.get("/v1/admin/plans", headers=regular_headers)).status_code == 403
        assert (await local.get("/v1/admin/plans")).status_code == 401

        listed = await local.get("/v1/admin/plans", headers=operator)
        assert listed.status_code == 200, listed.text
        plans = {item["id"]: item for item in listed.json()["items"]}
        assert {"free", "pro", "team", "socios-aspathi"} == set(plans)
        assert plans["free"]["monthly_price_usd"] == 0.0
        assert plans["free"]["yearly_price_usd"] == 0.0
        assert plans["free"]["yearly_savings_percent"] is None
        assert plans["pro"]["monthly_price_usd"] == 8.0
        assert plans["pro"]["yearly_price_usd"] == 80.0
        assert plans["pro"]["yearly_savings_percent"] == 16.7
        assert plans["pro"]["trial_days"] == 14
        assert plans["team"]["max_members"] == 25
        assert plans["free"]["assigned_tenants"] >= 1
        assert plans["team"]["assigned_tenants"] == 0
        assert [item["id"] for item in listed.json()["items"]] == [
            "free",
            "pro",
            "team",
            "socios-aspathi",
        ]

        # Create a new plan with its own limits and monthly/yearly prices.
        created = await local.post(
            "/v1/admin/plans",
            json={
                "id": "starter",
                "label": "Starter",
                "description": "Entry paid plan",
                "max_members": 3,
                "max_documents": 2000,
                "storage_bytes": 500_000_000,
                "monthly_price_usd": 5,
                "yearly_price_usd": 48,
                "trial_days": 7,
                "position": 1,
            },
            headers=operator,
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["id"] == "starter"
        assert body["label"] == "Starter"
        assert body["monthly_price_usd"] == 5.0
        assert body["yearly_price_usd"] == 48.0
        assert body["yearly_savings_percent"] == 20.0
        assert body["max_members"] == 3
        assert body["assigned_tenants"] == 0

        duplicate = await local.post(
            "/v1/admin/plans",
            json={
                "id": "starter",
                "label": "Again",
                "max_members": 1,
                "max_documents": 1,
                "storage_bytes": 1,
            },
            headers=operator,
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["type"].endswith("plan-exists")
        for bad_id in ("Bad Id", "x", "a_b"):
            invalid = await local.post(
                "/v1/admin/plans",
                json={
                    "id": bad_id,
                    "label": "Bad",
                    "max_members": 1,
                    "max_documents": 1,
                    "storage_bytes": 1,
                },
                headers=operator,
            )
            assert invalid.status_code == 422, bad_id
        negative = await local.post(
            "/v1/admin/plans",
            json={
                "id": "negative",
                "label": "Negative",
                "max_members": -1,
                "max_documents": 1,
                "storage_bytes": 1,
            },
            headers=operator,
        )
        assert negative.status_code == 422

        # Update prices and limits; the savings percentage follows the prices.
        updated = await local.patch(
            "/v1/admin/plans/starter",
            json={
                "monthly_price_usd": 6.5,
                "yearly_price_usd": 60,
                "max_members": 5,
                "max_documents": 3000,
                "storage_bytes": 750_000_000,
                "trial_days": 10,
            },
            headers=operator,
        )
        assert updated.status_code == 200, updated.text
        up = updated.json()
        assert up["monthly_price_usd"] == 6.5
        assert up["yearly_price_usd"] == 60.0
        assert up["yearly_savings_percent"] == 23.1
        assert up["max_members"] == 5
        assert up["max_documents"] == 3000
        assert up["storage_bytes"] == 750_000_000
        assert up["trial_days"] == 10

        partial = await local.patch(
            "/v1/admin/plans/starter",
            json={"label": "Starter Plus"},
            headers=operator,
        )
        assert partial.status_code == 200
        assert partial.json()["label"] == "Starter Plus"
        assert partial.json()["monthly_price_usd"] == 6.5
        empty = await local.patch(
            "/v1/admin/plans/starter", json={}, headers=operator
        )
        assert empty.status_code == 422
        unknown = await local.patch(
            "/v1/admin/plans/nope", json={"label": "Nope"}, headers=operator
        )
        assert unknown.status_code == 404

        # The fallback plan stays active and cannot be deleted.
        deactivate_free = await local.patch(
            "/v1/admin/plans/free", json={"is_active": False}, headers=operator
        )
        assert deactivate_free.status_code == 409
        assert deactivate_free.json()["type"].endswith("default-plan-locked")
        delete_free = await local.delete("/v1/admin/plans/free", headers=operator)
        assert delete_free.status_code == 409

        # Assign a workspace to the new plan and check its entitlements reflect the catalog.
        me = await local.get("/v1/me", headers=regular_headers)
        workspace_id = me.json()["workspaces"][0]["id"]
        assigned = await local.patch(
            f"/v1/admin/tenants/{workspace_id}",
            json={"plan": "starter"},
            headers=operator,
        )
        assert assigned.status_code == 200, assigned.text
        assigned_body = assigned.json()
        assert assigned_body["plan"] == "starter"
        assert assigned_body["plan_label"] == "Starter Plus"
        assert assigned_body["entitlements"]["max_members"] == 5
        assert assigned_body["entitlements"]["max_documents"] == 3000
        assert assigned_body["entitlements"]["monthly_price_usd"] == 6.5
        assert assigned_body["entitlements"]["yearly_price_usd"] == 60.0
        assert assigned_body["entitlements"]["storage_bytes"] == 750_000_000

        tenants = await local.get("/v1/admin/tenants", headers=operator)
        starter_row = next(
            item for item in tenants.json()["items"] if item["id"] == workspace_id
        )
        assert starter_row["plan_label"] == "Starter Plus"
        plan_usage = {
            item["id"]: item["assigned_tenants"]
            for item in (await local.get("/v1/admin/plans", headers=operator)).json()["items"]
        }
        assert plan_usage["starter"] == 1

        # Editing the plan limits affects existing tenants immediately.
        await local.patch(
            "/v1/admin/plans/starter",
            json={"max_documents": 1},
            headers=operator,
        )
        first = await local.post(
            f"/v1/workspaces/{workspace_id}/documents",
            json={"title": "One"},
            headers=regular_headers,
        )
        assert first.status_code == 201, first.text
        second = await local.post(
            f"/v1/workspaces/{workspace_id}/documents",
            json={"title": "Two"},
            headers=regular_headers,
        )
        assert second.status_code == 403
        assert second.json()["type"].endswith("plan-limit-reached")

        # A plan in use cannot be deleted; after moving the tenant away it can.
        in_use = await local.delete("/v1/admin/plans/starter", headers=operator)
        assert in_use.status_code == 409
        assert in_use.json()["type"].endswith("plan-in-use")
        moved = await local.patch(
            f"/v1/admin/tenants/{workspace_id}",
            json={"plan": "free"},
            headers=operator,
        )
        assert moved.status_code == 200
        assert moved.json()["plan"] == "free"
        deleted = await local.delete("/v1/admin/plans/starter", headers=operator)
        assert deleted.status_code == 204
        after = await local.get("/v1/admin/plans", headers=operator)
        assert "starter" not in {item["id"] for item in after.json()["items"]}
        missing = await local.delete("/v1/admin/plans/starter", headers=operator)
        assert missing.status_code == 404

        # Deactivating a plan hides it as active but existing tenants keep it.
        deactivate = await local.patch(
            "/v1/admin/plans/team", json={"is_active": False}, headers=operator
        )
        assert deactivate.status_code == 200
        assert deactivate.json()["is_active"] is False
        reactivate = await local.patch(
            "/v1/admin/plans/team", json={"is_active": True}, headers=operator
        )
        assert reactivate.status_code == 200
        assert reactivate.json()["is_active"] is True

        audit = await local.get("/v1/admin/audit?limit=50", headers=operator)
        actions = [item["action"] for item in audit.json()["items"]]
        assert "operator.plan_created" in actions
        assert "operator.plan_updated" in actions
        assert "operator.plan_deleted" in actions

    async with admin_engine.connect() as conn:
        ids = (await conn.execute(select(plan_catalog.c.id))).scalars().all()
        assert "starter" not in ids
        assert {"free", "pro", "team", "socios-aspathi"} <= set(ids)


async def test_plan_deletion_and_rename_do_not_break_unknown_tenant_plans(
    client, admin_engine
) -> None:
    async with local_client(
        bootstrap_admin_email="volker@kerkhoff.es",
        bootstrap_admin_password="root-admin-password-1",
    ) as (_app, local):
        operator = await _operator(local)
        regular = await register(local, "legacy@example.test")
        headers = {"Authorization": f"Bearer {regular.json()['access_token']}"}
        workspace_id = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0][
            "id"
        ]
        # A tenant referencing a plan that no longer exists falls back to the default plan.
        await local.patch(
            f"/v1/admin/tenants/{workspace_id}",
            json={"plan": "pro"},
            headers=operator,
        )
        assert (
            await local.delete("/v1/admin/plans/pro", headers=operator)
        ).status_code == 409
        # Simulate a stale plan id directly in the owner's billing row.
        from sqlalchemy import update

        owner_id = __import__("uuid").UUID(regular.json()["user"]["id"])
        async with admin_engine.begin() as conn:
            await conn.execute(
                update(user_billing)
                .where(user_billing.c.user_id == owner_id)
                .values(plan="removed-plan")
            )
        tenants_list = await local.get("/v1/admin/tenants", headers=operator)
        row = next(item for item in tenants_list.json()["items"] if item["id"] == workspace_id)
        assert row["plan"] == "free"
        assert row["plan_label"] == "Free"


async def test_plan_quota_changes_apply_to_every_user_on_the_plan(
    client, admin_engine
) -> None:
    from tests.test_phase6_accounts import bearer, register

    async with local_client(
        bootstrap_admin_email="volker@kerkhoff.es",
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (app, local):
        from tests.helpers import FakeStorage, api_upload

        app.state.s3_storage = FakeStorage()
        operator = await _operator(local)
        regular_a = await register(local, "quota-a@example.test")
        regular_b = await register(local, "quota-b@example.test")
        headers_a = bearer(regular_a.json()["access_token"])
        headers_b = bearer(regular_b.json()["access_token"])
        user_a = regular_a.json()["user"]["id"]
        user_b = regular_b.json()["user"]["id"]
        ws_a = (await local.get("/v1/me", headers=headers_a)).json()["workspaces"][0]["id"]
        ws_b = (await local.get("/v1/me", headers=headers_b)).json()["workspaces"][0]["id"]

        created = await local.post(
            "/v1/admin/plans",
            json={
                "id": "scale",
                "label": "Scale",
                "max_members": 2,
                "max_documents": 2,
                "storage_bytes": 100,
                "monthly_price_usd": 0,
                "yearly_price_usd": 0,
            },
            headers=operator,
        )
        assert created.status_code == 201, created.text

        for ws in (ws_a, ws_b):
            assigned = await local.patch(
                f"/v1/admin/tenants/{ws}",
                json={"plan": "scale"},
                headers=operator,
            )
            assert assigned.status_code == 200, assigned.text

        def entitlements_for_users(users_payload):
            return {
                item["email"]: item["entitlements"]
                for item in users_payload["items"]
                if item["email"] in {"quota-a@example.test", "quota-b@example.test"}
            }

        before = entitlements_for_users(
            (await local.get("/v1/admin/users?limit=50", headers=operator)).json()
        )
        for email in ("quota-a@example.test", "quota-b@example.test"):
            assert before[email]["max_members"] == 2
            assert before[email]["max_documents"] == 2
            assert before[email]["storage_bytes"] == 100

        for headers, ws in ((headers_a, ws_a), (headers_b, ws_b)):
            status = (await local.get(f"/v1/workspaces/{ws}/billing", headers=headers)).json()
            assert status["max_members"] == 2
            assert status["max_documents"] == 2
            assert status["storage_bytes"] == 100
            assert status["usage"]["pending_invitations"] == 0
            assert status["can_add_members"] is True

        # Each user can invite one person, then the shared plan limit is full.
        invited_a = await local.post(
            f"/v1/workspaces/{ws_a}/invitations",
            json={"email": "seat-a@example.test", "role": "member"},
            headers=headers_a,
        )
        assert invited_a.status_code == 201, invited_a.text
        full_a = (await local.get(f"/v1/workspaces/{ws_a}/billing", headers=headers_a)).json()
        assert full_a["usage"]["pending_invitations"] == 1
        assert full_a["can_add_members"] is False
        blocked_a = await local.post(
            f"/v1/workspaces/{ws_a}/invitations",
            json={"email": "seat-a2@example.test", "role": "member"},
            headers=headers_a,
        )
        assert blocked_a.status_code == 403
        assert blocked_a.json()["type"].endswith("plan-limit-reached")
        invited_b = await local.post(
            f"/v1/workspaces/{ws_b}/invitations",
            json={"email": "seat-b@example.test", "role": "member"},
            headers=headers_b,
        )
        assert invited_b.status_code == 201, invited_b.text
        blocked_b = await local.post(
            f"/v1/workspaces/{ws_b}/invitations",
            json={"email": "seat-b2@example.test", "role": "member"},
            headers=headers_b,
        )
        assert blocked_b.status_code == 403
        assert blocked_b.json()["type"].endswith("plan-limit-reached")

        # Editing the plan quota updates every user on the plan immediately.
        updated = await local.patch(
            "/v1/admin/plans/scale",
            json={
                "max_members": 5,
                "max_documents": 7,
                "storage_bytes": 500,
            },
            headers=operator,
        )
        assert updated.status_code == 200, updated.text

        after = entitlements_for_users(
            (await local.get("/v1/admin/users?limit=50", headers=operator)).json()
        )
        for email in ("quota-a@example.test", "quota-b@example.test"):
            assert after[email]["max_members"] == 5
            assert after[email]["max_documents"] == 7
            assert after[email]["storage_bytes"] == 500

        for headers, ws in ((headers_a, ws_a), (headers_b, ws_b)):
            status = (await local.get(f"/v1/workspaces/{ws}/billing", headers=headers)).json()
            assert status["max_members"] == 5
            assert status["max_documents"] == 7
            assert status["storage_bytes"] == 500

        # The raised limit immediately allows new invitations and uploads.
        allowed_a = await local.post(
            f"/v1/workspaces/{ws_a}/invitations",
            json={"email": "seat-a2@example.test", "role": "member"},
            headers=headers_a,
        )
        assert allowed_a.status_code == 201, allowed_a.text
        allowed_b = await local.post(
            f"/v1/workspaces/{ws_b}/invitations",
            json={"email": "seat-b@example.test", "role": "member"},
            headers=headers_b,
        )
        assert allowed_b.status_code == 201, allowed_b.text
        upload_b = await api_upload(
            local,
            f"/v1/workspaces/{ws_b}/attachments",
            headers_b,
            filename="quota.txt",
            data=b"x" * 500,
            content_type="text/plain",
        )
        assert upload_b.status_code == 201, upload_b.text
        over_b = await api_upload(
            local,
            f"/v1/workspaces/{ws_b}/attachments",
            headers_b,
            filename="over.txt",
            data=b"y",
            content_type="text/plain",
        )
        assert over_b.status_code == 409
        assert over_b.json()["type"].endswith("storage-quota-exceeded")

        # A lower quota is enforced right away for every user on the plan too.
        lowered = await local.patch(
            "/v1/admin/plans/scale",
            json={"max_members": 1, "max_documents": 0},
            headers=operator,
        )
        assert lowered.status_code == 200
        for headers, ws in ((headers_a, ws_a), (headers_b, ws_b)):
            status = (await local.get(f"/v1/workspaces/{ws}/billing", headers=headers)).json()
            assert status["max_members"] == 1
            assert status["can_add_members"] is False
            doc = await local.post(
                f"/v1/workspaces/{ws}/documents",
                json={"title": "Over quota"},
                headers=headers,
            )
            assert doc.status_code == 403
            assert doc.json()["type"].endswith("plan-limit-reached")
        # Cleanup: move both users back to the fallback plan and delete the test plan.
        for ws in (ws_a, ws_b):
            moved = await local.patch(
                f"/v1/admin/tenants/{ws}",
                json={"plan": "free"},
                headers=operator,
            )
            assert moved.status_code == 200, moved.text
        removed = await local.delete("/v1/admin/plans/scale", headers=operator)
        assert removed.status_code == 204, removed.text
        _ = (user_a, user_b, admin_engine, client)


async def test_billing_status_exposes_member_invite_allowance(client, admin_engine) -> None:
    from tests.test_phase6_accounts import bearer, register

    async with local_client(
        bootstrap_admin_email="volker@kerkhoff.es",
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (app, local):
        operator = await _operator(local)
        owner = await register(local, "invite-allowance@example.test")
        headers = bearer(owner.json()["access_token"])
        workspace = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]

        status = await local.get(f"/v1/workspaces/{workspace}/billing", headers=headers)
        assert status.status_code == 200, status.text
        body = status.json()
        # Free allows one member: the owner already fills that seat.
        assert body["max_members"] == 1
        assert body["usage"]["members"] == 1
        assert body["usage"]["pending_invitations"] == 0
        assert body["can_add_members"] is False
        blocked = await local.post(
            f"/v1/workspaces/{workspace}/invitations",
            json={"email": "first@example.test", "role": "member"},
            headers=headers,
        )
        assert blocked.status_code == 403

        assigned = await local.patch(
            f"/v1/admin/tenants/{workspace}",
            json={"plan": "team"},
            headers=operator,
        )
        assert assigned.status_code == 200, assigned.text
        allowed_status = (
            await local.get(f"/v1/workspaces/{workspace}/billing", headers=headers)
        ).json()
        assert allowed_status["max_members"] == 25
        assert allowed_status["can_add_members"] is True
        sent = await local.post(
            f"/v1/workspaces/{workspace}/invitations",
            json={"email": "first@example.test", "role": "member"},
            headers=headers,
        )
        assert sent.status_code == 201, sent.text
        after = (await local.get(f"/v1/workspaces/{workspace}/billing", headers=headers)).json()
        assert after["usage"]["pending_invitations"] == 1
        assert after["can_add_members"] is True
        _ = (app, admin_engine, client)
