from __future__ import annotations

import uuid

from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user


def _content(*texts: str) -> dict:
    return {
        "schema_version": 1,
        "blocks": [
            {"type": "paragraph", "content": [{"type": "text", "text": text}]} for text in texts
        ],
    }


async def _setup(client, admin_engine, email: str, slug: str):
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(
        admin_engine, name="Search", slug=f"{slug}-{uuid.uuid4().hex[:6]}"
    )
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    return user_id, tenant_id, await auth_headers(client, email)


async def test_fts_search_snippets_ranking_and_filters(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine, "search@example.test", "search-ws")
    base = f"/v1/workspaces/{tenant_id}"
    space = await client.post(f"{base}/spaces", json={"name": "Ideas"}, headers=headers)
    space_id = space.json()["id"]

    a = await client.post(
        f"{base}/documents",
        json={
            "title": "Zebra guide",
            "content": _content("All about zebras and their stripes"),
            "tag_names": ["animals"],
        },
        headers=headers,
    )
    b = await client.post(
        f"{base}/documents",
        json={
            "title": "Unrelated",
            "content": _content("Zebra mentioned only in the body"),
            "space_id": space_id,
        },
        headers=headers,
    )
    c = await client.post(
        f"{base}/documents",
        json={"title": "Other", "content": _content("completely different")},
        headers=headers,
    )
    hidden = await client.post(
        f"{base}/documents",
        json={"title": "Zebra deleted", "content": _content("zebra")},
        headers=headers,
    )
    await client.delete(f"{base}/documents/{hidden.json()['id']}", headers=headers)

    result = await client.get(f"{base}/search", params={"q": "zebra"}, headers=headers)
    assert result.status_code == 200
    body = result.json()
    assert body["total"] == 2
    ids = [item["id"] for item in body["items"]]
    assert ids == [a.json()["id"], b.json()["id"]]
    assert "zebra" in body["items"][0]["snippet"].lower()
    assert body["items"][0]["rank"] >= body["items"][1]["rank"]
    assert "<mark>" not in body["items"][0]["snippet"]
    assert "<script" not in body["items"][0]["snippet"].lower()

    by_tag = await client.get(
        f"{base}/search", params={"q": "zebra", "tag": "ANIMALS"}, headers=headers
    )
    assert [item["id"] for item in by_tag.json()["items"]] == [a.json()["id"]]

    by_space = await client.get(
        f"{base}/search", params={"q": "zebra", "space_id": space_id}, headers=headers
    )
    assert [item["id"] for item in by_space.json()["items"]] == [b.json()["id"]]

    no_attach = await client.get(
        f"{base}/search", params={"q": "zebra", "has_attachment": "true"}, headers=headers
    )
    assert no_attach.json()["items"] == []

    paged = await client.get(
        f"{base}/search", params={"q": "zebra", "limit": 1, "offset": 1}, headers=headers
    )
    assert paged.json()["total"] == 2
    assert [item["id"] for item in paged.json()["items"]] == [b.json()["id"]]

    # Client-supplied injection text is treated as query text, not SQL.
    weird = await client.get(f"{base}/search", params={"q": "zebra' OR 1=1 --"}, headers=headers)
    assert weird.status_code == 200
    _ = c


async def test_search_is_tenant_scoped(client, admin_engine) -> None:
    _, tenant_a, headers_a = await _setup(client, admin_engine, "sa@example.test", "sa-ws")
    _, tenant_b, headers_b = await _setup(client, admin_engine, "sb@example.test", "sb-ws")
    await client.post(
        f"/v1/workspaces/{tenant_a}/documents",
        json={"title": "Secret Zebra", "content": _content("zebra")},
        headers=headers_a,
    )
    other = await client.get(
        f"/v1/workspaces/{tenant_a}/search", params={"q": "zebra"}, headers=headers_b
    )
    assert other.status_code == 403
    own = await client.get(
        f"/v1/workspaces/{tenant_b}/search", params={"q": "zebra"}, headers=headers_b
    )
    assert own.json()["items"] == []
