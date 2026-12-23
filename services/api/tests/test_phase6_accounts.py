from __future__ import annotations

import re
from contextlib import asynccontextmanager

import httpx
from asgi_lifespan import LifespanManager
from sqlalchemy import select, update

from app.config import Settings
from app.main import create_app
from app.models import audit_events, user_billing
from tests.conftest import MIGRATION_URL, RUNTIME_URL, TEST_AI_KEY
from tests.helpers import FakeStorage, api_upload

TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")


def local_settings(**overrides) -> Settings:
    values: dict = dict(
        app_env="test",
        database_url=RUNTIME_URL,
        database_migration_url=MIGRATION_URL,
        auth_mode="local",
        dev_session_secret="test-session-secret-not-for-production",
        dev_seed=False,
        otel_exporter_otlp_endpoint=None,
        realtime_url="wss://realtime.test/realtime",
        realtime_secret="test-realtime-secret-not-for-production",
        realtime_ttl_seconds=900,
        ai_credential_encryption_key=TEST_AI_KEY,
        ai_credential_key_id="v1",
    )
    values.update(overrides)
    return Settings(**values)


@asynccontextmanager
async def local_client(**overrides):
    application = create_app(local_settings(**overrides))
    async with LifespanManager(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield application, client


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def register(client, email: str, password: str = "correct-horse-battery", name: str = "User"):
    return await client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "display_name": name},
    )


def token_from_email(text: str) -> str:
    match = TOKEN_RE.search(text)
    assert match, text
    return match.group(1)


async def set_tenant_plan(admin_engine, tenant_id, settings_dict: dict) -> None:
    """Set billing fields on the primary owner's user_billing row for testing."""
    from sqlalchemy import text as sql_text


    async with admin_engine.begin() as conn:
        owner_id = await conn.scalar(
            sql_text("select workspace_owner_id(:tid)"), {"tid": str(tenant_id)}
        )
        assert owner_id is not None
        row = (
            await conn.execute(
                select(user_billing).where(user_billing.c.user_id == owner_id)
            )
        ).mappings().first()
        if row is None:
            await conn.execute(
                user_billing.insert().values(user_id=owner_id, plan="free")
            )
        values = dict(settings_dict)
        allowed = {
            "plan",
            "subscription_status",
            "plan_source",
            "trial_ends_at",
            "trial_used",
            "feature_overrides",
        }
        payload = {k: v for k, v in values.items() if k in allowed}
        if payload:
            await conn.execute(
                update(user_billing)
                .where(user_billing.c.user_id == owner_id)
                .values(**payload)
            )


async def test_register_login_verify_and_validation(client, admin_engine) -> None:
    async with local_client() as (app, local):
        response = await register(local, "Alice@Example.test", name="Alice")
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["created"] is True
        assert body["user"]["email"] == "alice@example.test"
        assert body["user"]["email_verified"] is False
        token = body["access_token"]

        me = await local.get("/v1/me", headers=bearer(token))
        assert me.status_code == 200
        data = me.json()
        assert data["user"]["is_operator"] is False
        assert [w["role"] for w in data["workspaces"]] == ["owner"]
        assert data["workspaces"][0]["name"] == "Personal"

        # A verification email was sent through the configured sender.
        assert len(app.state.email_sender.sent) == 1
        email = app.state.email_sender.sent[0]
        assert email.to == "alice@example.test"
        assert "/verify-email?token=" in email.text
        verify_token = token_from_email(email.text)

        verified = await local.post(
            "/v1/auth/verify-email", json={"token": verify_token}
        )
        assert verified.status_code == 200
        assert verified.json()["status"] == "verified"
        reused = await local.post("/v1/auth/verify-email", json={"token": verify_token})
        assert reused.status_code == 400

        # Duplicate registration and weak passwords are rejected.
        duplicate = await register(local, "alice@example.test")
        assert duplicate.status_code == 409
        assert duplicate.json()["type"].endswith("email-in-use")
        weak = await register(local, "weak@example.test", password="short")
        assert weak.status_code == 422
        assert weak.json()["type"].endswith("weak-password")
        bad_email = await register(local, "not-an-email")
        assert bad_email.status_code == 422

        wrong = await local.post(
            "/v1/auth/login",
            json={"email": "alice@example.test", "password": "wrong-password"},
        )
        assert wrong.status_code == 401
        assert wrong.json()["type"].endswith("invalid-credentials")
        unknown = await local.post(
            "/v1/auth/login",
            json={"email": "nobody@example.test", "password": "correct-horse-battery"},
        )
        assert unknown.status_code == 401

        login = await local.post(
            "/v1/auth/login",
            json={"email": "ALICE@example.test", "password": "correct-horse-battery"},
        )
        assert login.status_code == 200, login.text
        assert login.json()["created"] is False
        assert login.json()["user"]["email_verified"] is True
        me2 = await local.get("/v1/me", headers=bearer(login.json()["access_token"]))
        assert me2.status_code == 200

        # Another user gets a separate personal workspace.
        second = await register(local, "bob@example.test")
        assert second.status_code == 201
        me_bob = await local.get("/v1/me", headers=bearer(second.json()["access_token"]))
        assert me_bob.json()["workspaces"][0]["id"] != data["workspaces"][0]["id"]
        assert len(app.state.email_sender.sent) == 2

    # Endpoints are hidden when local auth is not the configured mode.
    async with local_client(auth_mode="dev") as (_app, dev):
        options = await dev.get("/v1/auth/options")
        assert options.status_code == 200
        assert options.json()["enabled"] is False
        assert (await register(dev, "x@example.test")).status_code == 404


