from __future__ import annotations

import io
import uuid

from PIL import Image
from sqlalchemy import func, select

from app.attachments.activities import generate_attachment_preview
from app.attachments.preview import make_preview
from app.models import attachments as attachments_table
from app.models import outbox_events
from tests.helpers import (
    FakeStorage,
    api_upload,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)


def _png_bytes(width: int = 1024, height: int = 512) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (width, height), color=(20, 120, 220)).save(output, format="PNG")
    return output.getvalue()


def _key_from_url(url: str) -> str:
    return url.split("silo-api.test/", 1)[1].split("?", 1)[0]


async def _setup(client, admin_engine, email="att@example.test", role="owner"):
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(
        admin_engine, name="Attachments", slug=f"att-{uuid.uuid4().hex[:10]}"
    )
    await seed_membership(admin_engine, tenant_id, user_id, role)
    headers = await auth_headers(client, email)
    doc = await client.post(
        f"/v1/workspaces/{tenant_id}/documents",
        json={"title": "With files"},
        headers=headers,
    )
    return user_id, tenant_id, headers, doc.json()["id"]


def _image_bytes(fmt: str = "PNG", width: int = 1024, height: int = 512) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (width, height), color=(20, 120, 220)).save(output, format=fmt)
    return output.getvalue()


def test_make_preview_resizes_image() -> None:
    preview = make_preview(_png_bytes(1024, 512))
    with Image.open(io.BytesIO(preview)) as image:
        assert image.size == (512, 256)
        assert image.format == "PNG"


def test_make_preview_keeps_portrait_ratio_and_applies_exif_orientation() -> None:
    with Image.open(io.BytesIO(make_preview(_png_bytes(512, 1024)))) as portrait:
        assert portrait.size == (256, 512)

    # A landscape JPEG stored with EXIF orientation 6 displays as portrait
    # after rotate 90 CW; the thumbnail must follow the displayed orientation.
    output = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (1024, 512), color=(20, 120, 220)).save(
        output, format="JPEG", exif=exif
    )
    with Image.open(io.BytesIO(make_preview(output.getvalue()))) as oriented:
        assert oriented.size == (256, 512)


