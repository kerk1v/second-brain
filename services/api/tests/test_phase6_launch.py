from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import audit_events
from tests.test_phase6_accounts import bearer, local_client, register

ADMIN_EMAIL = "volker@kerkhoff.es"
ADMIN_PASSWORD = "very-strong-admin-pass-1"


async def login(local, email: str, password: str) -> dict[str, str]:
    response = await local.post("/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return bearer(response.json()["access_token"])


def bootstrap_client(**overrides):
    return local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
        **overrides,
    )


async def test_onboarding_progress_and_dismissal(client, admin_engine) -> None:
    async with bootstrap_client() as (_app, local):
        owner = await register(local, "onboard@example.test")
        headers = bearer(owner.json()["access_token"])
        workspace = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]

        initial = await local.get(f"/v1/workspaces/{workspace}/onboarding", headers=headers)
        assert initial.status_code == 200, initial.text
        assert initial.json() == {
            "has_document": False,
            "has_pinned": False,
            "member_count": 1,
            "ai_configured": False,
            "dismissed": False,
        }

        created = await local.post(
            f"/v1/workspaces/{workspace}/documents",
            json={"title": "First"},
            headers=headers,
        )
        assert created.status_code == 201
        doc_id = created.json()["id"]
        pin = await local.put(
            f"/v1/workspaces/{workspace}/documents/{doc_id}/pin", headers=headers
        )
        assert pin.status_code in (200, 204)
        after = (await local.get(f"/v1/workspaces/{workspace}/onboarding", headers=headers)).json()
        assert after["has_document"] is True
        assert after["has_pinned"] is True

        dismissed = await local.put(
            f"/v1/workspaces/{workspace}/preferences",
            json={"onboarding_dismissed": True},
            headers=headers,
        )
        assert dismissed.status_code == 200
        assert dismissed.json()["onboarding_dismissed"] is True
        stored = await local.get(f"/v1/workspaces/{workspace}/onboarding", headers=headers)
        assert stored.json()["dismissed"] is True
        prefs = await local.get(f"/v1/workspaces/{workspace}/preferences", headers=headers)
        assert prefs.json()["onboarding_dismissed"] is True
        assert prefs.json()["locale"] is None
        bad_locale = await local.put(
            f"/v1/workspaces/{workspace}/preferences",
            json={"locale": "xx"},
            headers=headers,
        )
        assert bad_locale.status_code == 422
        good_locale = await local.put(
            f"/v1/workspaces/{workspace}/preferences",
            json={"locale": "de"},
            headers=headers,
        )
        assert good_locale.status_code == 200
        assert good_locale.json()["locale"] == "de"


