from __future__ import annotations

import uuid

from app.attachments.policy import is_allowed_content_type, resolve_content_type
from app.documents.markdown import document_to_markdown
from app.documents.plaintext import extract_plaintext
from tests.helpers import (
    FakeStorage,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)


def _key_from_url(url: str) -> str:
    return url.split("silo-api.test/", 1)[1].split("?", 1)[0]


async def _setup(client, admin_engine, email="cards@example.test"):
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(
        admin_engine, name="File cards", slug=f"cards-{uuid.uuid4().hex[:10]}"
    )
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    doc = await client.post(
        f"/v1/workspaces/{tenant_id}/documents",
        json={"title": "File cards"},
        headers=headers,
    )
    assert doc.status_code == 201, doc.text
    return user_id, tenant_id, headers, doc.json()["id"]


async def _upload(client, storage: FakeStorage, base: str, headers, payload: dict, data: bytes):
    presign = await client.post(base + "/presign", json=payload, headers=headers)
    assert presign.status_code == 201, presign.text
    slot = presign.json()
    key = _key_from_url(slot["upload_url"])
    storage.put(key, data, slot["headers"]["Content-Type"])
    confirmed = await client.post(
        f"{base}/{slot['attachment_id']}/confirm", json={}, headers=headers
    )
    assert confirmed.status_code == 200, confirmed.text
    return slot, confirmed.json()


def test_resolve_content_type_maps_extensions_and_rejects_unknown() -> None:
    assert resolve_content_type("", "script.py") == "text/plain"
    assert resolve_content_type("application/octet-stream", "notes.csv") == "text/csv"
    assert resolve_content_type("application/vnd.ms-excel", "data.csv") is None
    assert resolve_content_type("application/octet-stream", "slides.key") == (
        "application/vnd.apple.keynote"
    )
    assert resolve_content_type("application/octet-stream", "photo.heic") == "image/heic"
    assert resolve_content_type("application/octet-stream", "clip.mov") == "video/quicktime"
    assert resolve_content_type("application/octet-stream", "book.epub") == (
        "application/epub+zip"
    )
    assert resolve_content_type("application/octet-stream", "evil.zip") is None
    assert resolve_content_type("application/zip", "fake.txt") is None
    assert resolve_content_type("image/svg+xml", "logo.svg") == "image/svg+xml"
    assert resolve_content_type("text/html", "page.html") == "text/html"

    for allowed in (
        "image/avif",
        "image/bmp",
        "image/tiff",
        "text/csv",
        "application/json",
        "application/xml",
        "application/rtf",
        "application/epub+zip",
        "application/vnd.apple.pages",
        "audio/mpeg",
        "video/mp4",
        "image/svg+xml",
        "text/html",
    ):
        assert is_allowed_content_type(allowed), allowed
    for rejected in ("application/zip", "application/x-msdownload", "message/rfc822"):
        assert not is_allowed_content_type(rejected), rejected


