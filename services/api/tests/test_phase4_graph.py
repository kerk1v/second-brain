from __future__ import annotations

import uuid

from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user


def _content(text_body: str) -> dict:
    return {
        "schema_version": 1,
        "blocks": [{"type": "paragraph", "content": [{"type": "text", "text": text_body}]}],
    }


async def _setup(client, admin_engine):
    suffix = uuid.uuid4().hex[:8]
    email = f"graph-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Graph", slug=f"graph-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    return {"user_id": user_id, "tenant_id": tenant_id, "headers": headers,
            "base": f"/v1/workspaces/{tenant_id}"}


async def _doc(client, env, title: str, text_body: str = ""):
    response = await client.post(
        f"{env['base']}/documents",
        json={"title": title, "content": _content(text_body or "Note body")},
        headers=env["headers"],
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_local_graph_depth_ghosts_soft_deleted_and_tenant_isolation(
    client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    target = await _doc(client, env, "Target Note")
    middle = await _doc(client, env, "Middle", "Links to [[Target Note]]")
    deleted = await _doc(client, env, "Deleted Note")
    start = await _doc(
        client,
        env,
        "Start",
        "Links to [[Middle]], [[Missing Future Note]] and [[Deleted Note]]",
    )
    # A link to a soft-deleted note should not surface it as a node or ghost.
    await client.delete(f"{env['base']}/documents/{deleted}", headers=env["headers"])

    local = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": start, "depth": 1},
        headers=env["headers"],
    )
    assert local.status_code == 200, local.text
    body = local.json()
    assert body["scope"] == "local"
    assert body["depth"] == 1
    node_ids = {node["id"] for node in body["nodes"]}
    assert middle in node_ids
    assert target not in node_ids
    ghosts = [node for node in body["nodes"] if node["kind"] == "ghost"]
    assert len(ghosts) == 1
    assert ghosts[0]["title"] == "Missing Future Note"
    assert deleted not in node_ids
    edge_pairs = {(edge["source"], edge["target"]) for edge in body["edges"]}
    assert (start, middle) in edge_pairs
    assert (start, ghosts[0]["id"]) in edge_pairs
    assert all(deleted not in pair for pair in edge_pairs)
    degrees = {node["id"]: node["degree"] for node in body["nodes"]}
    assert degrees[middle] == 1
    assert degrees[start] == 2

    depth2 = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": start, "depth": 2},
        headers=env["headers"],
    )
    assert depth2.status_code == 200
    node_ids2 = {node["id"] for node in depth2.json()["nodes"]}
    assert target in node_ids2
    assert middle in node_ids2

    missing_doc = await client.get(
        f"{env['base']}/graph", params={"scope": "local"}, headers=env["headers"]
    )
    assert missing_doc.status_code == 422
    unknown = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": str(uuid.uuid4())},
        headers=env["headers"],
    )
    assert unknown.status_code == 404

    other = await _setup(client, admin_engine)
    denied = await client.get(
        f"{env['base']}/graph",
        params={"scope": "local", "document_id": start},
        headers=other["headers"],
    )
    assert denied.status_code == 403


async def test_workspace_graph_caps_and_truncation(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    a = await _doc(client, env, "Alpha")
    b = await _doc(client, env, "Beta", "See [[Alpha]]")
    c = await _doc(client, env, "Gamma", "See [[Beta]]")
    deleted = await _doc(client, env, "Gone")
    await client.delete(f"{env['base']}/documents/{deleted}", headers=env["headers"])

    full = await client.get(
        f"{env['base']}/graph", params={"scope": "workspace"}, headers=env["headers"]
    )
    assert full.status_code == 200, full.text
    body = full.json()
    assert body["scope"] == "workspace"
    ids = {node["id"] for node in body["nodes"]}
    assert {a, b, c} <= ids
    assert deleted not in ids
    assert body["truncated"] is False
    assert body["total_nodes"] == 3
    edges = {(edge["source"], edge["target"]) for edge in body["edges"]}
    assert (b, a) in edges
    assert (c, b) in edges

    capped = await client.get(
        f"{env['base']}/graph",
        params={"scope": "workspace", "limit": 2},
        headers=env["headers"],
    )
    assert capped.status_code == 200
    capped_body = capped.json()
    assert len(capped_body["nodes"]) == 2
    assert capped_body["truncated"] is True
    assert capped_body["total_nodes"] == 3
