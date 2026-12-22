from __future__ import annotations

import uuid

from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user


def _doc_content(text: str) -> dict:
    return {
        "schema_version": 2,
        "doc": {
            "type": "doc",
            "content": [
                {"type": "paragraph", "content": [{"type": "text", "text": text}]},
                {
                    "type": "heading",
                    "attrs": {"level": 2},
                    "content": [{"type": "text", "text": "Details"}],
                },
                {
                    "type": "bulletList",
                    "content": [
                        {
                            "type": "listItem",
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [
                                        {
                                            "type": "text",
                                            "text": "one",
                                            "marks": [{"type": "highlight"}],
                                        },
                                        {"type": "text", "text": " and "},
                                        {
                                            "type": "text",
                                            "text": "two",
                                            "marks": [{"type": "bold"}],
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                },
            ],
        },
    }


async def _setup(client, admin_engine):
    suffix = uuid.uuid4().hex[:8]
    email = f"para-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="PARA", slug=f"para-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    base = f"/v1/workspaces/{tenant_id}"
    return {"user_id": user_id, "tenant_id": tenant_id, "headers": headers, "base": base}


async def _space(client, env, name: str, **extra) -> dict:
    response = await client.post(
        f"{env['base']}/spaces", json={"name": name, **extra}, headers=env["headers"]
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _doc(client, env, title: str, text: str = "body", **extra) -> dict:
    response = await client.post(
        f"{env['base']}/documents",
        json={"title": title, "content": _doc_content(text), **extra},
        headers=env["headers"],
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_spaces_have_para_kinds_project_fields_and_archive(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    project = await _space(
        client,
        env,
        "Website launch",
        kind="project",
        outcome="Launch the new site",
        status="active",
        due_date="2026-12-31",
    )
    assert project["kind"] == "project"
    assert project["outcome"] == "Launch the new site"
    assert project["status"] == "active"
    assert project["due_date"] == "2026-12-31"
    assert project["archived_at"] is None

    patched = await client.patch(
        f"{env['base']}/spaces/{project['id']}",
        json={"status": "completed", "outcome": "Shipped", "archived": True},
        headers=env["headers"],
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["status"] == "completed"
    assert patched.json()["outcome"] == "Shipped"
    assert patched.json()["archived_at"] is not None

    listed = await client.get(f"{env['base']}/spaces", headers=env["headers"])
    assert listed.json() == []
    with_archived = await client.get(
        f"{env['base']}/spaces", params={"include_archived": "true"}, headers=env["headers"]
    )
    assert [s["id"] for s in with_archived.json()] == [project["id"]]
    by_kind = await client.get(
        f"{env['base']}/spaces",
        params={"include_archived": "true", "kind": "project"},
        headers=env["headers"],
    )
    assert [s["id"] for s in by_kind.json()] == [project["id"]]

    bad = await client.post(
        f"{env['base']}/spaces",
        json={"name": "Bad", "kind": "someday"},
        headers=env["headers"],
    )
    assert bad.status_code == 422


async def test_para_starter_spaces_are_idempotent(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    first = await client.post(f"{env['base']}/spaces/para", headers=env["headers"])
    assert first.status_code == 201, first.text
    created = first.json()
    assert [(s["name"], s["kind"]) for s in created] == [
        ("Projects", "project"),
        ("Areas", "area"),
        ("Resources", "resource"),
        ("Archive", "archive"),
    ]
    second = await client.post(f"{env['base']}/spaces/para", headers=env["headers"])
    assert second.status_code == 201
    assert second.json() == []
    listed = await client.get(f"{env['base']}/spaces", headers=env["headers"])
    assert len(listed.json()) == 4


async def test_para_starter_spaces_restore_archived_spaces(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    first = await client.post(f"{env['base']}/spaces/para", headers=env["headers"])
    assert first.status_code == 201
    for space in first.json():
        archived = await client.patch(
            f"{env['base']}/spaces/{space['id']}",
            json={"archived": True},
            headers=env["headers"],
        )
        assert archived.status_code == 200
    listed = await client.get(f"{env['base']}/spaces", headers=env["headers"])
    assert listed.json() == []

    restored = await client.post(f"{env['base']}/spaces/para", headers=env["headers"])
    assert restored.status_code == 201, restored.text
    rows = restored.json()
    assert [(s["name"], s["kind"]) for s in rows] == [
        ("Projects", "project"),
        ("Areas", "area"),
        ("Resources", "resource"),
        ("Archive", "archive"),
    ]
    assert all(s["archived_at"] is None for s in rows)
    listed_again = await client.get(f"{env['base']}/spaces", headers=env["headers"])
    assert {s["kind"] for s in listed_again.json()} == {
        "project",
        "area",
        "resource",
        "archive",
    }
    # Pressing again does nothing while the spaces are active.
    third = await client.post(f"{env['base']}/spaces/para", headers=env["headers"])
    assert third.status_code == 201
    assert third.json() == []


async def test_archived_space_can_be_permanently_deleted(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    other = await _setup(client, admin_engine)
    space = await _space(client, env, "Old project", kind="project")
    note = await _doc(client, env, "Note in old project", "body", space_id=space["id"])
    assert note["space_id"] == space["id"]

    not_archived = await client.delete(
        f"{env['base']}/spaces/{space['id']}/permanent", headers=env["headers"]
    )
    assert not_archived.status_code == 409
    assert not_archived.json()["type"] == "urn:secondbrain:problem:space-not-archived"

    archived = await client.patch(
        f"{env['base']}/spaces/{space['id']}",
        json={"archived": True},
        headers=env["headers"],
    )
    assert archived.status_code == 200

    viewer_email = f"para-viewer-{uuid.uuid4().hex[:8]}@example.test"
    viewer_id = await seed_user(admin_engine, viewer_email)
    await seed_membership(admin_engine, env["tenant_id"], viewer_id, "viewer")
    viewer_headers = await auth_headers(client, viewer_email)
    denied = await client.delete(
        f"{env['base']}/spaces/{space['id']}/permanent", headers=viewer_headers
    )
    assert denied.status_code == 403

    cross_tenant = await client.delete(
        f"{other['base']}/spaces/{space['id']}/permanent", headers=other["headers"]
    )
    assert cross_tenant.status_code == 404

    deleted = await client.delete(
        f"{env['base']}/spaces/{space['id']}/permanent", headers=env["headers"]
    )
    assert deleted.status_code == 204
    listed = await client.get(
        f"{env['base']}/spaces", params={"include_archived": "true"}, headers=env["headers"]
    )
    assert listed.json() == []
    moved = await client.get(
        f"{env['base']}/documents/{note['id']}", headers=env["headers"]
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["space_id"] is None
    assert moved.json()["inbox"] is True
    again = await client.delete(
        f"{env['base']}/spaces/{space['id']}/permanent", headers=env["headers"]
    )
    assert again.status_code == 404


async def test_para_starter_spaces_use_localized_names(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    response = await client.post(
        f"{env['base']}/spaces/para", params={"locale": "de"}, headers=env["headers"]
    )
    assert response.status_code == 201, response.text
    assert [(s["name"], s["kind"]) for s in response.json()] == [
        ("Projekte", "project"),
        ("Bereiche", "area"),
        ("Ressourcen", "resource"),
        ("Archiv", "archive"),
    ]
    # Existing kinds are not duplicated or renamed on a second localized call.
    again = await client.post(
        f"{env['base']}/spaces/para", params={"locale": "fr"}, headers=env["headers"]
    )
    assert again.status_code == 201
    assert again.json() == []

    invalid = await client.post(
        f"{env['base']}/spaces/para", params={"locale": "xx"}, headers=env["headers"]
    )
    assert invalid.status_code == 422


async def test_para_starter_spaces_fall_back_to_saved_locale(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    saved = await client.put(
        f"{env['base']}/preferences",
        json={"locale": "uk"},
        headers=env["headers"],
    )
    assert saved.status_code == 200, saved.text
    response = await client.post(f"{env['base']}/spaces/para", headers=env["headers"])
    assert response.status_code == 201, response.text
    assert [s["name"] for s in response.json()] == [
        "Проєкти",
        "Сфери",
        "Ресурси",
        "Архів",
    ]


async def test_document_archive_summary_source_and_smart_lists(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    project = await _space(client, env, "Project", kind="project", status="active")
    await _space(client, env, "Area", kind="area")
    await _space(client, env, "Archive", kind="archive")

    active = await _doc(
        client,
        env,
        "Active note",
        space_id=project["id"],
        summary="Key points here",
        source_url="https://example.com/article",
    )
    assert active["summary"] == "Key points here"
    assert active["source_url"] == "https://example.com/article"

    inbox_doc = await client.post(
        f"{env['base']}/capture",
        json={"text": "Quick thought", "source_url": "https://example.org/page"},
        headers=env["headers"],
    )
    assert inbox_doc.status_code == 201, inbox_doc.text
    captured = inbox_doc.json()
    assert captured["source_url"] == "https://example.org/page"
    assert captured["inbox"] is True

    url_only = await client.post(
        f"{env['base']}/capture",
        json={"source_url": "https://example.net/deep/page"},
        headers=env["headers"],
    )
    assert url_only.status_code == 201, url_only.text
    assert "example.net" in url_only.json()["title"]

    space_capture = await client.post(
        f"{env['base']}/capture",
        json={"text": "Project capture", "space_id": project["id"]},
        headers=env["headers"],
    )
    assert space_capture.status_code == 201
    assert space_capture.json()["space_id"] == project["id"]
    assert space_capture.json()["inbox"] is False

    invalid = await client.post(
        f"{env['base']}/capture",
        json={"source_url": "javascript:alert(1)"},
        headers=env["headers"],
    )
    assert invalid.status_code == 422

    archived = await client.patch(
        f"{env['base']}/documents/{active['id']}",
        json={
            "expected_version": active["version"],
            "archived": True,
            "summary": "Updated summary",
            "source_url": "https://example.com/updated",
        },
        headers=env["headers"],
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["archived_at"] is not None
    assert archived.json()["summary"] == "Updated summary"
    assert archived.json()["source_url"] == "https://example.com/updated"

    default_list = await client.get(f"{env['base']}/documents", headers=env["headers"])
    ids = {item["id"] for item in default_list.json()["items"]}
    assert active["id"] not in ids
    assert captured["id"] in ids

    archived_only = await client.get(
        f"{env['base']}/documents",
        params={"archived": "only"},
        headers=env["headers"],
    )
    assert [item["id"] for item in archived_only.json()["items"]] == [active["id"]]

    project_docs = await client.get(
        f"{env['base']}/documents",
        params={"space_kind": "project", "space_status": "active"},
        headers=env["headers"],
    )
    assert space_capture.json()["id"] in {
        item["id"] for item in project_docs.json()["items"]
    }

    summary_endpoint = await client.post(
        f"{env['base']}/documents/{captured['id']}/summary",
        json={"summary": "AI generated key points"},
        headers=env["headers"],
    )
    assert summary_endpoint.status_code == 200, summary_endpoint.text
    assert summary_endpoint.json()["summary"] == "AI generated key points"

    distilled = await client.get(
        f"{env['base']}/documents",
        params={"has_summary": "true"},
        headers=env["headers"],
    )
    assert {item["id"] for item in distilled.json()["items"]} == {captured["id"]}

    unarchived = await client.patch(
        f"{env['base']}/documents/{active['id']}",
        json={"expected_version": archived.json()["version"], "archived": False},
        headers=env["headers"],
    )
    assert unarchived.status_code == 200
    assert unarchived.json()["archived_at"] is None

    smart = await client.get(f"{env['base']}/smart-lists", headers=env["headers"])
    assert smart.status_code == 200, smart.text
    counts = {item["id"]: item["count"] for item in smart.json()["items"]}
    assert counts["inbox"] == 2
    assert counts["projects"] == 2
    assert counts["areas"] == 0
    assert counts["resources"] == 0
    assert counts["archive"] == 0
    assert counts["distilled"] == 2


async def test_markdown_export_and_share_links(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    doc = await _doc(
        client,
        env,
        "Markdown note",
        "Hello world",
        summary="Short summary",
        source_url="https://example.com/source",
    )
    export = await client.get(
        f"{env['base']}/documents/{doc['id']}/export/markdown", headers=env["headers"]
    )
    assert export.status_code == 200, export.text
    assert export.headers["content-type"].startswith("text/markdown")
    body = export.text
    assert body.startswith("# Markdown note")
    assert "**Summary:** Short summary" in body
    assert "Source: <https://example.com/source>" in body
    assert "Hello world" in body
    assert "## Details" in body
    assert "==one==" in body
    assert "**two**" in body

    created = await client.post(
        f"{env['base']}/documents/{doc['id']}/share-links",
        json={"expires_in_days": 7},
        headers=env["headers"],
    )
    assert created.status_code == 201, created.text
    link = created.json()
    assert link["token"] and link["path"] == f"/share/{link['token']}"

    public = await client.get(f"/v1/share/{link['token']}")
    assert public.status_code == 200, public.text
    shared = public.json()
    assert shared["title"] == "Markdown note"
    assert shared["summary"] == "Short summary"
    assert "Hello world" in shared["plaintext"]

    listed = await client.get(
        f"{env['base']}/documents/{doc['id']}/share-links", headers=env["headers"]
    )
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0].get("token") is None

    other = await _setup(client, admin_engine)
    cross = await client.get(
        f"{other['base']}/documents/{doc['id']}/share-links", headers=other["headers"]
    )
    assert cross.status_code == 404
    cross_create = await client.post(
        f"{other['base']}/documents/{doc['id']}/share-links",
        json={},
        headers=other["headers"],
    )
    assert cross_create.status_code == 404

    revoked = await client.delete(
        f"{env['base']}/documents/{doc['id']}/share-links/{link['id']}",
        headers=env["headers"],
    )
    assert revoked.status_code == 204
    gone = await client.get(f"/v1/share/{link['token']}")
    assert gone.status_code == 404


async def test_search_excludes_archived_notes_unless_requested(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    doc = await _doc(client, env, "Marmot research", "marmot burrows in alpine meadows")
    archived = await client.patch(
        f"{env['base']}/documents/{doc['id']}",
        json={"expected_version": doc["version"], "archived": True},
        headers=env["headers"],
    )
    assert archived.status_code == 200
    default = await client.get(
        f"{env['base']}/search", params={"q": "marmot"}, headers=env["headers"]
    )
    assert default.status_code == 200, default.text
    assert default.json()["items"] == []
    included = await client.get(
        f"{env['base']}/search",
        params={"q": "marmot", "include_archived": "true"},
        headers=env["headers"],
    )
    assert included.status_code == 200
    assert [item["id"] for item in included.json()["items"]] == [doc["id"]]