async def test_presign_accepts_expanded_types_with_extension_fallback(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, doc_id = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    cases = [
        ("main.py", "", "text/plain"),
        ("data.csv", "application/octet-stream", "text/csv"),
        ("photo.heic", "application/octet-stream", "image/heic"),
        ("deck.key", "application/octet-stream", "application/vnd.apple.keynote"),
        ("clip.mp4", "video/mp4", "video/mp4"),
        ("song.flac", "audio/flac", "audio/flac"),
        ("notes.rtf", "application/rtf", "application/rtf"),
        ("page.html", "text/html", "text/html"),
        ("logo.svg", "image/svg+xml", "image/svg+xml"),
    ]
    for filename, content_type, expected in cases:
        response = await client.post(
            base + "/presign",
            json={
                "filename": filename,
                "content_type": content_type,
                "size_bytes": 10,
                "document_id": doc_id,
            },
            headers=headers,
        )
        assert response.status_code == 201, (filename, response.text)
        assert response.json()["headers"] == {"Content-Type": expected}, filename

    for filename, content_type in (
        ("bundle.zip", "application/zip"),
        ("tool.exe", "application/octet-stream"),
        ("book.zip", "application/zip"),
    ):
        rejected = await client.post(
            base + "/presign",
            json={"filename": filename, "content_type": content_type, "size_bytes": 10},
            headers=headers,
        )
        assert rejected.status_code == 415, filename
        assert rejected.json()["type"] == "urn:secondbrain:problem:unsupported-media-type"


async def test_svg_and_html_are_download_only(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, doc_id = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    slot, attachment = await _upload(
        client,
        storage,
        base,
        headers,
        {
            "filename": "logo.svg",
            "content_type": "image/svg+xml",
            "size_bytes": len(svg),
            "document_id": doc_id,
        },
        svg,
    )
    attachment_id = slot["attachment_id"]
    assert attachment["status"] == "ready"

    inline = await client.get(f"{base}/{attachment_id}/content", headers=headers)
    assert inline.status_code == 404

    download = await client.get(f"{base}/{attachment_id}/download", headers=headers)
    assert download.status_code == 200
    assert download.content == svg
    assert download.headers["content-type"] == "application/octet-stream"
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.headers["x-content-type-options"] == "nosniff"
    assert download.headers["content-security-policy"] == "sandbox"

    html = b"<html><body><script>alert(1)</script></body></html>"
    html_slot, _ = await _upload(
        client,
        storage,
        base,
        headers,
        {
            "filename": "page.html",
            "content_type": "text/html",
            "size_bytes": len(html),
            "document_id": doc_id,
        },
        html,
    )
    html_id = html_slot["attachment_id"]
    assert (
        await client.get(f"{base}/{html_id}/content", headers=headers)
    ).status_code == 404
    html_download = await client.get(f"{base}/{html_id}/download", headers=headers)
    assert html_download.status_code == 200
    assert html_download.headers["content-type"] == "application/octet-stream"
    assert html_download.headers["content-disposition"].startswith("attachment")
    assert html_download.headers["content-security-policy"] == "sandbox"


async def test_download_endpoint_for_documents_images_and_auth(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, doc_id = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    pdf = b"%PDF-1.4 tiny"
    pdf_slot, _ = await _upload(
        client,
        storage,
        base,
        headers,
        {
            "filename": "report.pdf",
            "content_type": "application/pdf",
            "size_bytes": len(pdf),
            "document_id": doc_id,
        },
        pdf,
    )
    pdf_download = await client.get(
        f"{base}/{pdf_slot['attachment_id']}/download", headers=headers
    )
    assert pdf_download.status_code == 200
    assert pdf_download.content == pdf
    assert pdf_download.headers["content-type"] == "application/pdf"
    assert pdf_download.headers["content-disposition"].startswith("attachment")
    assert pdf_download.headers["x-content-type-options"] == "nosniff"

    png = b"\x89PNG\r\n\x1a\nfake"
    png_slot, _ = await _upload(
        client,
        storage,
        base,
        headers,
        {
            "filename": "chart.png",
            "content_type": "image/png",
            "size_bytes": len(png),
            "document_id": doc_id,
        },
        png,
    )
    png_download = await client.get(
        f"{base}/{png_slot['attachment_id']}/download", headers=headers
    )
    assert png_download.status_code == 200
    assert png_download.headers["content-type"] == "image/png"
    assert png_download.headers["content-disposition"].startswith("attachment")

    # A viewer of the same workspace may download; anonymous and other tenants may not.
    viewer_id = await seed_user(admin_engine, "cards-viewer@example.test")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "cards-viewer@example.test")
    assert (
        await client.get(f"{base}/{pdf_slot['attachment_id']}/download", headers=viewer_headers)
    ).status_code == 200
    assert (
        await client.get(f"{base}/{pdf_slot['attachment_id']}/download")
    ).status_code == 401
    _, other_tenant, other_headers, _ = await _setup(
        client, admin_engine, "cards-other@example.test"
    )
    other = await client.get(
        f"/v1/workspaces/{other_tenant}/attachments/{pdf_slot['attachment_id']}/download",
        headers=other_headers,
    )
    assert other.status_code == 404

    # A pending (unconfirmed) upload cannot be downloaded.
    pending = await client.post(
        base + "/presign",
        json={
            "filename": "draft.pdf",
            "content_type": "application/pdf",
            "size_bytes": 5,
            "document_id": doc_id,
        },
        headers=headers,
    )
    pending_id = pending.json()["attachment_id"]
    assert (
        await client.get(f"{base}/{pending_id}/download", headers=headers)
    ).status_code == 404


def test_plaintext_and_markdown_include_file_attachment_filename() -> None:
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
                            "type": "fileAttachment",
                            "attrs": {
                                "attachmentId": "att-1",
                                "filename": "report.pdf",
                                "contentType": "application/pdf",
                                "sizeBytes": 2048,
                            },
                        },
                        {"type": "text", "text": " for details"},
                    ],
                }
            ],
        },
    }
    assert extract_plaintext(content) == "See report.pdf for details"
    markdown = document_to_markdown(title="Note", content=content)
    assert "[report.pdf](attachment:att-1)" in markdown
    assert "See [report.pdf](attachment:att-1) for details" in markdown


