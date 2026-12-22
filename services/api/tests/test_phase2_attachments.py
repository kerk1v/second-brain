from __future__ import annotations

import io
import uuid

from PIL import Image
from sqlalchemy import func, select

from app.attachments.activities import generate_attachment_preview
from app.attachments.preview import make_preview
from app.models import attachments as attachments_table
from app.models import outbox_events, tenants
from tests.helpers import (
    FakeStorage,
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


def test_make_preview_resizes_image() -> None:
    preview = make_preview(_png_bytes(1024, 512))
    with Image.open(io.BytesIO(preview)) as image:
        assert image.size == (512, 256)
        assert image.format == "PNG"


async def test_upload_confirm_list_preview_delete_flow(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    user_id, tenant_id, headers, doc_id = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"
    data = _png_bytes(1024, 512)

    presign = await client.post(
        base + "/presign",
        json={
            "filename": "../../photo.png",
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
    assert key.startswith(f"tenant/{tenant_id}/attachments/{attachment_id}/original/")
    assert ".." not in key
    assert slot["headers"] == {"Content-Type": "image/png"}

    # Not uploaded yet -> confirm fails and keeps pending.
    missing = await client.post(f"{base}/{attachment_id}/confirm", json={}, headers=headers)
    assert missing.status_code == 400
    assert missing.json()["type"] == "urn:secondbrain:problem:upload-not-found"

    storage.put(key, data, "image/png")
    confirmed = await client.post(
        f"{base}/{attachment_id}/confirm",
        json={"sha256": "a" * 64},
        headers=headers,
    )
    assert confirmed.status_code == 200, confirmed.text
    att = confirmed.json()
    assert att["status"] == "ready"
    assert att["filename"] == "photo.png"
    assert att["download_url"] and "/attachments/" in att["download_url"]
    assert att["preview_url"] is None
    assert storage.presigned_gets[-1]["inline"] is True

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

    # Preview activity generates and stores a resized preview.
    result = await generate_attachment_preview(app.state.engine, storage, tenant_id, attachment_id)
    assert result == {"status": "generated"}
    detail = await client.get(f"{base}/{attachment_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["preview_url"] is not None
    preview_key = f"tenant/{tenant_id}/attachments/{attachment_id}/previews/512.png"
    assert preview_key in storage.objects
    with Image.open(io.BytesIO(storage.objects[preview_key][0])) as preview_image:
        assert preview_image.size == (512, 256)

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


async def test_presign_validation_and_quota(client, admin_engine, app) -> None:
    app.state.s3_storage = FakeStorage()
    quota_user_id, tenant_id, headers, _ = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    archive = await client.post(
        base + "/presign",
        json={"filename": "x.zip", "content_type": "application/zip", "size_bytes": 10},
        headers=headers,
    )
    assert archive.status_code == 415
    assert archive.json()["type"] == "urn:secondbrain:problem:unsupported-media-type"

    too_big = await client.post(
        base + "/presign",
        json={
            "filename": "big.bin",
            "content_type": "application/pdf",
            "size_bytes": 100 * 1024 * 1024 + 1,
        },
        headers=headers,
    )
    assert too_big.status_code == 413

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
    quota = await client.post(
        base + "/presign",
        json={"filename": "note.txt", "content_type": "text/plain", "size_bytes": 11},
        headers=headers,
    )
    assert quota.status_code == 409
    assert quota.json()["type"] == "urn:secondbrain:problem:storage-quota-exceeded"

    # Invalid document id in the same tenant -> 404.
    await client.post(
        base + "/presign",
        json={
            "filename": "note.txt",
            "content_type": "text/plain",
            "size_bytes": 5,
            "document_id": "01a288d3-0000-7000-8000-000000000000",
        },
        headers=headers,
    )
    # quota now blocks it first; reset quota to check document check
    async with admin_engine.begin() as conn:
        await conn.execute(tenants.update().where(tenants.c.id == tenant_id).values(settings={}))
    missing_doc = await client.post(
        base + "/presign",
        json={
            "filename": "note.txt",
            "content_type": "text/plain",
            "size_bytes": 5,
            "document_id": "01a288d3-0000-7000-8000-000000000000",
        },
        headers=headers,
    )
    assert missing_doc.status_code == 404


async def test_confirm_detects_size_and_type_mismatch(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_id, headers, _ = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"

    p1 = await client.post(
        base + "/presign",
        json={"filename": "a.txt", "content_type": "text/plain", "size_bytes": 20},
        headers=headers,
    )
    a_id = p1.json()["attachment_id"]
    key1 = _key_from_url(p1.json()["upload_url"])
    storage.put(key1, b"short", "text/plain")
    r1 = await client.post(f"{base}/{a_id}/confirm", json={}, headers=headers)
    assert r1.status_code == 422
    assert r1.json()["type"] == "urn:secondbrain:problem:size-mismatch"
    failed = await client.get(f"{base}/{a_id}", headers=headers)
    assert failed.json()["status"] == "failed"

    p2 = await client.post(
        base + "/presign",
        json={"filename": "b.png", "content_type": "image/png", "size_bytes": 8},
        headers=headers,
    )
    b_id = p2.json()["attachment_id"]
    key2 = _key_from_url(p2.json()["upload_url"])
    storage.put(key2, b"12345678", "image/jpeg")
    r2 = await client.post(f"{base}/{b_id}/confirm", json={}, headers=headers)
    assert r2.status_code == 422
    assert r2.json()["type"] == "urn:secondbrain:problem:content-type-mismatch"

    async with admin_engine.connect() as conn:
        count = await conn.scalar(
            select(func.count())
            .select_from(outbox_events)
            .where(
                outbox_events.c.tenant_id == tenant_id,
                outbox_events.c.event_type == "attachment.ready",
            )
        )
    assert count == 0


async def test_attachment_tenant_isolation_and_viewer(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    _, tenant_a, headers_a, _ = await _setup(client, admin_engine, "atta@example.test")
    _, tenant_b, headers_b, _ = await _setup(client, admin_engine, "attb@example.test")
    base_a = f"/v1/workspaces/{tenant_a}/attachments"

    data = b"hello world"
    p = await client.post(
        base_a + "/presign",
        json={"filename": "hello.txt", "content_type": "text/plain", "size_bytes": len(data)},
        headers=headers_a,
    )
    att_id = p.json()["attachment_id"]
    key = _key_from_url(p.json()["upload_url"])
    storage.put(key, data, "text/plain")
    assert (
        await client.post(f"{base_a}/{att_id}/confirm", json={}, headers=headers_a)
    ).status_code == 200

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
    denied = await client.post(
        base_a + "/presign",
        json={"filename": "v.txt", "content_type": "text/plain", "size_bytes": 1},
        headers=viewer_headers,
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

    presign = await client.post(
        base + "/presign",
        json={
            "filename": "inline.png",
            "content_type": "image/png",
            "size_bytes": len(data),
            "document_id": doc_id,
        },
        headers=headers,
    )
    attachment_id = presign.json()["attachment_id"]
    key = _key_from_url(presign.json()["upload_url"])
    storage.put(key, data, "image/png")

    # Not ready yet -> 404.
    pending = await client.get(f"{base}/{attachment_id}/content", headers=headers)
    assert pending.status_code == 404

    confirmed = await client.post(f"{base}/{attachment_id}/confirm", json={}, headers=headers)
    assert confirmed.status_code == 200

    served = await client.get(f"{base}/{attachment_id}/content", headers=headers)
    assert served.status_code == 200
    assert served.content == data
    assert served.headers["content-type"] == "image/png"
    assert served.headers["content-disposition"].startswith("inline")
    assert served.headers["x-content-type-options"] == "nosniff"

    # A viewer of the same workspace may read; another tenant gets 403.
    viewer_id = await seed_user(admin_engine, "att-viewer@example.test")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "att-viewer@example.test")
    assert (
        await client.get(f"{base}/{attachment_id}/content", headers=viewer_headers)
    ).status_code == 200
    assert (
        await client.get(f"{base}/{attachment_id}/content")
    ).status_code == 401
    _, other_tenant, other_headers, _ = await _setup(client, admin_engine, "att-other@example.test")
    other = await client.get(
        f"/v1/workspaces/{other_tenant}/attachments/{attachment_id}/content",
        headers=other_headers,
    )
    assert other.status_code == 404

    # Non-inline attachment types are not served by the content proxy.
    pdf = b"%PDF-1.4 tiny"
    pdf_presign = await client.post(
        base + "/presign",
        json={
            "filename": "doc.pdf",
            "content_type": "application/pdf",
            "size_bytes": len(pdf),
            "document_id": doc_id,
        },
        headers=headers,
    )
    pdf_id = pdf_presign.json()["attachment_id"]
    storage.put(_key_from_url(pdf_presign.json()["upload_url"]), pdf, "application/pdf")
    # application/pdf is inline-displayable too (browser preview); check text/plain below instead.
    txt = b"plain text"
    txt_presign = await client.post(
        base + "/presign",
        json={
            "filename": "note.txt",
            "content_type": "text/plain",
            "size_bytes": len(txt),
            "document_id": doc_id,
        },
        headers=headers,
    )
    txt_id = txt_presign.json()["attachment_id"]
    storage.put(_key_from_url(txt_presign.json()["upload_url"]), txt, "text/plain")
    await client.post(f"{base}/{txt_id}/confirm", json={}, headers=headers)
    blocked = await client.get(f"{base}/{txt_id}/content", headers=headers)
    assert blocked.status_code == 404
    _ = pdf_id
