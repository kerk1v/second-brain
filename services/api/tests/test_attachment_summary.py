from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, update

from app.attachments.extract import (
    DocumentExtractionError,
    UnsupportedDocumentError,
    build_summary_excerpt,
    build_summary_messages,
    extract_document_text,
    sanitize_text,
)
from app.models import ai_usage, attachment_summary_sessions
from tests.helpers import (
    FakeStorage,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)

VALID_KEY = "valid-summary-key-123456"
SERVICE_TOKEN = "test-summary-service-token"


def make_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{index} 0 obj\n".encode())
        out.write(obj)
        out.write(b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def make_docx(text: str) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(
            "word/document.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
            ),
        )
    return output.getvalue()


def make_pdf_stream(stream: bytes) -> bytes:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{index} 0 obj\n".encode())
        out.write(obj)
        out.write(b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def make_pdf_with_controls() -> bytes:
    stream = b"BT /F1 12 Tf 72 720 Td <48656c6c6f00576f726c6401> Tj ET"
    return make_pdf_stream(stream)


def make_provider_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            auth = request.headers.get("authorization", "")
            if not auth.startswith("Bearer valid-"):
                return httpx.Response(401, json={"error": {"message": "invalid api key"}})
            return httpx.Response(200, json={"data": [{"id": "gpt-4.1"}]})
        return httpx.Response(404, json={"error": {"message": "not found"}})

    return httpx.MockTransport(handler)


def test_extract_document_text_local_formats() -> None:
    pdf = extract_document_text("application/pdf", make_pdf("Hello PDF world"))
    assert "Hello PDF world" in pdf.text
    assert pdf.pages == 1
    assert pdf.truncated is False

    plain = extract_document_text("text/markdown", b"# Title\n\nSome body")
    assert plain.text == "# Title\n\nSome body"

    docx = extract_document_text(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        make_docx("Word body"),
    )
    assert "Word body" in docx.text

    with pytest.raises(UnsupportedDocumentError):
        extract_document_text("image/png", b"not a document")
    with pytest.raises(DocumentExtractionError):
        extract_document_text("application/pdf", b"not a pdf")


def test_extract_document_text_strips_nul_and_control_characters() -> None:
    extracted = extract_document_text("application/pdf", make_pdf_with_controls())
    assert "\x00" not in extracted.text
    assert "\x01" not in extracted.text
    assert "HelloWorld" in extracted.text

    plain = extract_document_text("text/plain", b"Line one\x00\x07\nLine two")
    assert plain.text == "Line one\nLine two"

    assert sanitize_text("a\x00b\x01c\r\nd") == "abc\nd"
    assert sanitize_text("bad\ud800surrogate") == "bad?surrogate"


def test_summary_prompt_is_sanitized_and_bounded() -> None:
    excerpt, truncated = build_summary_excerpt("Hello\x00 World\x01", max_chars=100)
    assert excerpt == "Hello World"
    assert truncated is False
    messages = build_summary_messages("re\x00port.pdf", "Body\x00 text", truncated=False)
    assert "\x00" not in messages[0]["content"]
    assert "\x00" not in messages[1]["content"]
    assert "report.pdf" in messages[1]["content"]
    assert "Body text" in messages[1]["content"]


def test_summary_excerpt_and_messages_bound_the_input() -> None:
    long_text = "A" * 100 + "\n" + "B" * 100
    excerpt, truncated = build_summary_excerpt(long_text, max_chars=80)
    assert truncated is True
    assert len(excerpt) <= 90
    assert excerpt.startswith("A")
    assert excerpt.endswith("B")
    short, not_truncated = build_summary_excerpt("short text", max_chars=80)
    assert (short, not_truncated) == ("short text", False)

    messages = build_summary_messages("report.pdf", "Some content", truncated=True)
    assert messages[0]["role"] == "system"
    assert "untrusted data" in messages[0]["content"]
    assert "excerpt only" in messages[0]["content"]
    assert messages[1]["role"] == "user"
    assert "report.pdf" in messages[1]["content"]
    assert "<document>\nSome content\n</document>" in messages[1]["content"]


async def setup_workspace(
    client, admin_engine, app, *, enable: bool = True, credential: bool = True
):
    suffix = uuid.uuid4().hex[:8]
    owner_id = await seed_user(admin_engine, f"s-owner-{suffix}@example.test")
    member_id = await seed_user(admin_engine, f"s-member-{suffix}@example.test")
    viewer_id = await seed_user(admin_engine, f"s-viewer-{suffix}@example.test")
    tenant_id = await seed_tenant(admin_engine, name="Summary WS", slug=f"sum-{suffix}")
    for uid, role in ((owner_id, "owner"), (member_id, "member"), (viewer_id, "viewer")):
        await seed_membership(admin_engine, tenant_id, uid, role)
    app.state.ai_transport = make_provider_transport()
    app.state.settings.assistant_service_token = SERVICE_TOKEN
    headers = {
        "owner": await auth_headers(client, f"s-owner-{suffix}@example.test"),
        "member": await auth_headers(client, f"s-member-{suffix}@example.test"),
        "viewer": await auth_headers(client, f"s-viewer-{suffix}@example.test"),
    }
    base = f"/v1/workspaces/{tenant_id}/ai"
    if credential:
        created = await client.post(
            f"{base}/credentials",
            json={
                "provider": "openai",
                "api_key": VALID_KEY,
                "scope": "tenant",
                "label": "Workspace OpenAI",
            },
            headers=headers["owner"],
        )
        assert created.status_code == 201, created.text
    if enable:
        patched = await client.patch(
            f"{base}/settings",
            json={
                "assistant_enabled": True,
                "default_provider": "openai",
                "default_model": "gpt-4.1",
            },
            headers=headers["owner"],
        )
        assert patched.status_code == 200, patched.text
    return {"tenant_id": tenant_id, "headers": headers, "suffix": suffix}


def key_from_url(url: str) -> str:
    return url.split("silo-api.test/", 1)[1].split("?", 1)[0]


async def upload_attachment(
    client,
    storage: FakeStorage,
    tenant_id: uuid.UUID,
    headers: dict,
    *,
    filename: str,
    content_type: str,
    data: bytes,
    document_id: uuid.UUID | None = None,
) -> dict:
    base = f"/v1/workspaces/{tenant_id}/attachments"
    body: dict = {
        "filename": filename,
        "content_type": content_type,
        "size_bytes": len(data),
    }
    if document_id is not None:
        body["document_id"] = str(document_id)
    presign = await client.post(f"{base}/presign", json=body, headers=headers)
    assert presign.status_code == 201, presign.text
    slot = presign.json()
    storage.put(key_from_url(slot["upload_url"]), data, content_type)
    confirmed = await client.post(
        f"{base}/{slot['attachment_id']}/confirm", json={}, headers=headers
    )
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()


def broker(client, tenant_id: uuid.UUID, request_id: str, token: str | None = SERVICE_TOKEN):
    headers = {"x-assistant-service-token": token} if token is not None else {}
    return client.post(
        f"/internal/ai/tenants/{tenant_id}/attachment-summary/{request_id}",
        headers=headers,
    )


async def test_pdf_summary_prepare_broker_complete_and_usage(
    app, client, admin_engine
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    ids = await setup_workspace(client, admin_engine, app)
    tenant_id = ids["tenant_id"]
    headers = ids["headers"]["owner"]
    attachment = await upload_attachment(
        client,
        storage,
        tenant_id,
        headers,
        filename="report.pdf",
        content_type="application/pdf",
        data=make_pdf("Quarterly results improved"),
    )
    assert attachment["summarizable"] is True
    assert attachment["summary_status"] == "none"
    assert attachment["summary"] is None

    base = f"/v1/workspaces/{tenant_id}/attachments/{attachment['id']}"
    prepared = await client.post(f"{base}/summary", json={}, headers=headers)
    assert prepared.status_code == 201, prepared.text
    prep = prepared.json()
    assert prep["provider"] == "openai"
    assert prep["model"] == "gpt-4.1"
    assert prep["truncated"] is False
    request_id = prep["request_id"]

    async with admin_engine.connect() as conn:
        session = (
            (
                await conn.execute(
                    select(attachment_summary_sessions).where(
                        attachment_summary_sessions.c.id == uuid.UUID(request_id)
                    )
                )
            )
            .mappings()
            .one()
        )
    assert session["status"] == "pending"
    assert "Quarterly results improved" in session["prompt"][1]["content"]

    # Wrong service token -> 401.
    assert (await broker(client, tenant_id, request_id, "wrong-token")).status_code == 401
    broker_response = await broker(client, tenant_id, request_id)
    assert broker_response.status_code == 200, broker_response.text
    info = broker_response.json()
    assert info["provider"] == "openai"
    assert info["model"] == "gpt-4.1"
    assert info["api_key"] == VALID_KEY
    assert info["base_url"].startswith("http")
    assert info["max_output_tokens"] > 0
    assert "Quarterly results improved" in info["messages"][1]["content"]
    # Sessions are single-use.
    again = await broker(client, tenant_id, request_id)
    assert again.status_code == 409
    assert again.json()["type"] == "urn:secondbrain:problem:summary-consumed"

    completed = await client.post(
        f"{base}/summary/complete",
        json={
            "request_id": request_id,
            "text": "Overview: results improved.\n- Revenue grew",
            "status": "ok",
            "usage_reported": True,
            "input_tokens": 120,
            "output_tokens": 25,
            "latency_ms": 900,
        },
        headers=headers,
    )
    assert completed.status_code == 200, completed.text
    result = completed.json()
    assert result["attachment"]["summary_status"] == "ready"
    assert result["attachment"]["summary"] == "Overview: results improved.\n- Revenue grew"
    assert result["attachment"]["summary_provider"] == "openai"
    assert result["attachment"]["summary_model"] == "gpt-4.1"
    assert result["attachment"]["summary_generated_at"] is not None
    assert result["usage_id"] is not None

    detail = await client.get(
        f"/v1/workspaces/{tenant_id}/attachments/{attachment['id']}", headers=headers
    )
    assert detail.json()["summary"] == "Overview: results improved.\n- Revenue grew"

    async with admin_engine.connect() as conn:
        usage = (
            (
                await conn.execute(
                    select(ai_usage).where(ai_usage.c.id == uuid.UUID(result["usage_id"]))
                )
            )
            .mappings()
            .one()
        )
        session_after = (
            (
                await conn.execute(
                    select(attachment_summary_sessions).where(
                        attachment_summary_sessions.c.id == uuid.UUID(request_id)
                    )
                )
            )
            .mappings()
            .one()
        )
    assert usage["feature"] == "attachment_summary"
    assert usage["provider"] == "openai"
    assert usage["model"] == "gpt-4.1"
    assert usage["input_tokens"] == 120
    assert usage["output_tokens"] == 25
    assert usage["usage_is_estimated"] is False
    assert float(usage["estimated_cost"]) > 0
    assert usage["credential_scope"] == "tenant"
    assert session_after["status"] == "ok"
    assert session_after["completed_at"] is not None

    # Idempotent repeat of complete returns the stored summary.
    repeat = await client.post(
        f"{base}/summary/complete",
        json={"request_id": request_id, "text": "ignored", "status": "ok"},
        headers=headers,
    )
    assert repeat.status_code == 200
    assert repeat.json()["attachment"]["summary"] == result["attachment"]["summary"]


async def test_summary_denials_for_roles_types_tenants_and_settings(
    app, client, admin_engine
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    ids = await setup_workspace(client, admin_engine, app)
    tenant_id = ids["tenant_id"]
    headers = ids["headers"]
    base = f"/v1/workspaces/{tenant_id}"

    doc = await client.post(
        f"{base}/documents", json={"title": "Docs"}, headers=headers["owner"]
    )
    doc_id = doc.json()["id"]
    pdf = await upload_attachment(
        client,
        storage,
        tenant_id,
        headers["owner"],
        filename="paper.pdf",
        content_type="application/pdf",
        data=make_pdf("Secret tenant text"),
        document_id=uuid.UUID(doc_id),
    )
    png = await upload_attachment(
        client,
        storage,
        tenant_id,
        headers["owner"],
        filename="photo.png",
        content_type="image/png",
        data=b"\x89PNG\r\n\x1a\n",
    )
    empty_txt = await upload_attachment(
        client,
        storage,
        tenant_id,
        headers["owner"],
        filename="empty.txt",
        content_type="text/plain",
        data=b"   ",
    )

    # Viewer cannot trigger AI usage.
    denied = await client.post(
        f"{base}/attachments/{pdf['id']}/summary", json={}, headers=headers["viewer"]
    )
    assert denied.status_code == 403

    # Image attachments are not summarizable.
    bad_type = await client.post(
        f"{base}/attachments/{png['id']}/summary", json={}, headers=headers["owner"]
    )
    assert bad_type.status_code == 415
    assert bad_type.json()["type"] == "urn:secondbrain:problem:attachment-not-summarizable"
    assert png["summarizable"] is False

    # No readable text -> 422.
    no_text = await client.post(
        f"{base}/attachments/{empty_txt['id']}/summary", json={}, headers=headers["owner"]
    )
    assert no_text.status_code == 422
    assert no_text.json()["type"] == "urn:secondbrain:problem:attachment-no-text"

    # Another tenant cannot access the attachment or use the broker for it.
    other = await setup_workspace(client, admin_engine, app, credential=False)
    other_base = f"/v1/workspaces/{other['tenant_id']}"
    # Attach the other user to the same workspace as viewer? Instead use a member
    # in the same workspace who is not allowed cross-tenant via a second tenant.
    outsider = await client.post(
        f"{base}/attachments/{pdf['id']}/summary",
        json={},
        headers=other["headers"]["owner"],
    )
    assert outsider.status_code == 403
    assert outsider.json()["type"] == "urn:secondbrain:problem:workspace-access-denied"

    # Create a summary session as owner, then verify cross-tenant broker and
    # completion are denied.
    prepared = await client.post(
        f"{base}/attachments/{pdf['id']}/summary", json={}, headers=headers["owner"]
    )
    assert prepared.status_code == 201, prepared.text
    request_id = prepared.json()["request_id"]
    # Same service token but wrong tenant cannot fetch the session.
    wrong_tenant = await broker(client, other["tenant_id"], request_id)
    assert wrong_tenant.status_code == 404
    # Another member of the same tenant cannot complete someone else's session.
    other_member_complete = await client.post(
        f"{base}/attachments/{pdf['id']}/summary/complete",
        json={"request_id": request_id, "text": "hijack", "status": "ok"},
        headers=headers["member"],
    )
    assert other_member_complete.status_code == 404

    # Expired sessions are rejected by the broker.
    async with admin_engine.begin() as conn:
        await conn.execute(
            update(attachment_summary_sessions)
            .where(attachment_summary_sessions.c.id == uuid.UUID(request_id))
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    expired = await broker(client, tenant_id, request_id)
    assert expired.status_code == 410
    assert expired.json()["type"] == "urn:secondbrain:problem:summary-expired"

    # Enablement and opt-out gates.
    await client.patch(
        f"{base}/ai/settings",
        json={"assistant_enabled": False},
        headers=headers["owner"],
    )
    disabled = await client.post(
        f"{base}/attachments/{pdf['id']}/summary", json={}, headers=headers["owner"]
    )
    assert disabled.status_code == 403
    assert disabled.json()["type"] == "urn:secondbrain:problem:ai-assistant-disabled"
    await client.patch(
        f"{base}/ai/settings",
        json={"assistant_enabled": True},
        headers=headers["owner"],
    )
    await client.patch(
        f"{base}/ai/user-settings",
        json={"assistant_opt_out": True},
        headers=headers["member"],
    )
    opted_out = await client.post(
        f"{base}/attachments/{pdf['id']}/summary", json={}, headers=headers["member"]
    )
    assert opted_out.status_code == 403
    assert opted_out.json()["type"] == "urn:secondbrain:problem:ai-assistant-opted-out"
    assert other_base  # keep reference for clarity


async def test_pdf_with_nul_control_characters_summarizes_without_encode_error(
    app, client, admin_engine
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    ids = await setup_workspace(client, admin_engine, app)
    tenant_id = ids["tenant_id"]
    headers = ids["headers"]["owner"]
    attachment = await upload_attachment(
        client,
        storage,
        tenant_id,
        headers,
        filename="control-chars.pdf",
        content_type="application/pdf",
        data=make_pdf_with_controls(),
    )
    base = f"/v1/workspaces/{tenant_id}/attachments/{attachment['id']}"
    prepared = await client.post(f"{base}/summary", json={}, headers=headers)
    assert prepared.status_code == 201, prepared.text
    request_id = prepared.json()["request_id"]
    broker_response = await broker(client, tenant_id, request_id)
    assert broker_response.status_code == 200, broker_response.text
    prompt_text = json.dumps(broker_response.json()["messages"])
    assert "\\u0000" not in prompt_text
    assert "HelloWorld" in prompt_text

    completed = await client.post(
        f"{base}/summary/complete",
        json={
            "request_id": request_id,
            "text": "Summary\x00 with control\x01 chars",
            "status": "ok",
            "usage_reported": False,
        },
        headers=headers,
    )
    assert completed.status_code == 200, completed.text
    summary = completed.json()["attachment"]["summary"]
    assert "\x00" not in summary
    assert "\x01" not in summary
    assert "Summary with control chars" in summary


async def test_failed_summary_completion_records_error_usage_without_summary(
    app, client, admin_engine
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    ids = await setup_workspace(client, admin_engine, app)
    tenant_id = ids["tenant_id"]
    headers = ids["headers"]["owner"]
    attachment = await upload_attachment(
        client,
        storage,
        tenant_id,
        headers,
        filename="notes.txt",
        content_type="text/plain",
        data=b"Some plain document text",
    )
    base = f"/v1/workspaces/{tenant_id}/attachments/{attachment['id']}"
    prepared = await client.post(f"{base}/summary", json={}, headers=headers)
    assert prepared.status_code == 201, prepared.text
    request_id = prepared.json()["request_id"]
    assert (await broker(client, tenant_id, request_id)).status_code == 200
    completed = await client.post(
        f"{base}/summary/complete",
        json={
            "request_id": request_id,
            "text": "",
            "status": "error",
            "error": "provider failed",
            "latency_ms": 50,
        },
        headers=headers,
    )
    assert completed.status_code == 200, completed.text
    body = completed.json()
    assert body["attachment"]["summary"] is None
    assert body["attachment"]["summary_status"] == "failed"
    async with admin_engine.connect() as conn:
        usage = (
            (
                await conn.execute(
                    select(ai_usage).where(ai_usage.c.id == uuid.UUID(body["usage_id"]))
                )
            )
            .mappings()
            .one()
        )
    assert usage["feature"] == "attachment_summary"
    assert usage["status"] == "error"
    assert usage["total_tokens"] == 0
    assert float(usage["estimated_cost"]) == 0
