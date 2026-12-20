from __future__ import annotations

import io
import uuid

from PIL import Image
from sqlalchemy import func, select, text

from app.models import attachments as attachments_table
from app.models import document_links, document_versions, documents
from tests.helpers import (
    FakeStorage,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)


def _png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (64, 64), color=(10, 120, 200)).save(output, format="PNG")
    return output.getvalue()


def _key_from_url(url: str) -> str:
    return url.split("silo-api.test/", 1)[1].split("?", 1)[0]


def _doc(*content: dict) -> dict:
    return {"schema_version": 2, "doc": {"type": "doc", "content": list(content)}}


def _paragraph(*inline: dict) -> dict:
    return {"type": "paragraph", "content": list(inline)}


async def _setup(client, admin_engine, role: str = "owner"):
    suffix = uuid.uuid4().hex[:8]
    email = f"del-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Delete", slug=f"del-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, role)
    headers = await auth_headers(client, email)
    return {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "headers": headers,
        "base": f"/v1/workspaces/{tenant_id}",
        "email": email,
    }


async def _create(client, env, title: str, content: dict | None = None) -> dict:
    response = await client.post(
        f"{env['base']}/documents",
        json={
            "title": title,
            "content": content or _doc(_paragraph({"type": "text", "text": "Body"})),
        },
        headers=env["headers"],
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_soft_delete_hides_note_from_lists_search_and_now_and_shows_in_trash(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    note = await _create(client, env, "Disposable note")
    other = await _create(client, env, "Keep me")
    pin = await client.put(
        f"{env['base']}/documents/{note['id']}/pin", headers=env["headers"]
    )
    assert pin.status_code == 204

    deleted = await client.delete(
        f"{env['base']}/documents/{note['id']}", headers=env["headers"]
    )
    assert deleted.status_code == 204

    listed = await client.get(f"{env['base']}/documents", headers=env["headers"])
    assert [item["id"] for item in listed.json()["items"]] == [other["id"]]
    search = await client.get(
        f"{env['base']}/search", params={"q": "Disposable"}, headers=env["headers"]
    )
    assert search.json()["total"] == 0
    now = (await client.get(f"{env['base']}/now", headers=env["headers"])).json()
    assert note["id"] not in {item["id"] for item in now["pinned"] + now["recent"]}
    direct = await client.get(
        f"{env['base']}/documents/{note['id']}", headers=env["headers"]
    )
    assert direct.status_code == 404

    trash = await client.get(f"{env['base']}/trash", headers=env["headers"])
    assert trash.status_code == 200, trash.text
    items = trash.json()["items"]
    assert [item["id"] for item in items] == [note["id"]]
    assert items[0]["title"] == "Disposable note"
    assert items[0]["deleted_at"] is not None
    assert "content" not in items[0]


async def test_restore_from_trash_returns_note_and_emits_document_event(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    note = await _create(client, env, "Bring me back")
    await client.delete(f"{env['base']}/documents/{note['id']}", headers=env["headers"])

    restored = await client.post(
        f"{env['base']}/documents/{note['id']}/restore", headers=env["headers"]
    )
    assert restored.status_code == 200, restored.text
    body = restored.json()
    assert body["id"] == note["id"]
    assert body["title"] == "Bring me back"
    assert body["content"]["schema_version"] == 2

    listed = await client.get(f"{env['base']}/documents", headers=env["headers"])
    assert note["id"] in [item["id"] for item in listed.json()["items"]]
    trash = await client.get(f"{env['base']}/trash", headers=env["headers"])
    assert trash.json()["items"] == []

    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                select(documents.c.deleted_at).where(
                    documents.c.id == uuid.UUID(note["id"])
                )
            )
        ).one()
        assert row.deleted_at is None
        events = (
            await conn.execute(
                text(
                    "select event_type from outbox_events where tenant_id = :tid "
                    "and aggregate_id = :did order by created_at"
                ),
                {"tid": env["tenant_id"], "did": note["id"]},
            )
        ).scalars().all()
    assert events.count("document.changed") >= 2

    # Restoring a live document is an idempotent no-op.
    again = await client.post(
        f"{env['base']}/documents/{note['id']}/restore", headers=env["headers"]
    )
    assert again.status_code == 200
    assert again.json()["id"] == note["id"]


async def test_permanent_delete_removes_note_data_attachments_and_links(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    env = await _setup(client, admin_engine)
    target = await _create(client, env, "Target note")
    source = await _create(
        client,
        env,
        "Source note",
        _doc(
            _paragraph(
                {"type": "text", "text": "See "},
                {
                    "type": "wikiLink",
                    "attrs": {"documentId": target["id"], "title": "Target note"},
                },
            )
        ),
    )

    # Attachment on the target document.
    data = _png_bytes()
    presign = await client.post(
        f"{env['base']}/attachments/presign",
        json={
            "filename": "photo.png",
            "content_type": "image/png",
            "size_bytes": len(data),
            "document_id": target["id"],
        },
        headers=env["headers"],
    )
    assert presign.status_code == 201, presign.text
    slot = presign.json()
    key = _key_from_url(slot["upload_url"])
    storage.put(key, data, "image/png")
    confirm = await client.post(
        f"{env['base']}/attachments/{slot['attachment_id']}/confirm",
        json={},
        headers=env["headers"],
    )
    assert confirm.status_code == 200

    # Live document cannot be permanently deleted from the trash endpoint.
    live = await client.delete(
        f"{env['base']}/trash/{target['id']}", headers=env["headers"]
    )
    assert live.status_code == 404

    await client.delete(f"{env['base']}/documents/{target['id']}", headers=env["headers"])
    removed = await client.delete(
        f"{env['base']}/trash/{target['id']}", headers=env["headers"]
    )
    assert removed.status_code == 204

    async with admin_engine.connect() as conn:
        assert (
            await conn.scalar(
                select(func.count())
                .select_from(documents)
                .where(documents.c.id == uuid.UUID(target["id"]))
            )
            == 0
        )
        assert (
            await conn.scalar(
                select(func.count())
                .select_from(document_versions)
                .where(document_versions.c.document_id == uuid.UUID(target["id"]))
            )
            == 0
        )
        assert (
            await conn.scalar(
                select(func.count())
                .select_from(attachments_table)
                .where(attachments_table.c.document_id == uuid.UUID(target["id"]))
            )
            == 0
        )
        link_rows = (
            await conn.execute(
                select(document_links.c.target_document_id, document_links.c.target_title).where(
                    document_links.c.source_document_id == uuid.UUID(source["id"])
                )
            )
        ).all()
    assert len(link_rows) == 1
    assert link_rows[0].target_document_id is None
    assert link_rows[0].target_title == "Target note"
    assert key in storage.deleted

    # Deleting a second time or deleting something never trashed -> 404.
    assert (
        await client.delete(f"{env['base']}/trash/{target['id']}", headers=env["headers"])
    ).status_code == 404


async def test_delete_trash_permissions_and_tenant_isolation(client, admin_engine) -> None:
    owner_env = await _setup(client, admin_engine, role="owner")
    other_env = await _setup(client, admin_engine, role="owner")
    note = await _create(client, owner_env, "Owner note")
    await client.delete(f"{owner_env['base']}/documents/{note['id']}", headers=owner_env["headers"])

    # A viewer in the same workspace cannot list trash, restore or purge.
    viewer_email = f"viewer-{uuid.uuid4().hex[:8]}@example.test"
    viewer_user = await seed_user(admin_engine, viewer_email)
    await seed_membership(admin_engine, owner_env["tenant_id"], viewer_user, "viewer")
    viewer_headers = await auth_headers(client, viewer_email)
    assert (
        await client.get(f"{owner_env['base']}/trash", headers=viewer_headers)
    ).status_code == 403
    assert (
        await client.post(
            f"{owner_env['base']}/documents/{note['id']}/restore",
            headers=viewer_headers,
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"{owner_env['base']}/trash/{note['id']}", headers=viewer_headers
        )
    ).status_code == 403

    # A viewer also cannot soft-delete a note.
    live_note = await _create(client, owner_env, "Live note")
    assert (
        await client.delete(
            f"{owner_env['base']}/documents/{live_note['id']}", headers=viewer_headers
        )
    ).status_code == 403

    # Other tenants cannot see or touch this trash.
    other_trash = await client.get(f"{other_env['base']}/trash", headers=other_env["headers"])
    assert other_trash.status_code == 200
    assert other_trash.json()["items"] == []
    # Cross-tenant IDs are indistinguishable from unknown ones (404).
    assert (
        await client.post(
            f"{other_env['base']}/documents/{note['id']}/restore",
            headers=other_env["headers"],
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"{other_env['base']}/trash/{note['id']}", headers=other_env["headers"]
        )
    ).status_code == 404

    # Unknown or live documents cannot be restored or purged from trash.
    assert (
        await client.post(
            f"{owner_env['base']}/documents/{uuid.uuid4()}/restore",
            headers=owner_env["headers"],
        )
    ).status_code == 404
    assert (
        await client.post(
            f"{owner_env['base']}/documents/{live_note['id']}/restore",
            headers=owner_env["headers"],
        )
    ).status_code == 200