async def test_support_ticket_round_trip_with_admin_reply(client, admin_engine) -> None:
    async with bootstrap_client() as (_app, local):
        operator = await login(local, ADMIN_EMAIL, ADMIN_PASSWORD)
        member = await register(local, "support-user@example.test", name="Sofia")
        user_headers = bearer(member.json()["access_token"])
        workspace = (await local.get("/v1/me", headers=user_headers)).json()["workspaces"][0]["id"]
        base = f"/v1/workspaces/{workspace}/support"

        empty = await local.get(f"{base}/tickets", headers=user_headers)
        assert empty.status_code == 200
        assert empty.json()["items"] == []

        for payload in ({"subject": "", "body": "x"}, {"subject": "x", "body": "   "}):
            bad = await local.post(f"{base}/tickets", json=payload, headers=user_headers)
            assert bad.status_code == 422

        created = await local.post(
            f"{base}/tickets",
            json={"subject": "  Can't attach images  ", "body": "Upload fails on mobile."},
            headers=user_headers,
        )
        assert created.status_code == 201, created.text
        ticket = created.json()
        ticket_id = ticket["ticket"]["id"]
        assert ticket["ticket"]["subject"] == "Can't attach images"
        assert ticket["ticket"]["status"] == "open"
        assert ticket["ticket"]["message_count"] == 1
        assert ticket["messages"][0]["author_role"] == "user"
        assert ticket["messages"][0]["author_name"] == "Sofia"

        listing = await local.get(f"{base}/tickets", headers=user_headers)
        assert [item["id"] for item in listing.json()["items"]] == [ticket_id]

        # Another user in the same workspace cannot see or reply to the ticket.
        other = await register(local, "support-other@example.test")
        other_headers = bearer(other.json()["access_token"])
        other_ws = (await local.get("/v1/me", headers=other_headers)).json()["workspaces"][0]["id"]
        cross = await local.get(
            f"/v1/workspaces/{workspace}/support/tickets/{ticket_id}", headers=other_headers
        )
        assert cross.status_code in (403, 404)
        # A viewer cannot open tickets.
        viewer = await register(local, "support-viewer@example.test")
        viewer_id = viewer.json()["user"]["id"]
        async with admin_engine.begin() as conn:
            from sqlalchemy import text

            await conn.execute(
                text(
                    "insert into memberships (tenant_id, user_id, role, status) "
                    "values (:t, :u, 'viewer', 'active')"
                ),
                {"t": uuid.UUID(workspace), "u": uuid.UUID(viewer_id)},
            )
        viewer_headers = bearer(viewer.json()["access_token"])
        denied = await local.post(
            f"{base}/tickets",
            json={"subject": "Hi", "body": "Need help"},
            headers=viewer_headers,
        )
        assert denied.status_code == 403

        # Regular users cannot reach the admin support inbox.
        denied_admin = await local.get("/v1/admin/support/tickets", headers=user_headers)
        assert denied_admin.status_code == 403

        admin_list = await local.get("/v1/admin/support/tickets", headers=operator)
        assert admin_list.status_code == 200, admin_list.text
        rows = admin_list.json()["items"]
        row = next(item for item in rows if item["id"] == ticket_id)
        assert row["user_email"] == "support-user@example.test"
        assert row["tenant_name"] == "Personal"
        assert row["status"] == "open"

        filtered = await local.get("/v1/admin/support/tickets?status=closed", headers=operator)
        assert all(item["status"] == "closed" for item in filtered.json()["items"])

        detail = await local.get(f"/v1/admin/support/tickets/{ticket_id}", headers=operator)
        assert detail.status_code == 200
        assert len(detail.json()["messages"]) == 1

        reply = await local.post(
            f"/v1/admin/support/tickets/{ticket_id}/replies",
            json={"body": "Can you send the device model?"},
            headers=operator,
        )
        assert reply.status_code == 200, reply.text
        reply_body = reply.json()
        assert reply_body["ticket"]["status"] == "answered"
        assert [m["author_role"] for m in reply_body["messages"]] == ["user", "support"]
        assert reply_body["messages"][1]["author_name"] == "volker"

        # The ticket owner sees the reply and can answer back.
        own = await local.get(f"{base}/tickets/{ticket_id}", headers=user_headers)
        assert own.json()["ticket"]["status"] == "answered"
        assert own.json()["messages"][1]["body"] == "Can you send the device model?"
        answered = await local.post(
            f"{base}/tickets/{ticket_id}/messages",
            json={"body": "iPhone 15."},
            headers=user_headers,
        )
        assert answered.status_code == 200
        assert answered.json()["ticket"]["status"] == "open"
        assert len(answered.json()["messages"]) == 3

        closed = await local.post(
            f"/v1/admin/support/tickets/{ticket_id}/close", headers=operator
        )
        assert closed.status_code == 200
        assert closed.json()["ticket"]["status"] == "closed"
        blocked_reply = await local.post(
            f"{base}/tickets/{ticket_id}/messages",
            json={"body": "Thanks"},
            headers=user_headers,
        )
        assert blocked_reply.status_code == 409
        admin_closed_reply = await local.post(
            f"/v1/admin/support/tickets/{ticket_id}/replies",
            json={"body": "Any news?"},
            headers=operator,
        )
        assert admin_closed_reply.status_code == 409
        unknown = await local.get(
            f"/v1/admin/support/tickets/{uuid.uuid4()}", headers=operator
        )
        assert unknown.status_code == 404

        async with admin_engine.connect() as conn:
            actions = (
                (
                    await conn.execute(
                        select(audit_events.c.action).where(
                            audit_events.c.tenant_id == uuid.UUID(workspace)
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert "support.ticket_created" in actions
        assert "support.ticket_replied" in actions
        assert "support.ticket_closed" in actions
        _ = other_ws


async def test_break_glass_grant_access_expiry_and_revoke(client, admin_engine) -> None:
    async with bootstrap_client() as (_app, local):
        operator = await login(local, ADMIN_EMAIL, ADMIN_PASSWORD)
        owner = await register(local, "bg-owner@example.test", name="Break Glass Owner")
        owner_user_id = owner.json()["user"]["id"]
        headers = bearer(owner.json()["access_token"])
        workspace = (await local.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]
        created = await local.post(
            f"/v1/workspaces/{workspace}/documents",
            json={
                "title": "Private note",
                "content": {
                    "schema_version": 2,
                    "doc": {
                        "type": "doc",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "Secret body text"}],
                            }
                        ],
                    },
                },
            },
            headers=headers,
        )
        assert created.status_code == 201
        doc_id = created.json()["id"]

        # Another user's note must never be reachable through this user's grant.
        other = await register(local, "bg-other@example.test", name="Other User")
        other_headers = bearer(other.json()["access_token"])
        other_workspace = (
            await local.get("/v1/me", headers=other_headers)
        ).json()["workspaces"][0]["id"]
        other_doc = await local.post(
            f"/v1/workspaces/{other_workspace}/documents",
            json={"title": "Other note"},
            headers=other_headers,
        )
        assert other_doc.status_code == 201
        other_doc_id = other_doc.json()["id"]

        # Operators see metadata via /v1/admin but note content is not exposed there.
        tenants_list = await local.get("/v1/admin/tenants", headers=operator)
        assert tenants_list.status_code == 200
        assert "Secret body text" not in tenants_list.text

        # Only operators can create grants and reasons are validated.
        assert (
            await local.post(
                "/v1/admin/break-glass",
                json={
                    "user_id": owner_user_id,
                    "reason": "Investigating abuse report",
                },
                headers=headers,
            )
        ).status_code == 403
        short_reason = await local.post(
            "/v1/admin/break-glass",
            json={"user_id": owner_user_id, "reason": "short"},
            headers=operator,
        )
        assert short_reason.status_code == 422
        bad_minutes = await local.post(
            "/v1/admin/break-glass",
            json={
                "user_id": owner_user_id,
                "reason": "Investigating abuse report",
                "minutes": 500,
            },
            headers=operator,
        )
        assert bad_minutes.status_code == 422
        missing_user = await local.post(
            "/v1/admin/break-glass",
            json={"user_id": str(uuid.uuid4()), "reason": "Unknown user review"},
            headers=operator,
        )
        assert missing_user.status_code == 404
        assert missing_user.json()["type"].endswith("user-not-found")

        grant_resp = await local.post(
            "/v1/admin/break-glass",
            json={
                "user_id": owner_user_id,
                "reason": "Abuse report #42 needs note review",
                "minutes": 30,
            },
            headers=operator,
        )
        assert grant_resp.status_code == 201, grant_resp.text
        grant = grant_resp.json()
        grant_id = grant["id"]
        assert grant["active"] is True
        assert grant["user_id"] == owner_user_id
        assert grant["user_email"] == "bg-owner@example.test"
        assert grant["user_name"] == "Break Glass Owner"
        assert "tenant_id" not in grant
        assert grant["operator_email"] == ADMIN_EMAIL
        assert grant["expires_at"] > grant["created_at"]

        listed = await local.get("/v1/admin/break-glass", headers=operator)
        assert listed.status_code == 200
        active = next(item for item in listed.json()["items"] if item["id"] == grant_id)
        assert active["active"] is True
        assert active["user_email"] == "bg-owner@example.test"

        docs = await local.get(
            f"/v1/admin/break-glass/{grant_id}/documents", headers=operator
        )
        assert docs.status_code == 200, docs.text
        items = docs.json()["items"]
        assert [item["id"] for item in items] == [doc_id]
        assert items[0]["workspace_name"] == "Personal"
        assert all(item["id"] != other_doc_id for item in items)

        detail = await local.get(
            f"/v1/admin/break-glass/{grant_id}/documents/{doc_id}", headers=operator
        )
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert body["title"] == "Private note"
        assert "Secret body text" in body["plaintext"]
        assert body["content"]["schema_version"] == 2

        # Regular users cannot use break-glass endpoints.
        denied = await local.get(
            f"/v1/admin/break-glass/{grant_id}/documents", headers=headers
        )
        assert denied.status_code == 403

        # Unknown grant/document and another user's document are refused.
        missing_doc = await local.get(
            f"/v1/admin/break-glass/{grant_id}/documents/{uuid.uuid4()}", headers=operator
        )
        assert missing_doc.status_code == 404
        foreign_doc = await local.get(
            f"/v1/admin/break-glass/{grant_id}/documents/{other_doc_id}", headers=operator
        )
        assert foreign_doc.status_code == 404
        missing_grant = await local.get(
            f"/v1/admin/break-glass/{uuid.uuid4()}/documents", headers=operator
        )
        assert missing_grant.status_code == 404

        revoked = await local.post(f"/v1/admin/break-glass/{grant_id}/revoke", headers=operator)
        assert revoked.status_code == 200
        assert revoked.json()["active"] is False
        assert revoked.json()["revoked_at"] is not None
        after_revoke = await local.get(
            f"/v1/admin/break-glass/{grant_id}/documents", headers=operator
        )
        assert after_revoke.status_code == 410
        assert after_revoke.json()["type"].endswith("grant-revoked")

        # An expired grant is refused too.
        from datetime import UTC, datetime, timedelta

        from sqlalchemy import update

        from app.models import break_glass_grants

        second = await local.post(
            "/v1/admin/break-glass",
            json={
                "user_id": owner_user_id,
                "reason": "Second review for expiry",
                "minutes": 5,
            },
            headers=operator,
        )
        second_id = second.json()["id"]
        async with admin_engine.begin() as conn:
            await conn.execute(
                update(break_glass_grants)
                .where(break_glass_grants.c.id == uuid.UUID(second_id))
                .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
            )
        expired = await local.get(
            f"/v1/admin/break-glass/{second_id}/documents", headers=operator
        )
        assert expired.status_code == 410
        assert expired.json()["type"].endswith("grant-expired")

        async with admin_engine.connect() as conn:
            actions = (
                (
                    await conn.execute(
                        select(audit_events.c.action).where(
                            audit_events.c.actor_user_id.is_not(None),
                            audit_events.c.action.like("operator.break_glass_%"),
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert "operator.break_glass_granted" in actions
        assert actions.count("operator.break_glass_read") >= 2
        assert "operator.break_glass_revoked" in actions