async def test_email_registration_is_unique_even_after_account_is_disabled(
    client, admin_engine
) -> None:
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    async with local_client(
        bootstrap_admin_email="volker@kerkhoff.es",
        bootstrap_admin_password="[redacted]",
    ) as (_app, local):
        created = await register(local, "Unique@Example.test", name="Unique")
        assert created.status_code == 201, created.text
        user_id = created.json()["user"]["id"]

        login = await local.post(
            "/v1/auth/login",
            json={"email": "VOLKER@kerkhoff.es", "password": "[redacted]"},
        )
        assert login.status_code == 200, login.text
        operator = bearer(login.json()["access_token"])

        # Disable the account (soft delete) and try to register the same email again.
        disabled = await local.patch(
            f"/v1/admin/users/{user_id}",
            json={"disabled": True},
            headers=operator,
        )
        assert disabled.status_code == 200, disabled.text
        again = await register(local, "unique@example.test", name="Again")
        assert again.status_code == 409, again.text
        assert again.json()["type"].endswith("email-in-use")
        again_upper = await register(local, "UNIQUE@EXAMPLE.TEST", name="Again")
        assert again_upper.status_code == 409, again_upper.text
        assert again_upper.json()["type"].endswith("email-in-use")

        # The database enforces case-insensitive uniqueness even outside the API.
        async with admin_engine.connect() as conn:
            index = await conn.scalar(
                text(
                    "select indexdef from pg_indexes "
                    "where schemaname = 'public' and indexname = 'users_email_lower_unique_idx'"
                )
            )
            count = await conn.scalar(
                text(
                    "select count(*) from users where lower(email) = 'unique@example.test'"
                )
            )
        assert index is not None and "UNIQUE" in index.upper()
        assert count == 1
        with_error = False
        try:
            async with admin_engine.begin() as conn:
                await conn.execute(
                    text(
                        "insert into users (id, email, display_name) "
                        "values (gen_random_uuid(), 'UNIQUE@Example.test', 'Dup')"
                    )
                )
        except IntegrityError:
            with_error = True
        assert with_error


