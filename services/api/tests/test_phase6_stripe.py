from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from typing import Any
from urllib.parse import parse_qs

import httpx
from sqlalchemy import select, update

from app.models import audit_events, user_billing
from tests.test_phase6_accounts import bearer, local_client, register

ADMIN_EMAIL = "volker@kerkhoff.es"
ADMIN_PASSWORD = "very-strong-admin-pass-1"
WEBHOOK_SECRET = "whsec_test_secret_123"
STRIPE_KEY = "sk_test_fake_key_123"


def stripe_settings(**overrides) -> dict[str, Any]:
    values: dict[str, Any] = dict(
        stripe_secret_key=STRIPE_KEY,
        stripe_webhook_secret=WEBHOOK_SECRET,
        stripe_api_base_url="https://api.stripe.test",
        stripe_webhook_tolerance_seconds=300,
        app_base_url="https://sb-test.kerkhoff.es",
    )
    values.update(overrides)
    return values


class StripeRecorder:
    def __init__(self, response: dict[str, Any] | None = None) -> None:
        self.requests: list[dict[str, Any]] = []
        self.response = response or {
            "id": "cs_test_123",
            "url": "https://checkout.stripe.test/c/pay/cs_test_123",
        }
        self.status = 200

    def transport(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            body = request.content.decode()
            self.requests.append(
                {
                    "method": request.method,
                    "url": str(request.url),
                    "headers": dict(request.headers),
                    "form": parse_qs(body, keep_blank_values=True),
                }
            )
            return httpx.Response(
                self.status,
                json=self.response,
                headers={"content-type": "application/json"},
            )

        return httpx.MockTransport(handler)


def sign_stripe(payload: bytes, secret: str = WEBHOOK_SECRET, timestamp: int | None = None) -> str:
    ts = int(time.time()) if timestamp is None else timestamp
    signed = f"{ts}.".encode() + payload
    digest = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


async def login_admin(local) -> dict[str, str]:
    response = await local.post(
        "/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return bearer(response.json()["access_token"])


async def admin_workspace(local, headers: dict[str, str]) -> str:
    me = await local.get("/v1/me", headers=headers)
    return me.json()["workspaces"][0]["id"]


async def test_public_plans_and_billing_status(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
        **stripe_settings(),
    ) as (_app, local):
        owner = await register(local, "bill-owner@example.test")
        headers = bearer(owner.json()["access_token"])
        workspace = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]

        plans = await local.get("/v1/billing/plans", headers=headers)
        assert plans.status_code == 200, plans.text
        items = {item["id"]: item for item in plans.json()["items"]}
        assert set(items) == {"free", "pro", "team"}
        assert items["pro"]["monthly_price_usd"] == 8.0
        assert items["pro"]["yearly_price_usd"] == 80.0
        assert items["pro"]["yearly_savings_percent"] == 16.7
        assert items["team"]["monthly_price_usd"] == 20.0
        assert items["team"]["yearly_price_usd"] == 200.0
        assert items["free"]["yearly_savings_percent"] is None
        assert items["pro"]["max_members"] == 1
        assert items["team"]["trial_days"] == 14
        assert (await local.get("/v1/billing/plans")).status_code == 401

        status = await local.get(f"/v1/workspaces/{workspace}/billing", headers=headers)
        assert status.status_code == 200, status.text
        body = status.json()
        assert body["plan"] == "free"
        assert body["plan_label"] == "Free"
        assert body["subscription_status"] == "active"
        assert body["billing_interval"] is None
        assert body["has_stripe_customer"] is False
        assert body["has_stripe_subscription"] is False
        assert body["billing_configured"] is True
        assert body["can_manage"] is True
        assert body["monthly_price_usd"] == 0.0
        assert body["max_documents"] == 500

        # Billing status is visible to members but only owner/admin get can_manage.
        member = await register(local, "bill-member@example.test")
        member_id = member.json()["user"]["id"]
        async with admin_engine.begin() as conn:
            await conn.execute(
                __import__("sqlalchemy").text(
                    "insert into memberships (tenant_id, user_id, role, status) "
                    "values (:t, :u, 'member', 'active')"
                ),
                {"t": uuid.UUID(workspace), "u": uuid.UUID(member_id)},
            )
        member_status = await local.get(
            f"/v1/workspaces/{workspace}/billing", headers=bearer(member.json()["access_token"])
        )
        assert member_status.status_code == 200
        assert member_status.json()["can_manage"] is False
        other = await register(local, "bill-other@example.test")
        denied = await local.get(
            f"/v1/workspaces/{workspace}/billing", headers=bearer(other.json()["access_token"])
        )
        assert denied.status_code == 403


async def test_checkout_requires_configuration_role_and_valid_plan(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (app, local):
        operator = await login_admin(local)
        workspace = await admin_workspace(local, operator)
        app.state.stripe_transport = StripeRecorder().transport()

        # No Stripe secret key configured -> 503.
        unconfigured = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "pro", "interval": "month"},
            headers=operator,
        )
        assert unconfigured.status_code == 503
        assert unconfigured.json()["type"].endswith("billing-not-configured")

        # Configure Stripe for this app instance by replacing settings fields.
        app.state.settings.stripe_secret_key = STRIPE_KEY
        app.state.settings.stripe_api_base_url = "https://api.stripe.test"

        member = await register(local, "checkout-member@example.test")
        member_id = member.json()["user"]["id"]
        async with admin_engine.begin() as conn:
            await conn.execute(
                __import__("sqlalchemy").text(
                    "insert into memberships (tenant_id, user_id, role, status) "
                    "values (:t, :u, 'member', 'active')"
                ),
                {"t": uuid.UUID(workspace), "u": uuid.UUID(member_id)},
            )
        not_admin = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "pro", "interval": "month"},
            headers=bearer(member.json()["access_token"]),
        )
        assert not_admin.status_code == 403
        outsider = await register(local, "checkout-outsider@example.test")
        outside = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "pro", "interval": "month"},
            headers=bearer(outsider.json()["access_token"]),
        )
        assert outside.status_code == 403

        for payload in (
            {"plan": "nope", "interval": "month"},
            {"plan": "free", "interval": "month"},
            {"plan": "pro", "interval": "week"},
        ):
            bad = await local.post(
                f"/v1/workspaces/{workspace}/billing/checkout",
                json=payload,
                headers=operator,
            )
            assert bad.status_code == 422, (payload, bad.text)
        # An inactive plan cannot be purchased.
        await local.patch(
            "/v1/admin/plans/team", json={"is_active": False}, headers=operator
        )
        inactive = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "team", "interval": "month"},
            headers=operator,
        )
        assert inactive.status_code == 422
        await local.patch(
            "/v1/admin/plans/team", json={"is_active": True}, headers=operator
        )

        portal = await local.post(
            f"/v1/workspaces/{workspace}/billing/portal", headers=operator
        )
        assert portal.status_code == 409
        assert portal.json()["type"].endswith("no-billing-customer")


