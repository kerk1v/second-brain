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
    email = f"links-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Links", slug=f"links-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    return {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "headers": headers,
        "base": f"/v1/workspaces/{tenant_id}",
    }


async def _create(client, env, title: str, content: dict) -> dict:
    response = await client.post(
        f"{env['base']}/documents",
        json={"title": title, "content": content},
        headers=env["headers"],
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


async def test_wikilink_node_links_directly_and_shows_in_graph(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    target = await _create(
        client, env, "Target Note", _doc(_paragraph(_text("target body")))
    )
    source = await _create(
        client,
        env,
        "Source Note",
        _doc(
            _paragraph(
                _text("See "),
                _wiki_link("Target Note", target["id"]),
                _text(" for details"),
            )
        ),
    )
    assert source["plaintext"] == "See [[Target Note]] for details"
    links = await _links(admin_engine, env["tenant_id"], source["id"])
    assert len(links) == 1
    assert str(links[0]["target_document_id"]) == target["id"]
    assert links[0]["target_title"] == "Target Note"

    graph = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": source["id"]},
        headers=env["headers"],
    )
    assert graph.status_code == 200, graph.text
    body = graph.json()
    ids = {node["id"] for node in body["nodes"]}
    assert {source["id"], target["id"]} <= ids
    assert any(
        edge["source"] == source["id"] and edge["target"] == target["id"]
        for edge in body["edges"]
    )
    workspace_graph = await client.get(
        f"{env['base']}/graph", params={"scope": "workspace"}, headers=env["headers"]
    )
    assert any(
        edge["source"] == source["id"] and edge["target"] == target["id"]
        for edge in workspace_graph.json()["edges"]
    )
    backlinks = await client.get(
        f"{env['base']}/documents/{target['id']}/backlinks", headers=env["headers"]
    )
    assert [item["id"] for item in backlinks.json()["items"]] == [source["id"]]


async def test_wikilink_node_resolves_by_title_and_unresolved_becomes_ghost(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    target = await _create(client, env, "Existing Note", _doc(_paragraph(_text("x"))))
    source = await _create(
        client,
        env,
        "Source",
        _doc(
            _paragraph(
                _wiki_link("Existing Note"),
                _text(" and "),
                _wiki_link("Future Note"),
            )
        ),
    )
    links = await _links(admin_engine, env["tenant_id"], source["id"])
    assert len(links) == 2
    by_title = {row["target_title"]: row for row in links}
    assert str(by_title["Existing Note"]["target_document_id"]) == target["id"]
    assert by_title["Future Note"]["target_document_id"] is None

    graph = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": source["id"]},
        headers=env["headers"],
    )
    assert graph.status_code == 200
    nodes = graph.json()["nodes"]
    assert any(node["id"] == target["id"] for node in nodes)
    ghosts = [node for node in nodes if node["kind"] == "ghost"]
    assert [ghost["title"] for ghost in ghosts] == ["Future Note"]


async def test_wikilink_node_does_not_link_to_deleted_or_cross_tenant_documents(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    other_env = await _setup(client, admin_engine)
    foreign = await _create(
        client, other_env, "Foreign Note", _doc(_paragraph(_text("secret")))
    )
    deleted = await _create(client, env, "Deleted Note", _doc(_paragraph(_text("gone"))))
    deleted_resp = await client.delete(
        f"{env['base']}/documents/{deleted['id']}", headers=env["headers"]
    )
    assert deleted_resp.status_code == 204

    source = await _create(
        client,
        env,
        "Source",
        _doc(
            _paragraph(
                _wiki_link("Foreign Note", foreign["id"]),
                _text(" "),
                _wiki_link("Deleted Note", deleted["id"]),
            )
        ),
    )
    links = await _links(admin_engine, env["tenant_id"], source["id"])
    # IDs that are not live in this tenant fall back to title resolution and
    # remain unresolved (ghost) rather than pointing at foreign/deleted rows.
    assert len(links) == 2
    assert all(row["target_document_id"] is None for row in links)
    assert {row["target_title"] for row in links} == {"Foreign Note", "Deleted Note"}

    graph = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": source["id"]},
        headers=env["headers"],
    )
    ghost_titles = {node["title"] for node in graph.json()["nodes"] if node["kind"] == "ghost"}
    assert ghost_titles == {"Foreign Note", "Deleted Note"}


async def test_plaintext_wiki_links_still_work_and_dedupe_with_nodes(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    target = await _create(client, env, "Target", _doc(_paragraph(_text("x"))))
    source = await _create(
        client,
        env,
        "Source",
        _doc(
            _paragraph(
                _text("Typed [[Target]] and "),
                _wiki_link("Target", target["id"]),
                _text(" plus [[Missing]]"),
            )
        ),
    )
    links = await _links(admin_engine, env["tenant_id"], source["id"])
    titles = [row["target_title"] for row in links]
    assert titles == ["Missing", "Target"]
    target_row = next(row for row in links if row["target_title"] == "Target")
    assert str(target_row["target_document_id"]) == target["id"]


async def test_document_list_title_filter_for_link_picker(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    other = await _setup(client, admin_engine)
    await _create(client, env, "Quarterly Planning", _doc(_paragraph(_text("a"))))
    await _create(client, env, "Meeting Notes", _doc(_paragraph(_text("b"))))
    await _create(client, other, "Quarterly Secret", _doc(_paragraph(_text("c"))))

    filtered = await client.get(
        f"{env['base']}/documents",
        params={"q": "quarter"},
        headers=env["headers"],
    )
    assert filtered.status_code == 200, filtered.text
    titles = [item["title"] for item in filtered.json()["items"]]
    assert titles == ["Quarterly Planning"]
    all_docs = await client.get(f"{env['base']}/documents", headers=env["headers"])
    assert len(all_docs.json()["items"]) == 2