async def test_lockout_password_reset_and_resend_verification(client, admin_engine) -> None:
    async with local_client() as (app, local):
        created = await register(local, "carol@example.test", password="initial-password-1")
        assert created.status_code == 201
        token = created.json()["access_token"]

        for _ in range(4):
            attempt = await local.post(
                "/v1/auth/login",
                json={"email": "carol@example.test", "password": "wrong-password-x"},
            )
            assert attempt.status_code == 401
        fifth = await local.post(
            "/v1/auth/login",
            json={"email": "carol@example.test", "password": "wrong-password-x"},
        )
        assert fifth.status_code == 401
        locked = await local.post(
            "/v1/auth/login",
            json={"email": "carol@example.test", "password": "initial-password-1"},
        )
        assert locked.status_code == 429
        assert locked.json()["type"].endswith("account-locked")
        assert int(locked.headers["retry-after"]) > 0

        # Forgot-password for a known and an unknown email both return 200.
        before = len(app.state.email_sender.sent)
        forgot = await local.post(
            "/v1/auth/forgot-password", json={"email": "carol@example.test"}
        )
        assert forgot.status_code == 200
        assert forgot.json()["status"] == "sent"
        unknown = await local.post(
            "/v1/auth/forgot-password", json={"email": "missing@example.test"}
        )
        assert unknown.status_code == 200
        assert len(app.state.email_sender.sent) == before + 1
        reset_email = app.state.email_sender.sent[-1]
        assert reset_email.to == "carol@example.test"
        assert "/reset-password?token=" in reset_email.text
        reset_token = token_from_email(reset_email.text)

        weak = await local.post(
            "/v1/auth/reset-password",
            json={"token": reset_token, "password": "short"},
        )
        assert weak.status_code == 422

        reset = await local.post(
            "/v1/auth/reset-password",
            json={"token": reset_token, "password": "brand-new-password-2"},
        )
        assert reset.status_code == 200, reset.text
        assert reset.json()["status"] == "reset"
        reused = await local.post(
            "/v1/auth/reset-password",
            json={"token": reset_token, "password": "another-password-3"},
        )
        assert reused.status_code == 400
        invalid = await local.post(
            "/v1/auth/reset-password",
            json={"token": "not-a-real-token-value", "password": "another-password-3"},
        )
        assert invalid.status_code == 400

        # Reset clears the lock and replaces the password.
        old = await local.post(
            "/v1/auth/login",
            json={"email": "carol@example.test", "password": "initial-password-1"},
        )
        assert old.status_code == 401
        new = await local.post(
            "/v1/auth/login",
            json={"email": "carol@example.test", "password": "brand-new-password-2"},
        )
        assert new.status_code == 200, new.text
        assert new.json()["user"]["email_verified"] is False
        # The password reset invalidated the session issued at registration.
        assert (await local.get("/v1/me", headers=bearer(token))).status_code == 401
        new_session = new.json()["access_token"]

        resend = await local.post(
            "/v1/auth/verify-email/resend", headers=bearer(new_session)
        )
        assert resend.status_code == 200
        assert resend.json()["status"] == "sent"
        assert len(app.state.email_sender.sent) == before + 2


