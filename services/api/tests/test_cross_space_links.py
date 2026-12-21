from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import document_links
from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user


def _doc(*content: dict) -> dict:
    return {"schema_version": 2, "doc": {"type": "doc", "content": list(content)}}


def _paragraph(*inline: dict) -> dict:
    return {"type": "paragraph", "content": list(inline)}


def _text(value: str) -> dict:
    return {"type": "text", "text": value}


def _wiki_link(title: str, document_id: str | None = None) -> dict:
    return {
        "type": "wikiLink",
        "attrs": {"documentId": document_id, "title": title},
    }


async def _setup(client, admin_engine):
    suffix = uuid.uuid4().hex[:8]
    email = f"cross-space-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Cross Space", slug=f"cross-space-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    return {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "headers": headers,
        "base": f"/v1/workspaces/{tenant_id}",
    }


async def _space(client, env, name: str) -> str:
    response = await client.post(
        f"{env['base']}/spaces", json={"name": name}, headers=env["headers"]
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _create(client, env, title: str, content: dict, space_id: str | None = None) -> dict:
    payload: dict = {"title": title, "content": content}
    if space_id is not None:
        payload["space_id"] = space_id
    response = await client.post(
        f"{env['base']}/documents", json=payload, headers=env["headers"]
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _links(admin_engine, tenant_id: uuid.UUID, source_id: str):
    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                select(document_links).where(
                    document_links.c.tenant_id == tenant_id,
                    document_links.c.source_document_id == uuid.UUID(source_id),
                    document_links.c.link_type == "wiki",
                )
            )
        ).mappings().all()
    return sorted(rows, key=lambda row: row["target_title"].lower())


async def test_cross_space_links_by_id_and_title_appear_in_graph_and_backlinks(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    space_a = await _space(client, env, "Alpha")
    space_b = await _space(client, env, "Beta")
    space_c = await _space(client, env, "Gamma")

    target = await _create(
        client, env, "Beta Note", _doc(_paragraph(_text("target"))), space_b
    )
    by_id = await _create(
        client,
        env,
        "Alpha Note",
        _doc(_paragraph(_text("See "), _wiki_link("Beta Note", target["id"]))),
        space_a,
    )
    by_title = await _create(
        client,
        env,
        "Gamma Note",
        _doc(_paragraph(_text("Typed [[Beta Note]]"))),
        space_c,
    )

    id_links = await _links(admin_engine, env["tenant_id"], by_id["id"])
    assert len(id_links) == 1
    assert str(id_links[0]["target_document_id"]) == target["id"]

    title_links = await _links(admin_engine, env["tenant_id"], by_title["id"])
    assert len(title_links) == 1
    assert str(title_links[0]["target_document_id"]) == target["id"]

    local = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": by_id["id"]},
        headers=env["headers"],
    )
    assert local.status_code == 200, local.text
    local_body = local.json()
    assert {by_id["id"], target["id"]} <= {node["id"] for node in local_body["nodes"]}
    assert any(
        edge["source"] == by_id["id"] and edge["target"] == target["id"]
        for edge in local_body["edges"]
    )

    workspace_graph = await client.get(
        f"{env['base']}/graph", params={"scope": "workspace"}, headers=env["headers"]
    )
    assert workspace_graph.status_code == 200
    edges = workspace_graph.json()["edges"]
    assert any(edge["source"] == by_id["id"] and edge["target"] == target["id"] for edge in edges)
    assert any(
        edge["source"] == by_title["id"] and edge["target"] == target["id"] for edge in edges
    )

    backlinks = await client.get(
        f"{env['base']}/documents/{target['id']}/backlinks", headers=env["headers"]
    )
    assert backlinks.status_code == 200
    sources = {item["id"]: item for item in backlinks.json()["items"]}
    assert set(sources) == {by_id["id"], by_title["id"]}
    assert sources[by_id["id"]]["space_id"] == space_a
    assert sources[by_title["id"]]["space_id"] == space_c


