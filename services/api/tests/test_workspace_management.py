from __future__ import annotations

from sqlalchemy import func, select

from app.models import audit_events, documents, memberships, tenants
from tests.test_phase6_accounts import bearer, local_client, register

ADMIN_EMAIL = "volker@kerkhoff.es"
ADMIN_PASSWORD = "[redacted]"


async def _owner(local, email: str, name: str = "Owner"):
    registered = await register(local, email, name=name)
    assert registered.status_code == 201, registered.text
    headers = bearer(registered.json()["access_token"])
    me = (await local.get("/v1/me", headers=headers)).json()
    return headers, me["user"]["id"], me["workspaces"][0]["id"]


async def test_create_rename_and_list_workspaces(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (_app, local):
        headers, user_id, personal_id = await _owner(local, "creator@example.test")

        created = await local.post(
            "/v1/workspaces", json={"name": "  Research   Lab  "}, headers=headers
        )
        assert created.status_code == 201, created.text
        workspace = created.json()
        assert workspace["name"] == "Research Lab"
        assert workspace["role"] == "owner"
        assert workspace["slug"].startswith("research-lab-")
        assert workspace["id"] != personal_id

        me = (await local.get("/v1/me", headers=headers)).json()
        assert [(w["id"], w["role"]) for w in me["workspaces"]] == [
            (personal_id, "owner"),
            (workspace["id"], "owner"),
        ]

        # The new workspace is immediately usable by its owner.
        doc = await local.post(
            f"/v1/workspaces/{workspace['id']}/documents",
            json={"title": "First note"},
            headers=headers,
        )
        assert doc.status_code == 201, doc.text

        # Duplicate names get a distinct slug.
        duplicate = await local.post(
            "/v1/workspaces", json={"name": "Research Lab"}, headers=headers
        )
        assert duplicate.status_code == 201, duplicate.text
        assert duplicate.json()["slug"] != workspace["slug"]

        # Validation and authentication.
        empty = await local.post("/v1/workspaces", json={"name": "   "}, headers=headers)
        assert empty.status_code == 422
        assert (await local.post("/v1/workspaces", json={"name": "Nope"})).status_code == 401

        renamed = await local.patch(
            f"/v1/workspaces/{workspace['id']}",
            json={"name": "Applied Science"},
            headers=headers,
        )
        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["name"] == "Applied Science"
        assert renamed.json()["slug"] == workspace["slug"]

        async with admin_engine.connect() as conn:
            actions = (
                await conn.execute(
                    select(audit_events.c.action).where(
                        audit_events.c.actor_user_id == __import__("uuid").UUID(user_id),
                        audit_events.c.action.in_(["workspace.created", "workspace.renamed"]),
                    )
                )
            ).scalars().all()
        assert actions.count("workspace.created") == 2
        assert actions.count("workspace.renamed") == 1


async def test_only_the_primary_owner_can_rename_or_delete(client, admin_engine) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (_app, local):
        owner_headers, _owner_id, personal_id = await _owner(
            local, "ws-owner@example.test", name="Owner"
        )
        created = await local.post(
            "/v1/workspaces", json={"name": "Shared Lab"}, headers=owner_headers
        )
        workspace_id = created.json()["id"]

        member = await register(local, "ws-member@example.test", name="Member")
        member_headers = bearer(member.json()["access_token"])
        from sqlalchemy import insert

        async with admin_engine.begin() as conn:
            await conn.execute(
                insert(memberships).values(
                    tenant_id=__import__("uuid").UUID(workspace_id),
                    user_id=__import__("uuid").UUID(member.json()["user"]["id"]),
                    role="admin",
                    status="active",
                )
            )

        # An admin member sees the workspace but cannot rename or delete it.
        me = (await local.get("/v1/me", headers=member_headers)).json()
        assert workspace_id in {w["id"] for w in me["workspaces"]}
        denied_rename = await local.patch(
            f"/v1/workspaces/{workspace_id}",
            json={"name": "Taken over"},
            headers=member_headers,
        )
        assert denied_rename.status_code == 403
        assert denied_rename.json()["type"].endswith("workspace-owner-required")
        denied_delete = await local.delete(
            f"/v1/workspaces/{workspace_id}", headers=member_headers
        )
        assert denied_delete.status_code == 403
        assert denied_delete.json()["type"].endswith("workspace-owner-required")

        # A stranger gets the same denial and cannot see the workspace.
        stranger_headers, _, _ = await _owner(local, "ws-stranger@example.test")
        assert (
            await local.patch(
                f"/v1/workspaces/{workspace_id}",
                json={"name": "Nope"},
                headers=stranger_headers,
            )
        ).status_code == 403
        assert (
            await local.delete(f"/v1/workspaces/{workspace_id}", headers=stranger_headers)
        ).status_code == 403

        # The owner can rename and delete it.
        assert (
            await local.patch(
                f"/v1/workspaces/{workspace_id}",
                json={"name": "Renamed Lab"},
                headers=owner_headers,
            )
        ).status_code == 200
        deleted = await local.delete(
            f"/v1/workspaces/{workspace_id}", headers=owner_headers
        )
        assert deleted.status_code == 204
        owner_me = (await local.get("/v1/me", headers=owner_headers)).json()
        assert [w["id"] for w in owner_me["workspaces"]] == [personal_id]
        member_me = (await local.get("/v1/me", headers=member_headers)).json()
        assert workspace_id not in {w["id"] for w in member_me["workspaces"]}
        _ = personal_id


async def test_delete_workspace_removes_data_and_blocks_last_workspace(
    client, admin_engine
) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (app, local):
        headers, _user_id, personal_id = await _owner(local, "deleter@example.test")
        created = await local.post(
            "/v1/workspaces", json={"name": "Temporary"}, headers=headers
        )
        workspace_id = created.json()["id"]
        doc = await local.post(
            f"/v1/workspaces/{workspace_id}/documents",
            json={
                "title": "Temporary note",
                "content": {
                    "schema_version": 2,
                    "doc": {
                        "type": "doc",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "Gone soon"}],
                            }
                        ],
                    },
                },
            },
            headers=headers,
        )
        assert doc.status_code == 201, doc.text
        doc_id = doc.json()["id"]

        deleted = await local.delete(
            f"/v1/workspaces/{workspace_id}", headers=headers
        )
        assert deleted.status_code == 204, deleted.text

        # Workspace, membership and documents are gone.
        assert (
            await local.get(
                f"/v1/workspaces/{workspace_id}/documents", headers=headers
            )
        ).status_code == 403
        assert (
            await local.get(
                f"/v1/workspaces/{workspace_id}/documents/{doc_id}", headers=headers
            )
        ).status_code == 403
        repeat = await local.delete(
            f"/v1/workspaces/{workspace_id}", headers=headers
        )
        assert repeat.status_code == 404
        async with admin_engine.connect() as conn:
            workspace_rows = await conn.scalar(
                select(func.count()).select_from(tenants).where(
                    tenants.c.id == __import__("uuid").UUID(workspace_id)
                )
            )
            membership_rows = await conn.scalar(
                select(func.count()).select_from(memberships).where(
                    memberships.c.tenant_id == __import__("uuid").UUID(workspace_id)
                )
            )
            document_rows = await conn.scalar(
                select(func.count()).select_from(documents).where(
                    documents.c.id == __import__("uuid").UUID(doc_id)
                )
            )
        assert workspace_rows == 0
        assert membership_rows == 0
        assert document_rows == 0

        # The deletion audit row survives with the workspace id as target.
        async with admin_engine.connect() as conn:
            events = (
                await conn.execute(
                    select(audit_events.c.action, audit_events.c.target_id).where(
                        audit_events.c.action == "workspace.deleted"
                    )
                )
            ).all()
        assert any(target == workspace_id for _, target in events)

        # The last remaining workspace cannot be deleted.
        last = await local.delete(f"/v1/workspaces/{personal_id}", headers=headers)
        assert last.status_code == 409
        assert last.json()["type"].endswith("last-workspace")
        me = (await local.get("/v1/me", headers=headers)).json()
        assert [w["id"] for w in me["workspaces"]] == [personal_id]
        _ = app
