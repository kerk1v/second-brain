from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import document_versions
from tests.helpers import (
    auth_headers,
    seed_document,
    seed_membership,
    seed_tenant,
    seed_user,
)


def _content(*texts: str) -> dict:
    return {
        "schema_version": 1,
        "blocks": [
            {"type": "paragraph", "content": [{"type": "text", "text": text}]} for text in texts
        ],
    }


async def _setup(client, admin_engine, email: str = "phase2@example.test", role: str = "owner"):
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Phase 2", slug=f"p2-{uuid.uuid4().hex[:10]}")
    await seed_membership(admin_engine, tenant_id, user_id, role)
    headers = await auth_headers(client, email)
    return user_id, tenant_id, headers


async def test_versions_debounced_dedupe_and_restore(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/documents"
    created = await client.post(
        base, json={"title": "V1", "content": _content("alpha")}, headers=headers
    )
    assert created.status_code == 201
    doc = created.json()
    doc_id = doc["id"]

    # Unchanged save: no new version, version stays 1.
    same = await client.patch(
        f"{base}/{doc_id}",
        json={
            "title": "V1",
            "content": _content("alpha"),
            "expected_version": 1,
            "save_source": "autosave",
        },
        headers=headers,
    )
    assert same.status_code == 200
    assert same.json()["version"] == 1

    # Changed save with debounced autosave source creates version 2.
    changed = await client.patch(
        f"{base}/{doc_id}",
        json={"content": _content("beta"), "expected_version": 1, "save_source": "autosave"},
        headers=headers,
    )
    assert changed.status_code == 200
    assert changed.json()["version"] == 2

    session_end = await client.patch(
        f"{base}/{doc_id}",
        json={"title": "V3", "expected_version": 2, "save_source": "session_end"},
        headers=headers,
    )
    assert session_end.status_code == 200
    assert session_end.json()["version"] == 3

    versions = await client.get(f"{base}/{doc_id}/versions", headers=headers)
    assert versions.status_code == 200
    items = versions.json()["items"]
    assert [item["version"] for item in items] == [3, 2, 1]
    assert items[1]["source"] == "autosave"
    assert items[0]["source"] == "session_end"

    v1 = await client.get(f"{base}/{doc_id}/versions/1", headers=headers)
    assert v1.status_code == 200
    assert v1.json()["title"] == "V1"
    assert v1.json()["plaintext"] == "alpha"

    restore = await client.post(
        f"{base}/{doc_id}/versions/1/restore",
        json={"expected_version": 3},
        headers=headers,
    )
    assert restore.status_code == 200
    restored = restore.json()
    assert restored["version"] == 4
    assert restored["title"] == "V1"
    assert restored["plaintext"] == "alpha"

    stale = await client.post(
        f"{base}/{doc_id}/versions/2/restore",
        json={"expected_version": 1},
        headers=headers,
    )
    assert stale.status_code == 409

    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                select(document_versions.c.version, document_versions.c.source)
                .where(document_versions.c.document_id == doc_id)
                .order_by(document_versions.c.version)
            )
        ).all()
    assert [(r[0], r[1]) for r in rows] == [
        (1, "create"),
        (2, "autosave"),
        (3, "session_end"),
        (4, "restore"),
    ]


async def test_capture_lands_in_inbox_and_space_moves_out(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}"
    captured = await client.post(
        f"{base}/capture",
        json={"text": "First thought\nSecond line about [[Later]]"},
        headers=headers,
    )
    assert captured.status_code == 201
    doc = captured.json()
    assert doc["title"] == "First thought"
    assert doc["plaintext"] == "First thought\nSecond line about [[Later]]"
    assert doc["inbox"] is True
    assert doc["space_id"] is None
    assert len(doc["content"]["doc"]["content"]) == 2

    inbox = await client.get(f"{base}/documents", params={"scope": "inbox"}, headers=headers)
    assert [item["id"] for item in inbox.json()["items"]] == [doc["id"]]

    space = await client.post(f"{base}/spaces", json={"name": "Projects"}, headers=headers)
    assert space.status_code == 201
    space_id = space.json()["id"]

    moved = await client.patch(
        f"{base}/documents/{doc['id']}",
        json={"space_id": space_id, "expected_version": 1},
        headers=headers,
    )
    assert moved.status_code == 200
    assert moved.json()["space_id"] == space_id
    assert moved.json()["inbox"] is False
    assert moved.json()["version"] == 1

    inbox_after = await client.get(f"{base}/documents", params={"scope": "inbox"}, headers=headers)
    assert inbox_after.json()["items"] == []
    in_space = await client.get(f"{base}/documents", params={"space_id": space_id}, headers=headers)
    assert [item["id"] for item in in_space.json()["items"]] == [doc["id"]]

    deleted = await client.delete(f"{base}/spaces/{space_id}", headers=headers)
    assert deleted.status_code == 204
    after = await client.get(f"{base}/documents/{doc['id']}", headers=headers)
    assert after.json()["space_id"] is None
    assert after.json()["inbox"] is True


