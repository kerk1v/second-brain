from __future__ import annotations

import io
import json
import uuid
import zipfile
from pathlib import Path

from PIL import Image

from tests.helpers import (
    FakeStorage,
    api_upload,
    auth_headers,
    seed_membership,
    seed_user,
)


def _png_bytes(width: int = 320, height: int = 180) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (width, height), color=(30, 130, 210)).save(output, format="PNG")
    return output.getvalue()


def _all_nodes(node):
    if isinstance(node, dict):
        yield node
        for child in node.get("content") or []:
            yield from _all_nodes(child)
    elif isinstance(node, list):
        for item in node:
            yield from _all_nodes(item)


def _find_node(content, node_type: str):
    return next(node for node in _all_nodes(content.get("doc")) if node.get("type") == node_type)


async def _seed_workspace_with_notes_and_attachments(client, app):
    storage = FakeStorage()
    app.state.s3_storage = storage
    headers = await auth_headers(client, "exporter@example.test")
    workspace = (await client.get("/v1/me", headers=headers)).json()["workspaces"][0]["id"]
    base = f"/v1/workspaces/{workspace}"

    space = await client.post(
        f"{base}/spaces",
        json={
            "name": "Projects",
            "kind": "project",
            "outcome": "Ship the export",
            "status": "active",
        },
        headers=headers,
    )
    assert space.status_code == 201, space.text
    space_id = space.json()["id"]

    second = await client.post(
        f"{base}/documents",
        json={"title": "Second note", "tag_names": ["beta"]},
        headers=headers,
    )
    assert second.status_code == 201, second.text
    second_id = second.json()["id"]

    first = await client.post(
        f"{base}/documents",
        json={
            "title": "First note",
            "space_id": space_id,
            "tag_names": ["alpha"],
            "summary": "A saved summary",
            "source_url": "https://example.test/article",
        },
        headers=headers,
    )
    assert first.status_code == 201, first.text
    first_id = first.json()["id"]

    png = _png_bytes()
    image = await api_upload(
        client,
        f"{base}/attachments",
        headers,
        filename="diagram.png",
        data=png,
        content_type="image/png",
        document_id=first_id,
    )
    assert image.status_code == 201, image.text
    image_id = image.json()["id"]

    file_attachment = await api_upload(
        client,
        f"{base}/attachments",
        headers,
        filename="notes.txt",
        data=b"hello",
        content_type="text/plain",
        document_id=first_id,
    )
    assert file_attachment.status_code == 201, file_attachment.text
    file_id = file_attachment.json()["id"]

    content = {
        "schema_version": 2,
        "doc": {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "See "},
                        {
                            "type": "wikiLink",
                            "attrs": {"documentId": second_id, "title": "Second note"},
                        },
                    ],
                },
                {
                    "type": "image",
                    "attrs": {
                        "attachmentId": image_id,
                        "src": None,
                        "alt": "diagram.png",
                        "title": "diagram.png",
                        "widthPercent": 50,
                        "caption": "A diagram",
                    },
                },
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "fileAttachment",
                            "attrs": {
                                "attachmentId": file_id,
                                "filename": "notes.txt",
                                "contentType": "text/plain",
                                "sizeBytes": 5,
                            },
                        }
                    ],
                },
            ],
        },
    }
    updated = await client.patch(
        f"{base}/documents/{first_id}",
        json={"content": content, "expected_version": 1},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    return {
        "headers": headers,
        "workspace": workspace,
        "first_id": first_id,
        "second_id": second_id,
        "space_id": space_id,
        "image_id": image_id,
        "file_id": file_id,
        "png": png,
    }


def _zip_json(zf: zipfile.ZipFile, name: str) -> dict:
    return json.loads(zf.read(name).decode("utf-8"))


async def test_export_zip_structure_and_import_into_new_and_existing_workspace(
    client, admin_engine, app
) -> None:
    if True:
        app.state.s3_storage = FakeStorage()
        env = await _seed_workspace_with_notes_and_attachments(client, app)
        headers = env["headers"]
        workspace = env["workspace"]

        exported = await client.get(f"/v1/workspaces/{workspace}/export.zip", headers=headers)
        assert exported.status_code == 200, exported.text
        assert exported.headers["content-type"] == "application/zip"
        assert "attachment" in exported.headers["content-disposition"]
        assert exported.headers["content-disposition"].endswith('.zip"')

        archive = zipfile.ZipFile(io.BytesIO(exported.content))
        names = set(archive.namelist())
        assert "manifest.json" in names
        root_manifest = _zip_json(archive, "manifest.json")
        assert root_manifest["format"] == "secondbrain-export"
        assert root_manifest["version"] == 1
        assert len(root_manifest["workspaces"]) == 1
        folder = root_manifest["workspaces"][0]["path"].rstrip("/")
        assert folder == "Personal"
        assert f"{folder}/manifest.json" in names
        workspace_manifest = _zip_json(archive, f"{folder}/manifest.json")
        assert workspace_manifest["workspace"]["name"] == "Personal"
        note_files = [item["file"] for item in workspace_manifest["notes"]]
        assert len(note_files) == 2
        assert all(path.startswith("Notes/") and path.endswith(".json") for path in note_files)
        assert all(f"{folder}/{path}" in names for path in note_files)
        attachment_files = [item["file"] for item in workspace_manifest["attachments"]]
        assert sorted(Path(path).name for path in attachment_files) == [
            "diagram.png",
            "notes.txt",
        ]
        assert all(path.startswith("Attachments/") for path in attachment_files)
        assert all(f"{folder}/{path}" in names for path in attachment_files)

        first_manifest = next(
            item for item in workspace_manifest["notes"] if item["title"] == "First note"
        )
        first_note = _zip_json(archive, f"{folder}/{first_manifest['file']}")
        assert first_note["summary"] == "A saved summary"
        assert first_note["source_url"] == "https://example.test/article"
        assert [tag["name"] for tag in first_note["tags"]] == ["alpha"]
        assert (
            _find_node(first_note["content"], "image")["attrs"]["attachmentId"] == env["image_id"]
        )
        assert (
            _find_node(first_note["content"], "wikiLink")["attrs"]["documentId"] == env["second_id"]
        )

        # Import into a brand-new workspace created by the importer.
        imported = await client.post(
            "/v1/import/zip",
            params={"name": "Restored workspace"},
            content=exported.content,
            headers={**headers, "content-type": "application/zip"},
        )
        assert imported.status_code == 200, imported.text
        result = imported.json()
        assert result["created_workspace"] is True
        assert result["notes_imported"] == 2
        assert result["attachments_imported"] == 2
        new_workspace = result["workspace_id"]
        assert new_workspace != workspace
        assert result["workspace_name"] == "Restored workspace"
        me = await client.get("/v1/me", headers=headers)
        assert new_workspace in [item["id"] for item in me.json()["workspaces"]]

        spaces = await client.get(f"/v1/workspaces/{new_workspace}/spaces", headers=headers)
        project_space = next(item for item in spaces.json() if item["name"] == "Projects")
        assert project_space["kind"] == "project"
        assert project_space["outcome"] == "Ship the export"

        docs = await client.get(f"/v1/workspaces/{new_workspace}/documents", headers=headers)
        assert sorted(item["title"] for item in docs.json()["items"]) == [
            "First note",
            "Second note",
        ]
        new_by_title = {item["title"]: item for item in docs.json()["items"]}
        new_first = await client.get(
            f"/v1/workspaces/{new_workspace}/documents/{new_by_title['First note']['id']}",
            headers=headers,
        )
        assert new_first.status_code == 200, new_first.text
        first_body = new_first.json()
        assert first_body["summary"] == "A saved summary"
        assert first_body["source_url"] == "https://example.test/article"
        assert first_body["space_id"] == project_space["id"]
        assert [tag["name"] for tag in first_body["tags"]] == ["alpha"]
        new_second = await client.get(
            f"/v1/workspaces/{new_workspace}/documents/{new_by_title['Second note']['id']}",
            headers=headers,
        )
        assert [tag["name"] for tag in new_second.json()["tags"]] == ["beta"]

        new_image = _find_node(first_body["content"], "image")
        new_file = _find_node(first_body["content"], "fileAttachment")
        new_wiki = _find_node(first_body["content"], "wikiLink")
        assert new_image["attrs"]["attachmentId"] != env["image_id"]
        assert new_file["attrs"]["attachmentId"] != env["file_id"]
        assert new_wiki["attrs"]["documentId"] == new_by_title["Second note"]["id"]
        assert new_image["attrs"]["caption"] == "A diagram"
        assert new_image["attrs"]["widthPercent"] == 50

        attachments = await client.get(
            f"/v1/workspaces/{new_workspace}/attachments", headers=headers
        )
        assert attachments.status_code == 200, attachments.text
        by_filename = {item["filename"]: item for item in attachments.json()}
        assert set(by_filename) == {"diagram.png", "notes.txt"}
        assert by_filename["diagram.png"]["has_preview"] is True
        assert by_filename["diagram.png"]["document_id"] == new_by_title["First note"]["id"]
        download = await client.get(
            f"/v1/workspaces/{new_workspace}/attachments/{by_filename['diagram.png']['id']}/download",
            headers=headers,
        )
        assert download.status_code == 200
        assert download.content == env["png"]
        image_preview = await client.get(
            f"/v1/workspaces/{new_workspace}/attachments/{by_filename['diagram.png']['id']}/preview",
            headers=headers,
        )
        assert image_preview.status_code == 200

        # Import the same archive into an existing workspace of the same user.
        target = await client.post(
            "/v1/workspaces", json={"name": "Existing target"}, headers=headers
        )
        assert target.status_code == 201, target.text
        target_id = target.json()["id"]
        existing_import = await client.post(
            "/v1/import/zip",
            params={"workspace_id": target_id},
            content=exported.content,
            headers={**headers, "content-type": "application/zip"},
        )
        assert existing_import.status_code == 200, existing_import.text
        existing_result = existing_import.json()
        assert existing_result["created_workspace"] is False
        assert existing_result["workspace_id"] == target_id
        assert existing_result["notes_imported"] == 2
        assert existing_result["attachments_imported"] == 2
        target_docs = await client.get(f"/v1/workspaces/{target_id}/documents", headers=headers)
        assert sorted(item["title"] for item in target_docs.json()["items"]) == [
            "First note",
            "Second note",
        ]


async def test_user_export_zip_includes_all_accessible_workspaces_with_role_scope(
    client, admin_engine, app
) -> None:
    if True:
        app.state.s3_storage = FakeStorage()
        owner_headers = await auth_headers(client, "owner-export@example.test")
        personal = (await client.get("/v1/me", headers=owner_headers)).json()["workspaces"][0]["id"]
        work = await client.post("/v1/workspaces", json={"name": "Work"}, headers=owner_headers)
        assert work.status_code == 201
        work_id = work.json()["id"]
        await client.post(
            f"/v1/workspaces/{personal}/documents",
            json={"title": "Owner personal note"},
            headers=owner_headers,
        )
        await client.post(
            f"/v1/workspaces/{work_id}/documents",
            json={"title": "Owner work note"},
            headers=owner_headers,
        )
        member_id = await seed_user(admin_engine, "member-export@example.test")
        await seed_membership(admin_engine, uuid.UUID(personal), member_id, "member")
        member_headers = await auth_headers(client, "member-export@example.test")
        await client.post(
            f"/v1/workspaces/{personal}/documents",
            json={"title": "Member personal note"},
            headers=member_headers,
        )

        exported = await client.get("/v1/me/export.zip", headers=owner_headers)
        assert exported.status_code == 200, exported.text
        archive = zipfile.ZipFile(io.BytesIO(exported.content))
        root = _zip_json(archive, "manifest.json")
        assert {item["name"] for item in root["workspaces"]} == {"Personal", "Work"}
        titles: set[str] = set()
        for item in root["workspaces"]:
            folder = item["path"].rstrip("/")
            manifest = _zip_json(archive, f"{folder}/manifest.json")
            for note_index in manifest["notes"]:
                note = _zip_json(archive, f"{folder}/{note_index['file']}")
                titles.add(note["title"])
        assert titles == {"Owner personal note", "Owner work note", "Member personal note"}

        # A member only gets their own content from the shared workspace.
        member_export = await client.get("/v1/me/export.zip", headers=member_headers)
        assert member_export.status_code == 200, member_export.text
        member_archive = zipfile.ZipFile(io.BytesIO(member_export.content))
        member_root = _zip_json(member_archive, "manifest.json")
        assert len(member_root["workspaces"]) == 1
        folder = member_root["workspaces"][0]["path"].rstrip("/")
        manifest = _zip_json(member_archive, f"{folder}/manifest.json")
        member_titles = [
            _zip_json(member_archive, f"{folder}/{item['file']}")["title"]
            for item in manifest["notes"]
        ]
        assert member_titles == ["Member personal note"]


async def test_zip_export_and_import_permissions_and_validation(client, admin_engine, app) -> None:
    if True:
        app.state.s3_storage = FakeStorage()
        owner_headers = await auth_headers(client, "zip-perm-owner@example.test")
        workspace = (await client.get("/v1/me", headers=owner_headers)).json()["workspaces"][0][
            "id"
        ]
        viewer_id = await seed_user(admin_engine, "zip-perm-viewer@example.test")
        await seed_membership(admin_engine, uuid.UUID(workspace), viewer_id, "viewer")
        viewer_headers = await auth_headers(client, "zip-perm-viewer@example.test")

        assert (await client.get(f"/v1/workspaces/{workspace}/export.zip")).status_code == 401
        assert (
            await client.get(f"/v1/workspaces/{workspace}/export.zip", headers=viewer_headers)
        ).status_code == 403
        assert (await client.get("/v1/me/export.zip")).status_code == 401
        assert (
            await client.post(
                "/v1/import/zip",
                content=b"zip",
                headers={"content-type": "application/zip"},
            )
        ).status_code == 401

        exported = await client.get(f"/v1/workspaces/{workspace}/export.zip", headers=owner_headers)
        assert exported.status_code == 200
        viewer_import = await client.post(
            "/v1/import/zip",
            params={"workspace_id": workspace},
            content=exported.content,
            headers={**viewer_headers, "content-type": "application/zip"},
        )
        assert viewer_import.status_code == 403

        not_zip = await client.post(
            "/v1/import/zip",
            content=b"not a zip",
            headers={**owner_headers, "content-type": "application/zip"},
        )
        assert not_zip.status_code == 422
        assert not_zip.json()["type"].endswith("invalid-export")

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("../escape.txt", "boom")
        traversal = await client.post(
            "/v1/import/zip",
            content=buffer.getvalue(),
            headers={**owner_headers, "content-type": "application/zip"},
        )
        assert traversal.status_code == 422
        assert traversal.json()["type"].endswith("invalid-export")