async def test_members_invitations_roles_and_limits(client, admin_engine) -> None:
    async with local_client() as (app, local):
        owner = await register(local, "owner@example.test", name="Owner")
        owner_token = owner.json()["access_token"]
        me = await local.get("/v1/me", headers=bearer(owner_token))
        tenant_id = me.json()["workspaces"][0]["id"]
        base = f"/v1/workspaces/{tenant_id}"

        # Free plan allows a single member, so inviting fails until the plan allows it.
        blocked = await local.post(
            f"{base}/invitations",
            json={"email": "newbie@example.test", "role": "member"},
            headers=bearer(owner_token),
        )
        assert blocked.status_code == 403
        assert blocked.json()["type"].endswith("plan-limit-reached")

        await set_tenant_plan(admin_engine, tenant_id, {"plan": "team"})
        sent_before = len(app.state.email_sender.sent)
        invite = await local.post(
            f"{base}/invitations",
            json={"email": "Newbie@Example.test", "role": "member"},
            headers=bearer(owner_token),
        )
        assert invite.status_code == 201, invite.text
        invitation = invite.json()
        assert invitation["email"] == "newbie@example.test"
        assert invitation["status"] == "pending"
        assert len(app.state.email_sender.sent) == sent_before + 1
        invite_email = app.state.email_sender.sent[-1]
        assert invite_email.to == "newbie@example.test"
        assert "/invite?token=" in invite_email.text
        invite_token = token_from_email(invite_email.text)

        public = await local.get(f"/v1/invitations/{invite_token}")
        assert public.status_code == 200
        assert public.json()["email"] == "newbie@example.test"
        assert public.json()["role"] == "member"

        newbie = await register(local, "newbie@example.test", name="Newbie")
        newbie_token = newbie.json()["access_token"]
        wrong_user = await local.post(
            f"/v1/invitations/{invite_token}/accept", headers=bearer(owner_token)
        )
        assert wrong_user.status_code == 403
        assert wrong_user.json()["type"].endswith("invitation-email-mismatch")
        accepted = await local.post(
            f"/v1/invitations/{invite_token}/accept", headers=bearer(newbie_token)
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json() == {"tenant_id": tenant_id, "role": "member"}
        newbie_me = await local.get("/v1/me", headers=bearer(newbie_token))
        assert {w["id"]: w["role"] for w in newbie_me.json()["workspaces"]}[tenant_id] == "member"

        members = await local.get(f"{base}/members", headers=bearer(newbie_token))
        assert members.status_code == 200
        assert [m["email"] for m in members.json()] == [
            "owner@example.test",
            "newbie@example.test",
        ]

        # Members cannot manage; admins cannot touch owners; the last owner stays.
        denied = await local.patch(
            f"{base}/members/{newbie.json()['user']['id']}",
            json={"role": "admin"},
            headers=bearer(newbie_token),
        )
        assert denied.status_code == 403
        promoted = await local.patch(
            f"{base}/members/{newbie.json()['user']['id']}",
            json={"role": "admin"},
            headers=bearer(owner_token),
        )
        assert promoted.status_code == 200
        assert promoted.json()["role"] == "admin"
        owner_id = owner.json()["user"]["id"]
        admin_on_owner = await local.patch(
            f"{base}/members/{owner_id}", json={"role": "member"}, headers=bearer(newbie_token)
        )
        assert admin_on_owner.status_code == 403
        last_owner = await local.patch(
            f"{base}/members/{owner_id}",
            json={"role": "admin"},
            headers=bearer(owner_token),
        )
        assert last_owner.status_code == 409
        assert last_owner.json()["type"].endswith("last-owner")
        self_remove = await local.delete(
            f"{base}/members/{owner_id}", headers=bearer(owner_token)
        )
        assert self_remove.status_code == 409
        admin_remove_owner = await local.delete(
            f"{base}/members/{owner_id}", headers=bearer(newbie_token)
        )
        assert admin_remove_owner.status_code == 403

        # A pending invite can be revoked; expired/revoked tokens are unusable.
        invite2 = await local.post(
            f"{base}/invitations",
            json={"email": "eve@example.test", "role": "viewer"},
            headers=bearer(owner_token),
        )
        assert invite2.status_code == 201
        token2 = token_from_email(app.state.email_sender.sent[-1].text)
        listed = await local.get(f"{base}/invitations", headers=bearer(owner_token))
        assert [item["id"] for item in listed.json()["items"]] == [invite2.json()["id"]]
        revoked = await local.delete(
            f"{base}/invitations/{invite2.json()['id']}", headers=bearer(owner_token)
        )
        assert revoked.status_code == 204
        gone = await local.get(f"/v1/invitations/{token2}")
        assert gone.status_code == 404

        removed = await local.delete(
            f"{base}/members/{newbie.json()['user']['id']}", headers=bearer(owner_token)
        )
        assert removed.status_code == 204
        after_remove = await local.get(f"{base}/members", headers=bearer(owner_token))
        assert [m["email"] for m in after_remove.json()] == ["owner@example.test"]
        newbie_after = await local.get("/v1/me", headers=bearer(newbie_token))
        assert all(w["id"] != tenant_id for w in newbie_after.json()["workspaces"])

    async with admin_engine.connect() as conn:
        actions = (
            (await conn.execute(select(audit_events.c.action).where(
                audit_events.c.tenant_id == __import__("uuid").UUID(tenant_id)
            )))
            .scalars()
            .all()
        )
    assert "member.invited" in actions
    assert "invitation.accepted" in actions
    assert "member.role_changed" in actions
    assert "member.removed" in actions


async def test_operator_bootstrap_and_admin_console(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email="volker@kerkhoff.es",
        bootstrap_admin_password="very-strong-admin-pass-1",
    ) as (app, local):
        login = await local.post(
            "/v1/auth/login",
            json={"email": "volker@kerkhoff.es", "password": "very-strong-admin-pass-1"},
        )
        assert login.status_code == 200, login.text
        body = login.json()
        assert body["user"]["is_operator"] is True
        assert body["user"]["email_verified"] is True
        operator_token = body["access_token"]
        me = await local.get("/v1/me", headers=bearer(operator_token))
        assert me.json()["user"]["is_operator"] is True
        workspace_id = me.json()["workspaces"][0]["id"]

        # A regular user cannot reach /v1/admin.
        regular = await register(local, "regular@example.test")
        regular_token = regular.json()["access_token"]
        denied = await local.get("/v1/admin/tenants", headers=bearer(regular_token))
        assert denied.status_code == 403
        assert denied.json()["type"].endswith("operator-required")

        tenants_list = await local.get("/v1/admin/tenants", headers=bearer(operator_token))
        assert tenants_list.status_code == 200, tenants_list.text
        items = tenants_list.json()["items"]
        assert len(items) == 2
        mine = next(item for item in items if item["id"] == workspace_id)
        assert mine["plan"] == "free"
        assert mine["subscription_status"] == "active"
        assert mine["usage"]["members"] == 1
        assert mine["entitlements"]["max_members"] == 1
        assert mine["entitlements"]["max_documents"] == 500
        assert mine["owner_email"] == "volker@kerkhoff.es"
        assert mine["owner_name"] == "volker"
        other = next(item for item in items if item["id"] != workspace_id)
        assert other["owner_email"] == "regular@example.test"
        assert other["owner_name"] == "User"

        upgraded = await local.patch(
            f"/v1/admin/tenants/{workspace_id}",
            json={
                "plan": "team",
                "subscription_status": "trialing",
                "trial_ends_at": "2027-01-04T00:00:00Z",
                "overrides": {"max_members": 10, "max_documents": 1234},
            },
            headers=bearer(operator_token),
        )
        assert upgraded.status_code == 200, upgraded.text
        upgraded_body = upgraded.json()
        assert upgraded_body["plan"] == "team"
        assert upgraded_body["subscription_status"] == "trialing"
        assert upgraded_body["entitlements"]["max_members"] == 10
        assert upgraded_body["entitlements"]["max_documents"] == 1234
        assert upgraded_body["owner_email"] == "volker@kerkhoff.es"
        assert upgraded_body["owner_name"] == "volker"
        bad_plan = await local.patch(
            f"/v1/admin/tenants/{workspace_id}",
            json={"plan": "platinum"},
            headers=bearer(operator_token),
        )
        assert bad_plan.status_code == 422
        bad_override = await local.patch(
            f"/v1/admin/tenants/{workspace_id}",
            json={"overrides": {"nonsense": 3}},
            headers=bearer(operator_token),
        )
        assert bad_override.status_code == 422

        users_list = await local.get("/v1/admin/users", headers=bearer(operator_token))
        assert users_list.status_code == 200
        emails = {item["email"]: item for item in users_list.json()["items"]}
        assert emails["volker@kerkhoff.es"]["is_operator"] is True
        assert emails["regular@example.test"]["is_operator"] is False
        assert emails["regular@example.test"]["workspaces"] == 1

        operator_id = body["user"]["id"]
        self_disable = await local.patch(
            f"/v1/admin/users/{operator_id}",
            json={"disabled": True},
            headers=bearer(operator_token),
        )
        assert self_disable.status_code == 409
        self_demote = await local.patch(
            f"/v1/admin/users/{operator_id}",
            json={"is_operator": False},
            headers=bearer(operator_token),
        )
        assert self_demote.status_code == 409

        regular_id = regular.json()["user"]["id"]
        disabled = await local.patch(
            f"/v1/admin/users/{regular_id}",
            json={"disabled": True},
            headers=bearer(operator_token),
        )
        assert disabled.status_code == 200
        assert disabled.json()["deleted_at"] is not None
        blocked_login = await local.post(
            "/v1/auth/login",
            json={"email": "regular@example.test", "password": "correct-horse-battery"},
        )
        assert blocked_login.status_code == 401
        reactivated = await local.patch(
            f"/v1/admin/users/{regular_id}",
            json={"disabled": False},
            headers=bearer(operator_token),
        )
        assert reactivated.status_code == 200
        assert reactivated.json()["deleted_at"] is None
        login_again = await local.post(
            "/v1/auth/login",
            json={"email": "regular@example.test", "password": "correct-horse-battery"},
        )
        assert login_again.status_code == 200

        audit = await local.get("/v1/admin/audit", headers=bearer(operator_token))
        assert audit.status_code == 200
        actions = [item["action"] for item in audit.json()["items"]]
        assert "operator.tenant_updated" in actions
        assert "operator.user_updated" in actions


async def test_bootstrap_admin_does_not_seed_duplicate_workspaces_on_restart(
    client, admin_engine
) -> None:
    from sqlalchemy import func as sql_func

    from app.accounts.bootstrap import ensure_bootstrap_admin
    from app.models import audit_events, memberships, tenants

    async with local_client(
        bootstrap_admin_email="volker@kerkhoff.es",
        bootstrap_admin_password="[redacted]",
    ) as (app, local):
        login = await local.post(
            "/v1/auth/login",
            json={"email": "volker@kerkhoff.es", "password": "[redacted]"},
        )
        assert login.status_code == 200, login.text
        headers = bearer(login.json()["access_token"])
        user_id = login.json()["user"]["id"]
        first = (await local.get("/v1/me", headers=headers)).json()["workspaces"]
        assert len(first) == 1

        # Simulate API pod restarts: bootstrap runs at every startup.
        await ensure_bootstrap_admin(app.state.engine, app.state.settings)
        await ensure_bootstrap_admin(app.state.engine, app.state.settings)

        after = (await local.get("/v1/me", headers=headers)).json()["workspaces"]
        assert [w["id"] for w in after] == [first[0]["id"]]
        async with admin_engine.connect() as conn:
            owned = await conn.scalar(
                select(sql_func.count())
                .select_from(memberships)
                .where(
                    memberships.c.user_id == __import__("uuid").UUID(user_id),
                    memberships.c.role == "owner",
                    memberships.c.status == "active",
                )
            )
            workspace_rows = await conn.scalar(
                select(sql_func.count()).select_from(tenants)
            )
            bootstraps = await conn.scalar(
                select(sql_func.count())
                .select_from(audit_events)
                .where(audit_events.c.action == "operator.bootstrapped")
            )
        assert owned == 1
        assert workspace_rows == 1
        assert bootstraps == 1


async def test_plan_limits_for_documents_and_storage(client, admin_engine) -> None:
    async with local_client() as (app, local):
        app.state.s3_storage = FakeStorage()
        created = await register(local, "limited@example.test")
        token = created.json()["access_token"]
        me = await local.get("/v1/me", headers=bearer(token))
        tenant_id = me.json()["workspaces"][0]["id"]
        base = f"/v1/workspaces/{tenant_id}"
        await set_tenant_plan(
            admin_engine,
            tenant_id,
            {
                "plan": "free",
                "feature_overrides": {"max_documents": 1, "max_members": 5, "storage_bytes": 10},
            },
        )
        first = await local.post(
            f"{base}/documents", json={"title": "First"}, headers=bearer(token)
        )
        assert first.status_code == 201, first.text
        second = await local.post(
            f"{base}/documents", json={"title": "Second"}, headers=bearer(token)
        )
        assert second.status_code == 403
        assert second.json()["type"].endswith("plan-limit-reached")
        capture = await local.post(
            f"{base}/capture", json={"text": "captured thought"}, headers=bearer(token)
        )
        assert capture.status_code == 403
        assert capture.json()["type"].endswith("plan-limit-reached")

        over_quota = await api_upload(
            local,
            f"{base}/attachments",
            bearer(token),
            filename="note.txt",
            data=b"x" * 50,
            content_type="text/plain",
        )
        assert over_quota.status_code == 409
        assert over_quota.json()["type"].endswith("storage-quota-exceeded")

        # Team plan raises the document limit without touching existing data.
        await set_tenant_plan(
            admin_engine, tenant_id, {"plan": "team", "feature_overrides": {}}
        )
        after_upgrade = await local.post(
            f"{base}/documents", json={"title": "Third"}, headers=bearer(token)
        )
        assert after_upgrade.status_code == 201, after_upgrade.text


async def test_change_password_verifies_current_invalidates_sessions_and_audits(
    client, admin_engine
) -> None:
    async with local_client() as (app, local):
        created = await register(local, "dave@example.test", password="initial-password-1")
        assert created.status_code == 201
        old_token = created.json()["access_token"]
        old_headers = bearer(old_token)

        anonymous = await local.post(
            "/v1/auth/change-password",
            json={
                "current_password": "initial-password-1",
                "new_password": "second-password-2",
            },
        )
        assert anonymous.status_code == 401

        wrong_current = await local.post(
            "/v1/auth/change-password",
            json={
                "current_password": "not-the-password",
                "new_password": "second-password-2",
            },
            headers=old_headers,
        )
        assert wrong_current.status_code == 400
        assert wrong_current.json()["type"].endswith("invalid-current-password")
        assert (await local.get("/v1/me", headers=old_headers)).status_code == 200

        same = await local.post(
            "/v1/auth/change-password",
            json={
                "current_password": "initial-password-1",
                "new_password": "initial-password-1",
            },
            headers=old_headers,
        )
        assert same.status_code == 422
        assert same.json()["type"].endswith("password-unchanged")

        weak = await local.post(
            "/v1/auth/change-password",
            json={
                "current_password": "initial-password-1",
                "new_password": "short",
            },
            headers=old_headers,
        )
        assert weak.status_code == 422
        assert weak.json()["type"].endswith("weak-password")

        # A missing user field or empty password is rejected as a validation error.
        missing = await local.post(
            "/v1/auth/change-password",
            json={"current_password": "initial-password-1"},
            headers=old_headers,
        )
        assert missing.status_code == 422

        changed = await local.post(
            "/v1/auth/change-password",
            json={
                "current_password": "initial-password-1",
                "new_password": "second-password-2",
            },
            headers=old_headers,
        )
        assert changed.status_code == 200, changed.text
        body = changed.json()
        assert body["user"]["email"] == "dave@example.test"
        assert body["access_token"]
        assert body["access_token"] != old_token
        new_headers = bearer(body["access_token"])

        # The old session is invalidated immediately and the new one works.
        assert (await local.get("/v1/me", headers=old_headers)).status_code == 401
        assert (await local.get("/v1/me", headers=new_headers)).status_code == 200

        # Only the new password can sign in.
        old_login = await local.post(
            "/v1/auth/login",
            json={"email": "dave@example.test", "password": "initial-password-1"},
        )
        assert old_login.status_code == 401
        new_login = await local.post(
            "/v1/auth/login",
            json={"email": "dave@example.test", "password": "second-password-2"},
        )
        assert new_login.status_code == 200, new_login.text

        async with admin_engine.connect() as conn:
            actions = (
                await conn.execute(
                    select(audit_events.c.action).where(
                        audit_events.c.action == "user.password_changed"
                    )
                )
            ).scalars().all()
        assert actions == ["user.password_changed"]

        # A later email reset also invalidates sessions issued before it.
        reset_token = token_from_email(
            (await _issue_reset_email(local, app, "dave@example.test")).text
        )
        reset = await local.post(
            "/v1/auth/reset-password",
            json={"token": reset_token, "password": "third-password-3"},
        )
        assert reset.status_code == 200, reset.text
        assert (await local.get("/v1/me", headers=new_headers)).status_code == 401
        relogin = await local.post(
            "/v1/auth/login",
            json={"email": "dave@example.test", "password": "third-password-3"},
        )
        assert relogin.status_code == 200, relogin.text


async def _issue_reset_email(local, app, email: str):
    before = len(app.state.email_sender.sent)
    response = await local.post("/v1/auth/forgot-password", json={"email": email})
    assert response.status_code == 200, response.text
    assert len(app.state.email_sender.sent) == before + 1
    return app.state.email_sender.sent[-1]