async def test_spaces_and_tags_crud(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}"
    s1 = await client.post(
        f"{base}/spaces", json={"name": "Work", "icon": "briefcase"}, headers=headers
    )
    assert s1.status_code == 201
    s2 = await client.post(f"{base}/spaces", json={"name": "Home"}, headers=headers)
    assert [s["name"] for s in (await client.get(f"{base}/spaces", headers=headers)).json()] == [
        "Work",
        "Home",
    ]
    patched = await client.patch(
        f"{base}/spaces/{s2.json()['id']}", json={"name": "Family"}, headers=headers
    )
    assert patched.json()["name"] == "Family"

    tag = await client.post(f"{base}/tags", json={"name": "Idea", "color": "blue"}, headers=headers)
    assert tag.status_code == 201
    dup = await client.post(f"{base}/tags", json={"name": "idea"}, headers=headers)
    assert dup.json()["id"] == tag.json()["id"]

    doc = await client.post(
        f"{base}/documents",
        json={"title": "Tagged", "tag_names": ["Idea", "  idea ", "Urgent"]},
        headers=headers,
    )
    assert doc.status_code == 201
    assert sorted(t["name"] for t in doc.json()["tags"]) == ["Idea", "Urgent"]

    updated = await client.patch(
        f"{base}/documents/{doc.json()['id']}",
        json={"tag_names": ["Idea"], "expected_version": 1},
        headers=headers,
    )
    assert updated.status_code == 200
    assert [t["name"] for t in updated.json()["tags"]] == ["Idea"]
    assert updated.json()["version"] == 1

    tag_id = tag.json()["id"]
    assert (await client.delete(f"{base}/tags/{tag_id}", headers=headers)).status_code == 204
    after = await client.get(f"{base}/documents/{doc.json()['id']}", headers=headers)
    assert after.json()["tags"] == []


async def test_wiki_links_and_backlinks(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}"
    target = await client.post(f"{base}/documents", json={"title": "Target Note"}, headers=headers)
    assert target.status_code == 201
    target_id = target.json()["id"]

    source = await client.post(
        f"{base}/capture",
        json={"text": "See [[Target Note]] and also [[Missing Note]] and [[target note]]"},
        headers=headers,
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    backlinks = await client.get(f"{base}/documents/{target_id}/backlinks", headers=headers)
    assert backlinks.status_code == 200
    assert [item["id"] for item in backlinks.json()["items"]] == [source_id]

    # Renaming the source title resolves links in documents that point to it.
    pointer = await client.post(f"{base}/documents", json={"title": "Pointer"}, headers=headers)
    await client.patch(
        f"{base}/documents/{pointer.json()['id']}",
        json={"content": _content("New [[Fresh Name]]"), "expected_version": 1},
        headers=headers,
    )
    target_patch = await client.patch(
        f"{base}/documents/{source_id}",
        json={"title": "Fresh Name", "expected_version": 1},
        headers=headers,
    )
    assert target_patch.status_code == 200
    backlinks2 = await client.get(f"{base}/documents/{source_id}/backlinks", headers=headers)
    assert [item["id"] for item in backlinks2.json()["items"]] == [pointer.json()["id"]]


async def test_pins_and_now_view(client, admin_engine) -> None:
    user_id, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}"
    doc_ids = []
    for i in range(4):
        r = await client.post(f"{base}/documents", json={"title": f"Note {i}"}, headers=headers)
        doc_ids.append(r.json()["id"])

    for doc_id in doc_ids[:3]:
        assert (
            await client.put(f"{base}/documents/{doc_id}/pin", headers=headers)
        ).status_code == 204
    limit = await client.put(f"{base}/documents/{doc_ids[3]}/pin", headers=headers)
    assert limit.status_code == 409
    assert limit.json()["type"] == "urn:secondbrain:problem:pin-limit"

    now = await client.get(f"{base}/now", headers=headers)
    assert now.status_code == 200
    assert [item["id"] for item in now.json()["pinned"]] == doc_ids[:3]
    assert len(now.json()["recent"]) == 4

    assert (
        await client.delete(f"{base}/documents/{doc_ids[0]}/pin", headers=headers)
    ).status_code == 204
    assert (
        await client.put(f"{base}/documents/{doc_ids[3]}/pin", headers=headers)
    ).status_code == 204
    now2 = await client.get(f"{base}/now", headers=headers)
    assert [item["id"] for item in now2.json()["pinned"]] == [doc_ids[1], doc_ids[2], doc_ids[3]]

    # Another user in the same tenant has their own pins.
    other = await seed_user(admin_engine, "other-pins@example.test")
    await seed_membership(admin_engine, tenant_id, other, "viewer")
    other_headers = await auth_headers(client, "other-pins@example.test")
    assert (await client.get(f"{base}/now", headers=other_headers)).json()["pinned"] == []
    assert (
        await client.put(f"{base}/documents/{doc_ids[0]}/pin", headers=other_headers)
    ).status_code == 403


async def test_viewer_cannot_capture_or_manage_organization(client, admin_engine) -> None:
    _, tenant_id, _ = await _setup(client, admin_engine, "owner-v@example.test", "owner")
    viewer = await seed_user(admin_engine, "viewer-v@example.test")
    await seed_membership(admin_engine, tenant_id, viewer, "viewer")
    await seed_document(admin_engine, tenant_id, viewer, title="Visible")
    headers = await auth_headers(client, "viewer-v@example.test")
    base = f"/v1/workspaces/{tenant_id}"

    assert (
        await client.post(f"{base}/capture", json={"text": "nope"}, headers=headers)
    ).status_code == 403
    assert (
        await client.post(f"{base}/spaces", json={"name": "nope"}, headers=headers)
    ).status_code == 403
    assert (
        await client.post(f"{base}/tags", json={"name": "nope"}, headers=headers)
    ).status_code == 403
    assert (await client.get(f"{base}/documents", headers=headers)).status_code == 200