async def test_checkout_and_portal_call_stripe_with_catalog_prices(client, admin_engine) -> None:
    recorder = StripeRecorder()
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
        **stripe_settings(),
    ) as (app, local):
        app.state.stripe_transport = recorder.transport()
        operator = await login_admin(local)
        workspace = await admin_workspace(local, operator)
        operator_user_id = (await local.get("/v1/me", headers=operator)).json()["user"]["id"]

        monthly = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "pro", "interval": "month"},
            headers=operator,
        )
        assert monthly.status_code == 200, monthly.text
        assert monthly.json()["url"] == "https://checkout.stripe.test/c/pay/cs_test_123"
        assert len(recorder.requests) == 1
        request = recorder.requests[0]
        assert request["url"] == "https://api.stripe.test/v1/checkout/sessions"
        assert "Bearer sk_test_fake_key_123" in request["headers"]["authorization"]
        assert request["headers"]["stripe-version"]
        form = request["form"]
        assert form["mode"] == ["subscription"]
        assert form["client_reference_id"] == [operator_user_id]
        assert form["customer_email"] == [ADMIN_EMAIL]
        assert "customer" not in form
        assert form["line_items[0][price_data][currency]"] == ["usd"]
        assert form["line_items[0][price_data][unit_amount]"] == ["800"]
        assert form["line_items[0][price_data][recurring][interval]"] == ["month"]
        assert "Pro" in form["line_items[0][price_data][product_data][name]"][0]
        assert form["line_items[0][quantity]"] == ["1"]
        assert form["metadata[user_id]"] == [operator_user_id]
        assert "metadata[tenant_id]" not in form
        assert form["metadata[plan]"] == ["pro"]
        assert form["metadata[interval]"] == ["month"]
        assert form["subscription_data[metadata][user_id]"] == [operator_user_id]
        assert form["subscription_data[metadata][plan]"] == ["pro"]
        assert form["subscription_data[metadata][interval]"] == ["month"]
        assert form["subscription_data[trial_period_days]"] == ["14"]
        assert form["success_url"] == [
            f"https://sb-test.kerkhoff.es/app/{workspace}/settings?billing=success"
        ]
        assert form["cancel_url"] == [
            f"https://sb-test.kerkhoff.es/app/{workspace}/settings?billing=cancelled"
        ]

        yearly = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "team", "interval": "year"},
            headers=operator,
        )
        assert yearly.status_code == 200, yearly.text
        form = recorder.requests[1]["form"]
        assert form["line_items[0][price_data][unit_amount]"] == ["20000"]
        assert form["line_items[0][price_data][recurring][interval]"] == ["year"]
        assert form["metadata[plan]"] == ["team"]
        assert form["subscription_data[metadata][interval]"] == ["year"]
        assert form["subscription_data[trial_period_days]"] == ["14"]

        # Existing customers are reused and the trial is not offered twice.
        async with admin_engine.begin() as conn:
            await conn.execute(
                update(user_billing)
                .where(user_billing.c.user_id == uuid.UUID(operator_user_id))
                .values(stripe_customer_id="cus_existing", stripe_subscription_id="sub_old")
            )
        again = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "pro", "interval": "month"},
            headers=operator,
        )
        assert again.status_code == 200
        form = recorder.requests[2]["form"]
        assert form["customer"] == ["cus_existing"]
        assert "customer_email" not in form
        assert "subscription_data[trial_period_days]" not in form

        # Portal for a workspace with a customer.
        recorder.response = {"id": "bps_1", "url": "https://billing.stripe.test/p/session/bps_1"}
        portal = await local.post(
            f"/v1/workspaces/{workspace}/billing/portal", headers=operator
        )
        assert portal.status_code == 200, portal.text
        assert portal.json()["url"] == "https://billing.stripe.test/p/session/bps_1"
        portal_request = recorder.requests[3]
        assert portal_request["url"] == "https://api.stripe.test/v1/billing_portal/sessions"
        assert portal_request["form"]["customer"] == ["cus_existing"]
        assert portal_request["form"]["return_url"] == [
            f"https://sb-test.kerkhoff.es/app/{workspace}/settings"
        ]

        # Stripe errors are surfaced as 502 without leaking details beyond the message.
        recorder.status = 402
        recorder.response = {"error": {"message": "Your card was declined."}}
        failed = await local.post(
            f"/v1/workspaces/{workspace}/billing/checkout",
            json={"plan": "pro", "interval": "month"},
            headers=operator,
        )
        assert failed.status_code == 502
        assert failed.json()["type"].endswith("stripe-error")
        assert "declined" in failed.json()["detail"]

        # Billing status reflects the stored customer and billing mode.
        status = await local.get(f"/v1/workspaces/{workspace}/billing", headers=operator)
        body = status.json()
        assert body["has_stripe_customer"] is True
        assert body["has_stripe_subscription"] is True