async def test_api_upload_fallback_stores_bytes_when_direct_upload_is_unavailable(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, doc_id = await _setup(client, admin_engine, "fallback@example.test")
    base = f"/v1/workspaces/{tenant_id}/attachments"
    data = b"\x89PNG\r\n\x1a\n" + b"0" * 40

    presign = await client.post(
        base + "/presign",
        json={
            "filename": "fallback.png",
            "content_type": "image/png",
            "size_bytes": len(data),
            "document_id": doc_id,
        },
        headers=headers,
    )
    assert presign.status_code == 201, presign.text
    slot = presign.json()
    attachment_id = slot["attachment_id"]
    key = _key_from_url(slot["upload_url"])

    # Wrong content type or size is rejected before anything is stored.
    wrong_type = await client.put(
        f"{base}/{attachment_id}/content",
        content=data,
        headers={**headers, "content-type": "text/plain"},
    )
    assert wrong_type.status_code == 422
    assert wrong_type.json()["type"].endswith("content-type-mismatch")
    wrong_size = await client.put(
        f"{base}/{attachment_id}/content",
        content=data[:-1],
        headers={**headers, "content-type": "image/png"},
    )
    assert wrong_size.status_code == 422
    assert wrong_size.json()["type"].endswith("size-mismatch")
    assert key not in storage.objects

    # A viewer of the workspace cannot upload; another tenant cannot either.
    viewer_id = await seed_user(admin_engine, "fallback-viewer@example.test")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "fallback-viewer@example.test")
    viewer_denied = await client.put(
        f"{base}/{attachment_id}/content",
        content=data,
        headers={**viewer_headers, "content-type": "image/png"},
    )
    assert viewer_denied.status_code == 403
    _, other_tenant, other_headers, _ = await _setup(
        client, admin_engine, "fallback-other@example.test"
    )
    other_denied = await client.put(
        f"/v1/workspaces/{other_tenant}/attachments/{attachment_id}/content",
        content=data,
        headers={**other_headers, "content-type": "image/png"},
    )
    assert other_denied.status_code == 404

    uploaded = await client.put(
        f"{base}/{attachment_id}/content",
        content=data,
        headers={**headers, "content-type": "image/png"},
    )
    assert uploaded.status_code == 204, uploaded.text
    assert storage.objects[key][0] == data
    assert storage.objects[key][1] == "image/png"

    confirmed = await client.post(
        f"{base}/{attachment_id}/confirm", json={}, headers=headers
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "ready"

    # The row is no longer pending, so a second upload is refused.
    again = await client.put(
        f"{base}/{attachment_id}/content",
        content=data,
        headers={**headers, "content-type": "image/png"},
    )
    assert again.status_code == 409
    assert again.json()["type"].endswith("attachment-state")

    served = await client.get(f"{base}/{attachment_id}/content", headers=headers)
    assert served.status_code == 200
    assert served.content == data
