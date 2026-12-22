from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text, update

from app.models import plan_catalog, plan_grants, user_billing, users
from tests.test_phase6_accounts import bearer, local_client, register

ADMIN_EMAIL = "volker@kerkhoff.es"
ADMIN_PASSWORD = "[redacted]"


@pytest.fixture(autouse=True)
async def restore_plan_catalog(admin_engine):
    yield
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "delete from plan_catalog "
                "where id not in ('free', 'pro', 'team', 'socios-aspathi')"
            )
        )
        await conn.execute(
            text(
                """
                update plan_catalog
                   set label = 'Socios ASPATHI',
                       description = 'Invitation-only plan for designated ASPATHI members.',
                       max_members = 25,
                       max_documents = 50000,
                       storage_bytes = 53687091200,
                       monthly_price_usd = 0,
                       yearly_price_usd = 0,
                       trial_days = 0,
                       is_active = true,
                       position = 3,
                       access_policy = 'granted'
                 where id = 'socios-aspathi'
                """
            )
        )


async def login_operator(local) -> dict[str, str]:
    response = await local.post(
        "/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return bearer(response.json()["access_token"])


async def user_headers(local, email: str) -> tuple[dict[str, str], str]:
    registered = await register(local, email)
    assert registered.status_code == 201, registered.text
    headers = bearer(registered.json()["access_token"])
    workspace = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]
    return headers, workspace