async def test_upload_list_preview_delete_flow(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    user_id, tenant_id, headers, doc_id = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"
    data = _png_bytes(1024, 512)

    uploaded = await api_upload(
        client,
        base,
        headers,
        filename="../../photo.png",
        data=data,
        content_type="image/png",
        document_id=doc_id,
    )
    assert uploaded.status_code == 201, uploaded.text
    att = uploaded.json()
    attachment_id = att["id"]
    key = f"tenant/{tenant_id}/attachments/{attachment_id}/original/photo.png"
    assert key in storage.objects
    assert storage.objects[key][0] == data
    assert storage.objects[key][1] == "image/png"
    assert ".." not in key
    assert att["status"] == "ready"
    assert att["filename"] == "photo.png"
    assert att["size_bytes"] == len(data)
    assert att["sha256"] == __import__("hashlib").sha256(data).hexdigest()
    # No object-storage URLs are exposed to the browser.
    assert "download_url" not in att
    assert "preview_url" not in att
    # The thumbnail is generated during upload and stored next to the original.
    assert att["has_preview"] is True
    preview_key = f"tenant/{tenant_id}/attachments/{attachment_id}/previews/512.png"
    assert preview_key in storage.objects
    preview_bytes, preview_type = storage.objects[preview_key]
    assert preview_type == "image/png"
    assert preview_bytes != data
    with Image.open(io.BytesIO(preview_bytes)) as preview_image:
        assert preview_image.size == (512, 256)
        assert preview_image.format == "PNG"

    async with admin_engine.connect() as conn:
        events = (
            (
                await conn.execute(
                    select(outbox_events).where(
                        outbox_events.c.aggregate_id == uuid.UUID(attachment_id)
                    )
                )
            )
            .mappings()
            .all()
        )
    assert len(events) == 1
    assert events[0]["event_type"] == "attachment.ready"
    assert events[0]["payload"]["attachment_id"] == attachment_id

    # The preview is served immediately after upload via the API proxy.
    detail = await client.get(f"{base}/{attachment_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["has_preview"] is True
    preview = await client.get(f"{base}/{attachment_id}/preview", headers=headers)
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert preview.headers["cache-control"] == "private, max-age=300"
    assert preview.content == storage.objects[preview_key][0]
    assert (await client.get(f"{base}/{attachment_id}/preview")).status_code == 401

    listing = await client.get(base, params={"document_id": doc_id}, headers=headers)
    assert [item["id"] for item in listing.json()] == [attachment_id]

    # Search has_attachment filter sees the ready attachment.
    search = await client.get(
        f"/v1/workspaces/{tenant_id}/search",
        params={"q": "With files", "has_attachment": "true"},
        headers=headers,
    )
    assert [item["id"] for item in search.json()["items"]] == [doc_id]

    deleted = await client.delete(f"{base}/{attachment_id}", headers=headers)
    assert deleted.status_code == 204
    assert key in storage.deleted
    assert preview_key in storage.deleted
    assert (await client.get(f"{base}/{attachment_id}", headers=headers)).status_code == 404
    assert (await client.get(base, headers=headers)).json() == []
    _ = user_id


async def test_upload_stores_thumbnail_for_bmp_and_skips_broken_images(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, _ = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    bmp = await api_upload(
        client,
        base,
        headers,
        filename="design.bmp",
        data=_image_bytes("BMP", 800, 400),
        content_type="image/bmp",
    )
    assert bmp.status_code == 201, bmp.text
    body = bmp.json()
    assert body["has_preview"] is True
    bmp_preview_key = f"tenant/{tenant_id}/attachments/{body['id']}/previews/512.png"
    with Image.open(io.BytesIO(storage.objects[bmp_preview_key][0])) as image:
        assert image.size == (512, 256)

    # A damaged image still uploads as a file, but no thumbnail is stored and
    # the activity reports failure instead of retrying forever.
    broken = await api_upload(
        client,
        base,
        headers,
        filename="broken.png",
        data=b"not an image",
        content_type="image/png",
    )
    assert broken.status_code == 201, broken.text
    broken_body = broken.json()
    assert broken_body["status"] == "ready"
    assert broken_body["has_preview"] is False
    broken_preview_key = f"tenant/{tenant_id}/attachments/{broken_body['id']}/previews/512.png"
    assert broken_preview_key not in storage.objects
    result = await generate_attachment_preview(
        app.state.engine, storage, tenant_id, broken_body["id"]
    )
    assert result == {"status": "failed"}
    assert broken_preview_key not in storage.objects

    # Non-images never get thumbnails.
    text = await api_upload(
        client, base, headers, filename="notes.txt", data=b"hello", content_type="text/plain"
    )
    assert text.status_code == 201, text.text
    assert text.json()["has_preview"] is False
    assert await generate_attachment_preview(
        app.state.engine, storage, tenant_id, text.json()["id"]
    ) == {"status": "skipped"}


async def test_preview_activity_backfills_images_uploaded_before_thumbnails(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, _ = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"
    uploaded = await api_upload(
        client,
        base,
        headers,
        filename="legacy.png",
        data=_png_bytes(1024, 512),
        content_type="image/png",
    )
    assert uploaded.status_code == 201, uploaded.text
    attachment_id = uploaded.json()["id"]
    preview_key = f"tenant/{tenant_id}/attachments/{attachment_id}/previews/512.png"

    # Simulate an attachment stored before upload-time thumbnails existed.
    storage.objects.pop(preview_key, None)
    async with admin_engine.begin() as conn:
        await conn.execute(
            attachments_table.update()
            .where(attachments_table.c.id == uuid.UUID(attachment_id))
            .values(preview_key=None)
        )
    assert (
        await client.get(f"{base}/{attachment_id}/preview", headers=headers)
    ).status_code == 404

    result = await generate_attachment_preview(
        app.state.engine, storage, tenant_id, attachment_id
    )
    assert result == {"status": "generated"}
    assert preview_key in storage.objects
    detail = await client.get(f"{base}/{attachment_id}", headers=headers)
    assert detail.json()["has_preview"] is True
    preview = await client.get(f"{base}/{attachment_id}/preview", headers=headers)
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"
    assert await generate_attachment_preview(
        app.state.engine, storage, tenant_id, attachment_id
    ) == {"status": "exists"}


async def test_upload_validation_and_quota(client, admin_engine, app, monkeypatch) -> None:
    app.state.s3_storage = FakeStorage()
    quota_user_id, tenant_id, headers, _ = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    archive = await api_upload(
        client,
        base,
        headers,
        filename="x.zip",
        data=b"0123456789",
        content_type="application/zip",
    )
    assert archive.status_code == 415
    assert archive.json()["type"].endswith("unsupported-media-type")

    empty = await api_upload(
        client, base, headers, filename="empty.txt", data=b"", content_type="text/plain"
    )
    assert empty.status_code == 422
    assert empty.json()["type"].endswith("empty-file")

    monkeypatch.setattr(app.state.settings, "attachment_max_bytes", 10)
    too_big = await api_upload(
        client,
        base,
        headers,
        filename="big.pdf",
        data=b"x" * 11,
        content_type="application/pdf",
    )
    assert too_big.status_code == 413
    monkeypatch.undo()

    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.models import user_billing

    async with admin_engine.begin() as conn:
        await conn.execute(
            pg_insert(user_billing)
            .values(user_id=quota_user_id, feature_overrides={"storage_bytes": 10})
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={"feature_overrides": {"storage_bytes": 10}},
            )
        )
    quota = await api_upload(
        client,
        base,
        headers,
        filename="note.txt",
        data=b"01234567890",
        content_type="text/plain",
    )
    assert quota.status_code == 409
    assert quota.json()["type"].endswith("storage-quota-exceeded")

    # Reset quota to check the document ownership check.
    async with admin_engine.begin() as conn:
        await conn.execute(
            user_billing.update()
            .where(user_billing.c.user_id == quota_user_id)
            .values(feature_overrides={})
        )
    missing_doc = await api_upload(
        client,
        base,
        headers,
        filename="note.txt",
        data=b"hello",
        content_type="text/plain",
        document_id="01a288d3-0000-7000-8000-000000000000",
    )
    assert missing_doc.status_code == 404


async def test_upload_derives_canonical_type_and_records_no_outbox_on_rejection(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, _ = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    # Empty browser type falls back to the filename extension and is stored under it.
    uploaded = await api_upload(
        client, base, headers, filename="notes.py", data=b"print(1)\n", content_type=""
    )
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["content_type"] == "text/plain"
    key = f"tenant/{tenant_id}/attachments/{body['id']}/original/notes.py"
    assert storage.objects[key][1] == "text/plain"

    # An explicit disallowed type is rejected and nothing is stored or queued.
    rejected = await api_upload(
        client, base, headers, filename="fake.txt", data=b"data", content_type="application/zip"
    )
    assert rejected.status_code == 415
    assert rejected.json()["type"].endswith("unsupported-media-type")
    async with admin_engine.connect() as conn:
        events = await conn.scalar(
            select(func.count())
            .select_from(outbox_events)
            .where(
                outbox_events.c.tenant_id == tenant_id,
                outbox_events.c.event_type == "attachment.ready",
            )
        )
    assert events == 1


async def test_attachment_tenant_isolation_and_viewer(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_a, headers_a, _ = await _setup(client, admin_engine, "atta@example.test")
    _, tenant_b, headers_b, _ = await _setup(client, admin_engine, "attb@example.test")
    base_a = f"/v1/workspaces/{tenant_a}/attachments"

    data = b"hello world"
    p = await api_upload(
        client,
        base_a,
        headers_a,
        filename="hello.txt",
        data=data,
        content_type="text/plain",
    )
    assert p.status_code == 201, p.text
    att_id = p.json()["id"]

    # Tenant B cannot address tenant A's workspace or attachment.
    cross = await client.get(f"{base_a}/{att_id}", headers=headers_b)
    assert cross.status_code == 403
    async with admin_engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    select(attachments_table).where(attachments_table.c.id == uuid.UUID(att_id))
                )
            )
            .mappings()
            .one()
        )
    assert row["tenant_id"] == tenant_a

    viewer_id = await seed_user(admin_engine, "att-viewer@example.test")
    await seed_membership(admin_engine, tenant_a, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "att-viewer@example.test")
    assert (await client.get(f"{base_a}/{att_id}", headers=viewer_headers)).status_code == 200
    denied = await api_upload(
        client,
        base_a,
        viewer_headers,
        filename="v.txt",
        data=b"x",
        content_type="text/plain",
    )
    assert denied.status_code == 403
    _ = tenant_b


async def test_attachment_content_proxy_auth_types_and_tenant_isolation(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, doc_id = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"
    data = _png_bytes(64, 64)

    uploaded = await api_upload(
        client,
        base,
        headers,
        filename="inline.png",
        data=data,
        content_type="image/png",
        document_id=doc_id,
    )
    assert uploaded.status_code == 201, uploaded.text
    attachment_id = uploaded.json()["id"]

    served = await client.get(f"{base}/{attachment_id}/content", headers=headers)
    assert served.status_code == 200
    assert served.content == data
    assert served.headers["content-type"] == "image/png"
    assert served.headers["content-disposition"].startswith("inline")
    assert served.headers["x-content-type-options"] == "nosniff"

    # Download always uses attachment disposition through the API.
    download = await client.get(f"{base}/{attachment_id}/download", headers=headers)
    assert download.status_code == 200
    assert download.content == data
    assert download.headers["content-disposition"].startswith("attachment")

    # A viewer of the same workspace may read; another tenant gets 404; anonymous 401.
    viewer_id = await seed_user(admin_engine, "att-viewer@example.test")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "att-viewer@example.test")
    assert (
        await client.get(f"{base}/{attachment_id}/content", headers=viewer_headers)
    ).status_code == 200
    assert (await client.get(f"{base}/{attachment_id}/content")).status_code == 401
    _, other_tenant, other_headers, _ = await _setup(client, admin_engine, "att-other@example.test")
    other = await client.get(
        f"/v1/workspaces/{other_tenant}/attachments/{attachment_id}/content",
        headers=other_headers,
    )
    assert other.status_code == 404

    # PDF is inline-displayable through /content; plain text is download-only.
    pdf = b"%PDF-1.4 tiny"
    pdf_upload = await api_upload(
        client,
        base,
        headers,
        filename="doc.pdf",
        data=pdf,
        content_type="application/pdf",
        document_id=doc_id,
    )
    assert pdf_upload.status_code == 201
    pdf_content = await client.get(f"{base}/{pdf_upload.json()['id']}/content", headers=headers)
    assert pdf_content.status_code == 200
    assert pdf_content.content == pdf

    txt = b"plain text"
    txt_upload = await api_upload(
        client,
        base,
        headers,
        filename="note.txt",
        data=txt,
        content_type="text/plain",
        document_id=doc_id,
    )
    assert txt_upload.status_code == 201
    txt_id = txt_upload.json()["id"]
    blocked = await client.get(f"{base}/{txt_id}/content", headers=headers)
    assert blocked.status_code == 404
    allowed_download = await client.get(f"{base}/{txt_id}/download", headers=headers)
    assert allowed_download.status_code == 200
    assert allowed_download.content == txt