async def test_duplicate_titles_prefer_same_space_then_most_recent(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    space_a = await _space(client, env, "Alpha")
    space_b = await _space(client, env, "Beta")

    shared_a = await _create(client, env, "Shared", _doc(_paragraph(_text("a"))), space_a)
    shared_b = await _create(client, env, "Shared", _doc(_paragraph(_text("b"))), space_b)
    # Make space B's note the most recently updated of the two duplicates.
    bumped = await client.patch(
        f"{env['base']}/documents/{shared_b['id']}",
        json={
            "expected_version": 1,
            "content": _doc(_paragraph(_text("b updated"))),
        },
        headers=env["headers"],
    )
    assert bumped.status_code == 200, bumped.text

    source_a = await _create(
        client,
        env,
        "From A",
        _doc(_paragraph(_wiki_link("Shared"))),
        space_a,
    )
    source_b = await _create(
        client,
        env,
        "From B",
        _doc(_paragraph(_wiki_link("Shared"))),
        space_b,
    )
    source_inbox = await _create(
        client, env, "From Inbox", _doc(_paragraph(_wiki_link("Shared")))
    )

    links_a = await _links(admin_engine, env["tenant_id"], source_a["id"])
    assert str(links_a[0]["target_document_id"]) == shared_a["id"]
    links_b = await _links(admin_engine, env["tenant_id"], source_b["id"])
    assert str(links_b[0]["target_document_id"]) == shared_b["id"]
    links_inbox = await _links(admin_engine, env["tenant_id"], source_inbox["id"])
    assert str(links_inbox[0]["target_document_id"]) == shared_b["id"]


async def test_rename_does_not_retarget_links_already_resolved_to_another_note(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    space_a = await _space(client, env, "Alpha")
    space_b = await _space(client, env, "Beta")

    keep = await _create(client, env, "Alpha", _doc(_paragraph(_text("keep"))), space_a)
    source = await _create(
        client,
        env,
        "Source",
        _doc(_paragraph(_wiki_link("Alpha", keep["id"]))),
        space_a,
    )
    other = await _create(client, env, "Old Name", _doc(_paragraph(_text("other"))), space_b)
    unresolved = await _create(
        client,
        env,
        "Typed",
        _doc(_paragraph(_text("[[Alpha]]"))),
        space_a,
    )
    # Resolve the typed link while it still matches the existing Alpha note.
    typed_links = await _links(admin_engine, env["tenant_id"], unresolved["id"])
    assert str(typed_links[0]["target_document_id"]) == keep["id"]

    renamed = await client.patch(
        f"{env['base']}/documents/{other['id']}",
        json={"expected_version": 1, "title": "Alpha"},
        headers=env["headers"],
    )
    assert renamed.status_code == 200, renamed.text

    links = await _links(admin_engine, env["tenant_id"], source["id"])
    assert str(links[0]["target_document_id"]) == keep["id"]


async def test_cross_space_links_survive_moves_and_space_deletion(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    space_a = await _space(client, env, "Alpha")
    space_b = await _space(client, env, "Beta")
    space_c = await _space(client, env, "Gamma")

    target = await _create(
        client, env, "Moving Target", _doc(_paragraph(_text("x"))), space_b
    )
    source = await _create(
        client,
        env,
        "Source",
        _doc(_paragraph(_wiki_link("Moving Target", target["id"]))),
        space_a,
    )
    moved = await client.patch(
        f"{env['base']}/documents/{target['id']}",
        json={"expected_version": 1, "space_id": space_c},
        headers=env["headers"],
    )
    assert moved.status_code == 200, moved.text
    deleted = await client.delete(f"{env['base']}/spaces/{space_c}", headers=env["headers"])
    assert deleted.status_code == 204

    links = await _links(admin_engine, env["tenant_id"], source["id"])
    assert str(links[0]["target_document_id"]) == target["id"]
    graph = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": source["id"]},
        headers=env["headers"],
    )
    assert graph.status_code == 200
    assert any(
        edge["source"] == source["id"] and edge["target"] == target["id"]
        for edge in graph.json()["edges"]
    )


async def test_link_picker_document_list_spans_all_spaces(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    space_a = await _space(client, env, "Alpha")
    space_b = await _space(client, env, "Beta")
    note_a = await _create(client, env, "Quarterly Alpha", _doc(_paragraph(_text("a"))), space_a)
    note_b = await _create(client, env, "Quarterly Beta", _doc(_paragraph(_text("b"))), space_b)
    note_inbox = await _create(
        client, env, "Quarterly Inbox", _doc(_paragraph(_text("i")))
    )

    all_results = await client.get(
        f"{env['base']}/documents",
        params={"q": "quarterly", "limit": 20},
        headers=env["headers"],
    )
    assert all_results.status_code == 200
    assert {item["id"] for item in all_results.json()["items"]} == {
        note_a["id"],
        note_b["id"],
        note_inbox["id"],
    }

    filtered = await client.get(
        f"{env['base']}/documents",
        params={"q": "quarterly", "space_id": space_a},
        headers=env["headers"],
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["items"]] == [note_a["id"]]