async def test_plan_access_policy_crud_validation_and_default_guard(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (_app, local):
        operator = await login_operator(local)

        listed = await local.get("/v1/admin/plans", headers=operator)
        assert listed.status_code == 200, listed.text
        plans = {item["id"]: item for item in listed.json()["items"]}
        assert {"free", "pro", "team", "socios-aspathi"} <= set(plans)
        assert plans["free"]["access_policy"] == "public"
        assert plans["pro"]["access_policy"] == "public"
        async with admin_engine.connect() as conn:
            row = (
                await conn.execute(
                    select(plan_catalog).where(plan_catalog.c.id == "socios-aspathi")
                )
            ).mappings().one()
        assert row["label"] == "Socios ASPATHI"
        assert row["access_policy"] == "granted"

        created = await local.post(
            "/v1/admin/plans",
            json={
                "id": "starter-promo",
                "label": "Starter promo",
                "max_members": 2,
                "max_documents": 1000,
                "storage_bytes": 100 * 1024 * 1024,
                "access_policy": "admin_only",
            },
            headers=operator,
        )
        assert created.status_code == 201, created.text
        assert created.json()["access_policy"] == "admin_only"

        invalid = await local.post(
            "/v1/admin/plans",
            json={
                "id": "bad-policy",
                "label": "Bad policy",
                "max_members": 1,
                "max_documents": 10,
                "storage_bytes": 10,
                "access_policy": "everyone",
            },
            headers=operator,
        )
        assert invalid.status_code == 422

        patched = await local.patch(
            "/v1/admin/plans/starter-promo",
            json={"access_policy": "granted"},
            headers=operator,
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["access_policy"] == "granted"

        # The Free fallback plan must stay public.
        free_locked = await local.patch(
            "/v1/admin/plans/free",
            json={"access_policy": "admin_only"},
            headers=operator,
        )
        assert free_locked.status_code == 409
        assert free_locked.json()["type"].endswith("default-plan-locked")
        free_granted = await local.patch(
            "/v1/admin/plans/free",
            json={"access_policy": "granted"},
            headers=operator,
        )
        assert free_granted.status_code == 409

        audit = await local.get("/v1/admin/audit?limit=50", headers=operator)
        created_audit = [
            item for item in audit.json()["items"] if item["action"] == "operator.plan_created"
        ]
        assert any(item["metadata"].get("access_policy") == "admin_only" for item in created_audit)


async def test_public_plans_hide_admin_only_and_ungranted_plans(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (_app, local):
        operator = await login_operator(local)
        headers, _workspace = await user_headers(local, "plans-regular@example.test")
        granted_headers, _granted_ws = await user_headers(local, "plans-granted@example.test")

        created = await local.post(
            "/v1/admin/plans",
            json={
                "id": "partner-promo",
                "label": "Partner promo",
                "max_members": 2,
                "max_documents": 1000,
                "storage_bytes": 100 * 1024 * 1024,
                "access_policy": "admin_only",
            },
            headers=operator,
        )
        assert created.status_code == 201, created.text

        regular = await local.get("/v1/billing/plans", headers=headers)
        assert regular.status_code == 200, regular.text
        ids = {item["id"] for item in regular.json()["items"]}
        assert {"free", "pro", "team"} <= ids
        assert "partner-promo" not in ids
        assert "socios-aspathi" not in ids
        assert all(item["access_policy"] == "public" for item in regular.json()["items"])

        # Operators still see every plan in the admin list.
        admin_ids = {
            item["id"]
            for item in (await local.get("/v1/admin/plans", headers=operator)).json()["items"]
        }
        assert {"partner-promo", "socios-aspathi"} <= admin_ids

        # Designate the second user for Socios ASPATHI by e-mail.
        grant = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"email": "plans-granted@example.test", "reason": "Founding member"},
            headers=operator,
        )
        assert grant.status_code == 201, grant.text
        assert grant.json()["email"] == "plans-granted@example.test"
        assert grant.json()["active"] is True

        granted = await local.get("/v1/billing/plans", headers=granted_headers)
        granted_items = {item["id"]: item for item in granted.json()["items"]}
        assert "socios-aspathi" in granted_items
        assert granted_items["socios-aspathi"]["eligible"] is True
        assert granted_items["socios-aspathi"]["access_policy"] == "granted"
        assert "partner-promo" not in granted_items

        # The non-designated user still does not see it.
        still_hidden = {
            item["id"]
            for item in (await local.get("/v1/billing/plans", headers=headers)).json()["items"]
        }
        assert "socios-aspathi" not in still_hidden


async def test_checkout_and_activate_enforce_policy_and_grants(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (app, local):
        operator = await login_operator(local)
        headers, workspace = await user_headers(local, "policy-user@example.test")
        granted_headers, granted_ws = await user_headers(local, "policy-granted@example.test")
        app.state.settings.stripe_secret_key = "[redacted]"
        app.state.settings.stripe_api_base_url = "https://api.stripe.test"

        await local.post(
            "/v1/admin/plans",
            json={
                "id": "partner-promo",
                "label": "Partner promo",
                "max_members": 2,
                "max_documents": 1000,
                "storage_bytes": 100 * 1024 * 1024,
                "access_policy": "admin_only",
            },
            headers=operator,
        )

        # admin_only cannot be checked out or activated by workspace users.
        for endpoint, body in (
            ("checkout", {"plan": "partner-promo", "interval": "month"}),
            ("activate", {"plan": "partner-promo"}),
        ):
            denied = await local.post(
                f"/v1/workspaces/{workspace}/billing/{endpoint}",
                json=body,
                headers=headers,
            )
            assert denied.status_code == 403, (endpoint, denied.text)
            assert denied.json()["type"].endswith("plan-admin-only"), endpoint

        # granted plans require an active designation.
        for endpoint, body in (
            ("checkout", {"plan": "socios-aspathi", "interval": "month"}),
            ("activate", {"plan": "socios-aspathi"}),
        ):
            denied = await local.post(
                f"/v1/workspaces/{workspace}/billing/{endpoint}",
                json=body,
                headers=headers,
            )
            assert denied.status_code == 403, (endpoint, denied.text)
            assert denied.json()["type"].endswith("plan-grant-required"), endpoint

        # Designate the granted user and activate the zero-price granted plan.
        grant = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"email": "policy-granted@example.test", "reason": "Member"},
            headers=operator,
        )
        assert grant.status_code == 201, grant.text
        activated = await local.post(
            f"/v1/workspaces/{granted_ws}/billing/activate",
            json={"plan": "socios-aspathi"},
            headers=granted_headers,
        )
        assert activated.status_code == 200, activated.text
        assert activated.json()["plan"] == "socios-aspathi"
        status = await local.get(
            f"/v1/workspaces/{granted_ws}/billing", headers=granted_headers
        )
        assert status.status_code == 200
        assert status.json()["plan"] == "socios-aspathi"
        assert status.json()["plan_label"] == "Socios ASPATHI"
        assert status.json()["access_policy"] == "granted"

        # A priced granted plan uses Checkout after the grant check.
        priced = await local.patch(
            "/v1/admin/plans/socios-aspathi",
            json={"monthly_price_usd": 15, "yearly_price_usd": 150},
            headers=operator,
        )
        assert priced.status_code == 200, priced.text
        not_purchasable = await local.post(
            f"/v1/workspaces/{granted_ws}/billing/activate",
            json={"plan": "socios-aspathi"},
            headers=granted_headers,
        )
        assert not_purchasable.status_code == 422
        assert not_purchasable.json()["type"].endswith("plan-requires-checkout")

        # The ungranted user is still denied at checkout.
        denied_checkout = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "socios-aspathi", "interval": "month"},
            headers=headers,
        )
        assert denied_checkout.status_code == 403
        assert denied_checkout.json()["type"].endswith("plan-grant-required")

        audit = await local.get("/v1/admin/audit?limit=50", headers=operator)
        actions = [item["action"] for item in audit.json()["items"]]
        assert "billing.plan_activated" in actions

        # Operator assignment of an admin_only plan applies without Stripe.
        assigned = await local.patch(
            f"/v1/admin/tenants/{workspace}",
            json={"plan": "partner-promo", "reason": "Partner onboarding"},
            headers=operator,
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["plan"] == "partner-promo"
        async with admin_engine.connect() as conn:
            billing_row = (
                await conn.execute(
                    select(user_billing.c.plan, user_billing.c.plan_source)
                    .select_from(user_billing.join(users, users.c.id == user_billing.c.user_id))
                    .where(users.c.email == "policy-user@example.test")
                )
            ).mappings().one()
        assert billing_row["plan"] == "partner-promo"
        assert billing_row["plan_source"] == "operator"
        audit = await local.get("/v1/admin/audit?limit=100", headers=operator)
        assigned_events = [
            item for item in audit.json()["items"] if item["action"] == "operator.plan_assigned"
        ]
        assert assigned_events
        assert assigned_events[0]["metadata"].get("reason") == "Partner onboarding"


async def test_operator_grant_crud_revocation_expiry_and_audit(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (_app, local):
        operator = await login_operator(local)
        regular_headers, _ = await user_headers(local, "grant-target@example.test")
        other_headers, _ = await user_headers(local, "grant-other@example.test")

        # Operator-only endpoints.
        assert (
            await local.get("/v1/admin/plans/socios-aspathi/grants", headers=regular_headers)
        ).status_code == 403
        assert (await local.get("/v1/admin/plans/socios-aspathi/grants")).status_code == 401

        missing_user = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"email": "nobody@example.test", "reason": "Nope"},
            headers=operator,
        )
        assert missing_user.status_code == 404
        assert missing_user.json()["type"].endswith("user-not-found")

        missing_reason = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"email": "grant-target@example.test", "reason": ""},
            headers=operator,
        )
        assert missing_reason.status_code == 422

        unknown_plan = await local.post(
            "/v1/admin/plans/nope/grants",
            json={"email": "grant-target@example.test", "reason": "Nope"},
            headers=operator,
        )
        assert unknown_plan.status_code == 404

        created = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"email": "grant-target@example.test", "reason": "Board member"},
            headers=operator,
        )
        assert created.status_code == 201, created.text
        grant = created.json()
        assert grant["reason"] == "Board member"
        assert grant["plan_id"] == "socios-aspathi"

        duplicate = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"email": "grant-target@example.test", "reason": "Again"},
            headers=operator,
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["type"].endswith("grant-exists")

        listed = await local.get("/v1/admin/plans/socios-aspathi/grants", headers=operator)
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()["items"]] == [grant["id"]]

        # Designate by user id as well.
        me_other = await local.get("/v1/me", headers=other_headers)
        other_id = me_other.json()["user"]["id"]
        by_id = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"user_id": other_id, "reason": "By id"},
            headers=operator,
        )
        assert by_id.status_code == 201, by_id.text

        # Revoking stops eligibility and hides the plan again.
        revoked = await local.delete(
            f"/v1/admin/plans/socios-aspathi/grants/{grant['id']}", headers=operator
        )
        assert revoked.status_code == 204
        after_revoke = await local.get("/v1/billing/plans", headers=regular_headers)
        assert "socios-aspathi" not in {
            item["id"] for item in after_revoke.json()["items"]
        }
        missing_grant = await local.delete(
            f"/v1/admin/plans/socios-aspathi/grants/{grant['id']}", headers=operator
        )
        assert missing_grant.status_code == 404

        # Expired grants behave like revoked grants.
        other_grant_id = by_id.json()["id"]
        async with admin_engine.begin() as conn:
            await conn.execute(
                update(plan_grants)
                .where(plan_grants.c.id == uuid.UUID(other_grant_id))
                .values(
                    expires_at=datetime.now(UTC) - timedelta(days=1)
                )
            )
        expired_plans = await local.get("/v1/billing/plans", headers=other_headers)
        assert "socios-aspathi" not in {item["id"] for item in expired_plans.json()["items"]}
        other_workspace = (
            await local.get("/v1/me", headers=other_headers)
        ).json()["workspaces"][0]["id"]
        expired_activate = await local.post(
            f"/v1/workspaces/{other_workspace}/billing/activate",
            json={"plan": "socios-aspathi"},
            headers=other_headers,
        )
        assert expired_activate.status_code == 403
        assert expired_activate.json()["type"].endswith("plan-grant-required")

        # An expired active grant can be replaced by a fresh designation.
        renewed = await local.post(
            "/v1/admin/plans/socios-aspathi/grants",
            json={"email": "grant-other@example.test", "reason": "Renewed"},
            headers=operator,
        )
        assert renewed.status_code == 201, renewed.text

        audit = await local.get("/v1/admin/audit?limit=100", headers=operator)
        actions = [item["action"] for item in audit.json()["items"]]
        assert "operator.plan_grant_created" in actions
        assert "operator.plan_grant_revoked" in actions


async def test_plan_grants_table_and_policy_column_exist(admin_engine) -> None:
    async with admin_engine.connect() as conn:
        policy = await conn.scalar(
            text("select access_policy from plan_catalog where id = 'socios-aspathi'")
        )
        assert policy == "granted"
        count = await conn.scalar(text("select count(*) from plan_grants"))
        assert count >= 0
