from __future__ import annotations

import uuid

from sqlalchemy import text

from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user


def _content(*texts: str) -> dict:
    return {
        "schema_version": 1,
        "blocks": [
            {"type": "paragraph", "content": [{"type": "text", "text": text}]} for text in texts
        ],
    }


async def _setup(client, admin_engine):
    user_id = await seed_user(admin_engine, "docs@example.test", display_name="Docs")
    tenant_id = await seed_tenant(admin_engine, name="Docs Workspace", slug="docs-ws")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, "docs@example.test")
    return user_id, tenant_id, headers


async def test_create_read_update_delete_document(client, admin_engine) -> None:
    user_id, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/documents"

    created = await client.post(
        base,
        json={"title": "First note", "content": _content("Hello", "Second line")},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    doc = created.json()
    doc_id = doc["id"]
    assert doc["title"] == "First note"
    assert doc["version"] == 1
    assert doc["content"]["schema_version"] == 2
    assert len(doc["content"]["doc"]["content"]) == 2
    assert doc["plaintext"] == "Hello\nSecond line"
    assert doc["created_by"] == str(user_id)
    assert doc["updated_by"] == str(user_id)

    fetched = await client.get(f"{base}/{doc_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json() == doc

    listed = await client.get(base, headers=headers)
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == doc_id
    assert "content" not in items[0]
    assert listed.json()["next_cursor"] is None

    # Patch title only: plaintext stays, version increments.
    patched = await client.patch(
        f"{base}/{doc_id}",
        json={"title": "Renamed note", "expected_version": 1},
        headers=headers,
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["title"] == "Renamed note"
    assert body["version"] == 2
    assert body["plaintext"] == "Hello\nSecond line"

    # Patch content: plaintext is recomputed.
    patched2 = await client.patch(
        f"{base}/{doc_id}",
        json={"content": _content("New body"), "expected_version": 2},
        headers=headers,
    )
    assert patched2.status_code == 200
    assert patched2.json()["version"] == 3
    assert patched2.json()["plaintext"] == "New body"

    # Stale version conflicts and reports current version.
    conflict = await client.patch(
        f"{base}/{doc_id}",
        json={"title": "Stale edit", "expected_version": 1},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["type"] == "urn:secondbrain:problem:version-conflict"
    assert conflict.json()["current_version"] == 3
    unchanged = await client.get(f"{base}/{doc_id}", headers=headers)
    assert unchanged.json()["title"] == "Renamed note"

    deleted = await client.delete(f"{base}/{doc_id}", headers=headers)
    assert deleted.status_code == 204
    assert (await client.get(f"{base}/{doc_id}", headers=headers)).status_code == 404
    assert (await client.get(base, headers=headers)).json()["items"] == []
    assert (await client.delete(f"{base}/{doc_id}", headers=headers)).status_code == 404


async def test_create_without_content_uses_empty_v2_document(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    response = await client.post(
        f"/v1/workspaces/{tenant_id}/documents", json={"title": "Empty"}, headers=headers
    )
    assert response.status_code == 201
    body = response.json()
    assert body["content"] == {
        "schema_version": 2,
        "doc": {"type": "doc", "content": [{"type": "paragraph"}]},
    }
    assert body["plaintext"] == ""


async def test_document_validation_errors(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/documents"
    bad_schema = await client.post(
        base,
        json={"title": "Bad", "content": {"schema_version": 2, "blocks": []}},
        headers=headers,
    )
    assert bad_schema.status_code == 422
    assert bad_schema.json()["type"] == "urn:secondbrain:problem:validation-error"

    created = await client.post(base, json={"title": "Valid"}, headers=headers)
    doc_id = created.json()["id"]
    no_change = await client.patch(
        f"{base}/{doc_id}", json={"expected_version": 1}, headers=headers
    )
    assert no_change.status_code == 422
    missing = await client.get(f"{base}/{uuid.uuid4()}", headers=headers)
    assert missing.status_code == 404


async def test_document_pagination(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/documents"
    created_ids = []
    for i in range(3):
        r = await client.post(base, json={"title": f"Note {i}"}, headers=headers)
        assert r.status_code == 201
        created_ids.append(r.json()["id"])

    page1 = await client.get(base, params={"limit": 2}, headers=headers)
    assert page1.status_code == 200
    body1 = page1.json()
    assert len(body1["items"]) == 2
    assert body1["next_cursor"]

    page2 = await client.get(
        base, params={"limit": 2, "cursor": body1["next_cursor"]}, headers=headers
    )
    assert page2.status_code == 200
    body2 = page2.json()
    assert len(body2["items"]) == 1
    assert body2["next_cursor"] is None
    assert {item["id"] for item in body1["items"]} | {item["id"] for item in body2["items"]} == set(
        created_ids
    )

    bad_cursor = await client.get(base, params={"cursor": "not-base64"}, headers=headers)
    assert bad_cursor.status_code == 400
    assert bad_cursor.json()["type"] == "urn:secondbrain:problem:invalid-cursor"


async def test_document_text_is_indexed_for_search(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    created = await client.post(
        f"/v1/workspaces/{tenant_id}/documents",
        json={"title": "Unique Zebra", "content": _content("pineapple body")},
        headers=headers,
    )
    assert created.status_code == 201
    doc_id = created.json()["id"]
    async with admin_engine.connect() as conn:
        match = await conn.scalar(
            text(
                "select search_vector @@ websearch_to_tsquery('simple', :q) "
                "from documents where id = :id"
            ),
            {"q": "pineapple", "id": doc_id},
        )
    assert match is True
