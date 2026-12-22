from __future__ import annotations

import uuid

from sqlalchemy import select

from app.ai.embedding import embed_workspace_document
from app.models import ai_usage, tag_embeddings, tags
from tests.helpers import (
    FakeLocalRuntime,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)


def _doc_content(text: str) -> dict:
    return {
        "schema_version": 2,
        "doc": {
            "type": "doc",
            "content": [
                {"type": "paragraph", "content": [{"type": "text", "text": text}]}
            ],
        },
    }


async def _setup(client, admin_engine, *, role: str = "owner"):
    suffix = uuid.uuid4().hex[:8]
    email = f"tag-suggest-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(
        admin_engine, name="TagSuggest", slug=f"tag-suggest-{suffix}"
    )
    await seed_membership(admin_engine, tenant_id, user_id, role)
    headers = await auth_headers(client, email)
    base = f"/v1/workspaces/{tenant_id}"
    return {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "headers": headers,
        "base": base,
    }


async def _create_tag(client, env, name: str) -> dict:
    response = await client.post(
        f"{env['base']}/tags", json={"name": name}, headers=env["headers"]
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_doc(
    client, env, *, title: str, text: str, tag_names: list[str] | None = None
) -> dict:
    payload: dict = {"title": title, "content": _doc_content(text)}
    if tag_names:
        payload["tag_names"] = tag_names
    response = await client.post(
        f"{env['base']}/documents", json=payload, headers=env["headers"]
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _suggestions(client, env, document_id: str, **params) -> dict:
    response = await client.get(
        f"{env['base']}/documents/{document_id}/tag-suggestions",
        params=params,
        headers=env["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_suggestions_rank_existing_tags_and_cache_name_embeddings(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    app.state.local_runtime = runtime
    zebra = await _create_tag(client, env, "zebra")
    await _create_tag(client, env, "quantum")
    random = await _create_tag(client, env, "random")
    doc = await _create_doc(
        client,
        env,
        title="Zebra notes",
        text="Zebra stripes and equine observation",
        tag_names=["random"],
    )
    response = await _suggestions(client, env, doc["id"])
    assert response["degraded"] is False
    assert response["model"] == "intfloat/multilingual-e5-small"
    assert [item["id"] for item in response["items"]] == [zebra["id"]]
    assert response["items"][0]["name"] == "zebra"
    assert response["items"][0]["source"] == "name"
    assert response["items"][0]["score"] > 0.8
    # Already-assigned tag is never suggested.
    assert all(item["id"] != random["id"] for item in response["items"])

    async with admin_engine.connect() as conn:
        cached = (
            (
                await conn.execute(
                    select(tag_embeddings.c.tag_id, tag_embeddings.c.model).where(
                        tag_embeddings.c.tenant_id == env["tenant_id"]
                    )
                )
            )
            .mappings()
            .all()
        )
        quantum_id = (
            await conn.execute(
                select(tags.c.id).where(
                    tags.c.tenant_id == env["tenant_id"],
                    tags.c.name == "quantum",
                )
            )
        ).scalar_one()
        assert {row["tag_id"] for row in cached} == {uuid.UUID(zebra["id"]), quantum_id}
        assert all(row["model"] == "intfloat/multilingual-e5-small" for row in cached)
        usage_rows = (
            (
                await conn.execute(
                    select(ai_usage).where(
                        ai_usage.c.tenant_id == env["tenant_id"],
                        ai_usage.c.feature == "tag_suggestion",
                    )
                )
            )
            .mappings()
            .all()
        )
    assert len(usage_rows) == 1
    usage = usage_rows[0]
    assert usage["provider"] == "local"
    assert usage["credential_scope"] == "local"
    assert usage["estimated_cost"] == 0
    assert usage["input_tokens"] > 0
    assert usage["usage_is_estimated"] is True
    assert usage["status"] == "ok"

    # Second request reuses cached tag embeddings; only the note is embedded.
    inputs_before = len(runtime.embed_inputs)
    second = await _suggestions(client, env, doc["id"])
    assert [item["name"] for item in second["items"]] == ["zebra"]
    new_inputs = runtime.embed_inputs[inputs_before:]
    assert len(new_inputs) == 1
    assert "passage: " in new_inputs[0]
    assert "Zebra notes" in new_inputs[0]


async def test_suggestions_prefer_tag_centroids_from_synced_tagged_notes(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    app.state.local_runtime = runtime
    settings = await client.patch(
        f"{env['base']}/ai/settings",
        json={"semantic_enabled": True},
        headers=env["headers"],
    )
    assert settings.status_code == 200, settings.text
    farm = await _create_tag(client, env, "farm")
    await _create_tag(client, env, "quantum")
    tagged = await _create_doc(
        client,
        env,
        title="Tagged note",
        text="Zebra stripes in the field",
        tag_names=["farm"],
    )
    result = await embed_workspace_document(
        app.state.engine,
        app.state.settings,
        env["tenant_id"],
        uuid.UUID(tagged["id"]),
        runtime=runtime,
    )
    assert result["status"] == "embedded", result
    target = await _create_doc(
        client, env, title="Another zebra note", text="Zebra observation again"
    )

    response = await _suggestions(client, env, target["id"])
    items = {item["name"]: item for item in response["items"]}
    assert "farm" in items
    assert items["farm"]["source"] == "centroid"
    assert items["farm"]["id"] == farm["id"]
    assert items["farm"]["score"] > 0.86


async def test_suggestions_limit_and_auth_and_tenant_boundaries(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    app.state.local_runtime = runtime
    for name in ("zebra", "zebra photos", "zebra facts", "zebra trail"):
        await _create_tag(client, env, name)
    doc = await _create_doc(client, env, title="Zebra", text="Zebra stripes")
    response = await _suggestions(client, env, doc["id"], limit=2)
    assert len(response["items"]) == 2
    assert {item["name"] for item in response["items"]} <= {
        "zebra",
        "zebra photos",
        "zebra facts",
        "zebra trail",
    }
    assert response["items"][0]["score"] >= response["items"][1]["score"]

    # Viewer cannot request suggestions (member-only edit aid).
    viewer_email = f"tag-viewer-{uuid.uuid4().hex[:8]}@example.test"
    viewer_id = await seed_user(admin_engine, viewer_email)
    await seed_membership(admin_engine, env["tenant_id"], viewer_id, "viewer")
    viewer_headers = await auth_headers(client, viewer_email)
    forbidden = await client.get(
        f"{env['base']}/documents/{doc['id']}/tag-suggestions",
        headers=viewer_headers,
    )
    assert forbidden.status_code == 403

    # Another tenant cannot read this document through its own workspace URL.
    other = await _setup(client, admin_engine)
    outsider = await client.get(
        f"{other['base']}/documents/{doc['id']}/tag-suggestions",
        headers=other["headers"],
    )
    assert outsider.status_code == 404
    # A foreign document id cannot be used through this workspace either.
    other_doc = await _create_doc(
        client, other, title="Other zebra", text="Zebra stripes"
    )
    foreign = await client.get(
        f"{env['base']}/documents/{other_doc['id']}/tag-suggestions",
        headers=env["headers"],
    )
    assert foreign.status_code == 404
    assert foreign.json()["type"] == "urn:secondbrain:problem:document-not-found"


async def test_suggestions_degrade_when_local_model_is_unavailable(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    runtime.fail_embeddings = True
    app.state.local_runtime = runtime
    await _create_tag(client, env, "zebra")
    doc = await _create_doc(client, env, title="Zebra", text="Zebra stripes")
    response = await _suggestions(client, env, doc["id"])
    assert response["items"] == []
    assert response["degraded"] is True
    assert response["degraded_reason"] == "embedding-unavailable"
    assert response["model"] == "intfloat/multilingual-e5-small"
    async with admin_engine.connect() as conn:
        usage_rows = (
            (
                await conn.execute(
                    select(ai_usage).where(
                        ai_usage.c.tenant_id == env["tenant_id"],
                        ai_usage.c.feature == "tag_suggestion",
                    )
                )
            )
            .mappings()
            .all()
        )
    assert len(usage_rows) == 1
    assert usage_rows[0]["status"] == "error"
    assert usage_rows[0]["input_tokens"] == 0