async def test_stripe_webhook_signature_and_subscription_lifecycle(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
        **stripe_settings(),
    ) as (_app, local):
        operator = await login_admin(local)
        await admin_workspace(local, operator)
        free = await register(local, "free-plan@example.test")
        free_user_id = free.json()["user"]["id"]
        free_headers = bearer(free.json()["access_token"])
        free_workspace = (await local.get("/v1/me", headers=free_headers)).json()["workspaces"][0][
            "id"
        ]

        def send(
            event: dict[str, Any],
            *,
            signature: str | None = None,
            secret: str = WEBHOOK_SECRET,
        ):
            payload = json.dumps(event).encode()
            header = signature if signature is not None else sign_stripe(payload, secret=secret)
            return local.post(
                "/v1/webhooks/stripe",
                content=payload,
                headers={"stripe-signature": header, "content-type": "application/json"},
            )

        checkout_event = {
            "id": "evt_checkout_1",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_1",
                    "mode": "subscription",
                    "customer": "cus_123",
                    "subscription": "sub_123",
                    "client_reference_id": free_user_id,
                    "metadata": {
                        "user_id": free_user_id,
                        "plan": "team",
                        "interval": "year",
                    },
                }
            },
        }
        payload = json.dumps(checkout_event).encode()
        missing_sig = await local.post("/v1/webhooks/stripe", content=payload)
        assert missing_sig.status_code == 400
        bad_sig = await send(checkout_event, signature="t=1,v1=deadbeef")
        assert bad_sig.status_code == 400
        wrong_secret = await send(checkout_event, secret="whsec_wrong")
        assert wrong_secret.status_code == 400
        stale = await send(checkout_event, signature=sign_stripe(payload, timestamp=1000))
        assert stale.status_code == 400
        assert stale.json()["type"].endswith("signature-expired")

        # Webhook doesn't require user auth and applies the subscription.
        applied = await send(checkout_event)
        assert applied.status_code == 200, applied.text
        assert applied.json()["handled"] is True
        assert applied.json()["duplicate"] is False

        billing = (
            await local.get(f"/v1/workspaces/{free_workspace}/billing", headers=free_headers)
        ).json()
        assert billing["plan"] == "team"
        assert billing["plan_label"] == "Team"
        assert billing["subscription_status"] == "active"
        assert billing["billing_interval"] == "year"
        assert billing["has_stripe_customer"] is True
        assert billing["has_stripe_subscription"] is True
        assert billing["max_members"] == 25

        # Entitlements follow the new plan immediately.
        members = await local.get(
            f"/v1/workspaces/{free_workspace}/members", headers=free_headers
        )
        assert members.status_code == 200

        # Duplicate events are ignored.
        duplicate = await send(checkout_event)
        assert duplicate.status_code == 200
        assert duplicate.json()["duplicate"] is True
        assert duplicate.json()["handled"] is False

        # Subscription updated to trialing sets trial end and period end.
        trial_end = int(time.time()) + 14 * 86400
        period_end = int(time.time()) + 30 * 86400
        trialing = {
            "id": "evt_sub_1",
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "id": "sub_123",
                    "customer": "cus_123",
                    "status": "trialing",
                    "current_period_end": period_end,
                    "trial_end": trial_end,
                    "metadata": {
                        "user_id": free_user_id,
                        "plan": "team",
                        "interval": "year",
                    },
                }
            },
        }
        assert (await send(trialing)).status_code == 200
        billing = (
            await local.get(f"/v1/workspaces/{free_workspace}/billing", headers=free_headers)
        ).json()
        assert billing["subscription_status"] == "trialing"
        assert billing["trial_ends_at"] is not None
        assert billing["current_period_end"] is not None
        assert billing["trial_used"] is True

        # Past-due and failed invoice events mark the workspace as past due.
        past_due = {
            "id": "evt_sub_2",
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "id": "sub_123",
                    "customer": "cus_123",
                    "status": "past_due",
                    "metadata": {"user_id": free_user_id, "plan": "team", "interval": "year"},
                }
            },
        }
        assert (await send(past_due)).status_code == 200
        billing = (
            await local.get(f"/v1/workspaces/{free_workspace}/billing", headers=free_headers)
        ).json()
        assert billing["subscription_status"] == "past_due"
        failed_invoice = {
            "id": "evt_inv_1",
            "type": "invoice.payment_failed",
            "data": {"object": {"customer": "cus_123", "subscription": "sub_123"}},
        }
        assert (await send(failed_invoice)).status_code == 200
        paid_invoice = {
            "id": "evt_inv_2",
            "type": "invoice.paid",
            "data": {"object": {"customer": "cus_123", "subscription": "sub_123"}},
        }
        assert (await send(paid_invoice)).status_code == 200
        billing = (
            await local.get(f"/v1/workspaces/{free_workspace}/billing", headers=free_headers)
        ).json()
        assert billing["subscription_status"] == "active"

        # Deletion downgrades to the Free plan and clears subscription fields.
        deleted = {
            "id": "evt_sub_3",
            "type": "customer.subscription.deleted",
            "data": {
                "object": {
                    "id": "sub_123",
                    "customer": "cus_123",
                    "status": "canceled",
                    "metadata": {"user_id": free_user_id, "plan": "team", "interval": "year"},
                }
            },
        }
        assert (await send(deleted)).status_code == 200
        billing = (
            await local.get(f"/v1/workspaces/{free_workspace}/billing", headers=free_headers)
        ).json()
        assert billing["plan"] == "free"
        assert billing["subscription_status"] == "canceled"
        assert billing["has_stripe_subscription"] is False
        assert billing["billing_interval"] is None
        assert billing["max_members"] == 1
        assert billing["has_stripe_customer"] is True

        # Unknown events are acknowledged without changes.
        unknown = {
            "id": "evt_unknown_1",
            "type": "customer.created",
            "data": {"object": {"id": "cus_123"}},
        }
        response = await send(unknown)
        assert response.status_code == 200
        assert response.json()["handled"] is False

        async with admin_engine.connect() as conn:
            events = (
                (
                    await conn.execute(
                        select(audit_events.c.action).where(
                            audit_events.c.target_type == "user",
                            audit_events.c.target_id == free_user_id,
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert "billing.checkout_completed" in events
        assert "billing.subscription_synced" in events
        assert "billing.subscription_ended" in events
        _ = operator


async def test_webhook_ignores_when_not_configured(client, admin_engine) -> None:
    async with local_client() as (_app, local):
        payload = json.dumps({"id": "evt_x", "type": "customer.created"}).encode()
        response = await local.post(
            "/v1/webhooks/stripe",
            content=payload,
            headers={"stripe-signature": sign_stripe(payload)},
        )
        assert response.status_code == 503
        assert response.json()["type"].endswith("billing-not-configured")


async def test_webhook_event_ordering_keeps_trial_status(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
        **stripe_settings(),
    ) as (_app, local):
        operator = await login_admin(local)
        await admin_workspace(local, operator)
        owner = await register(local, "trial-order@example.test")
        headers = bearer(owner.json()["access_token"])
        workspace = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]

        def send(event: dict[str, Any]):
            payload = json.dumps(event).encode()
            return local.post(
                "/v1/webhooks/stripe",
                content=payload,
                headers={
                    "stripe-signature": sign_stripe(payload),
                    "content-type": "application/json",
                },
            )

        trialing = {
            "id": "evt_order_1",
            "type": "customer.subscription.created",
            "data": {
                "object": {
                    "id": "sub_order",
                    "customer": "cus_order",
                    "status": "trialing",
                    "trial_end": int(time.time()) + 7 * 86400,
                    "current_period_end": int(time.time()) + 7 * 86400,
                    "metadata": {"tenant_id": workspace, "plan": "pro", "interval": "month"},
                }
            },
        }
        assert (await send(trialing)).status_code == 200
        # A late checkout event must not overwrite the trialing status.
        checkout = {
            "id": "evt_order_2",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_order",
                    "mode": "subscription",
                    "customer": "cus_order",
                    "subscription": "sub_order",
                    "metadata": {"tenant_id": workspace, "plan": "pro", "interval": "month"},
                }
            },
        }
        assert (await send(checkout)).status_code == 200
        # A $0 trial invoice paid event must not flip a trial to active either.
        invoice = {
            "id": "evt_order_3",
            "type": "invoice.paid",
            "data": {"object": {"customer": "cus_order", "subscription": "sub_order"}},
        }
        assert (await send(invoice)).status_code == 200
        billing = (
            await local.get(f"/v1/workspaces/{workspace}/billing", headers=headers)
        ).json()
        assert billing["plan"] == "pro"
        assert billing["subscription_status"] == "trialing"
        assert billing["billing_interval"] == "month"
        assert billing["trial_ends_at"] is not None
        assert billing["has_stripe_subscription"] is True
