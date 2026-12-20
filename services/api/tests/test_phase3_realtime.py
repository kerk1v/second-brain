from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid

import httpx
import jwt
from asgi_lifespan import LifespanManager
from sqlalchemy import func, select

from app.config import Settings
from app.main import create_app
from app.models import document_versions, realtime_snapshots
from app.realtime.tokens import REALTIME_AUDIENCE, REALTIME_ISSUER
from tests.helpers import (
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)


def _blocks(*texts: str) -> list[dict]:
    return [{"type": "paragraph", "content": [{"type": "text", "text": text}]} for text in texts]


def _doc(*texts: str) -> dict:
    return {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": text}]}
            for text in texts
        ],
    }


async def _setup(client, admin_engine, email: str = "rt@example.test", role: str = "owner"):
    user_id = await seed_user(admin_engine, email, display_name="Rita Tester")
    tenant_id = await seed_tenant(admin_engine, name="Realtime", slug=f"rt-{uuid.uuid4().hex[:8]}")
    await seed_membership(admin_engine, tenant_id, user_id, role)
    headers = await auth_headers(client, email)
    doc = await client.post(
        f"/v1/workspaces/{tenant_id}/documents",
        json={
            "title": "Live note",
            "content": {"schema_version": 2, "doc": _doc("start")},
        },
        headers=headers,
    )
    assert doc.status_code == 201, doc.text
    return {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "headers": headers,
        "doc_id": doc.json()["id"],
    }


def _sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def test_realtime_token_claims_for_owner_member_viewer(
    client, admin_engine, settings
) -> None:
    ids = await _setup(client, admin_engine)
    tenant_id = ids["tenant_id"]
    doc_id = ids["doc_id"]

    owner_resp = await client.post(
        f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-token",
        headers=ids["headers"],
    )
    assert owner_resp.status_code == 200, owner_resp.text
    body = owner_resp.json()
    assert body["room"] == f"tenant:{tenant_id}:doc:{doc_id}"
    assert body["url"] == "wss://realtime.test/realtime"
    assert body["readonly"] is False
    assert body["expires_in"] == 900
    assert body["user"]["id"] == str(ids["user_id"])
    assert body["user"]["name"] == "Rita Tester"
    assert body["user"]["color"].startswith("#")

    claims = jwt.decode(
        body["token"],
        settings.realtime_secret,
        algorithms=["HS256"],
        audience=REALTIME_AUDIENCE,
        issuer=REALTIME_ISSUER,
    )
    assert claims["sub"] == str(ids["user_id"])
    assert claims["tenant_id"] == str(tenant_id)
    assert claims["document_id"] == doc_id
    assert claims["room"] == f"tenant:{tenant_id}:doc:{doc_id}"
    assert claims["readonly"] is False
    assert claims["exp"] - claims["iat"] == 900

    member_id = await seed_user(admin_engine, "rt-member@example.test", display_name="Mo")
    await seed_membership(admin_engine, tenant_id, member_id, "member")
    member_headers = await auth_headers(client, "rt-member@example.test")
    member_resp = await client.post(
        f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-token",
        headers=member_headers,
    )
    assert member_resp.status_code == 200
    assert member_resp.json()["readonly"] is False

    viewer_id = await seed_user(admin_engine, "rt-viewer@example.test", display_name="Vi")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "rt-viewer@example.test")
    viewer_resp = await client.post(
        f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-token",
        headers=viewer_headers,
    )
    assert viewer_resp.status_code == 200
    assert viewer_resp.json()["readonly"] is True
    viewer_claims = jwt.decode(
        viewer_resp.json()["token"],
        settings.realtime_secret,
        algorithms=["HS256"],
        audience=REALTIME_AUDIENCE,
        issuer=REALTIME_ISSUER,
    )
    assert viewer_claims["readonly"] is True


async def test_realtime_token_isolation_and_missing_document(client, admin_engine) -> None:
    ids = await _setup(client, admin_engine)
    tenant_id = ids["tenant_id"]
    doc_id = ids["doc_id"]

    other_id = await seed_user(admin_engine, "rt-outsider@example.test")
    other_tenant = await seed_tenant(admin_engine, name="Other", slug=f"rto-{uuid.uuid4().hex[:8]}")
    await seed_membership(admin_engine, other_tenant, other_id, "owner")
    other_headers = await auth_headers(client, "rt-outsider@example.test")

    cross = await client.post(
        f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-token",
        headers=other_headers,
    )
    assert cross.status_code == 403

    other_doc_tenant = await seed_tenant(
        admin_engine, name="Other2", slug=f"rto2-{uuid.uuid4().hex[:8]}"
    )
    other_member_id = await seed_user(admin_engine, "rt-othermember@example.test")
    await seed_membership(admin_engine, other_doc_tenant, other_member_id, "owner")
    other_workspace_headers = await auth_headers(client, "rt-othermember@example.test")
    denied = await client.post(
        f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-token",
        headers=other_workspace_headers,
    )
    assert denied.status_code == 403

    missing = await client.post(
        f"/v1/workspaces/{tenant_id}/documents/{uuid.uuid4()}/realtime-token",
        headers=ids["headers"],
    )
    assert missing.status_code == 404

    unauthenticated = await client.post(
        f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-token"
    )
    assert unauthenticated.status_code == 401


async def test_realtime_token_disabled_returns_503(settings: Settings) -> None:
    disabled = settings.model_copy(update={"realtime_url": None, "realtime_secret": None})
    application = create_app(disabled)
    async with LifespanManager(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            headers = await auth_headers(client, "rt-disabled@example.test")
            me = (
                await client.get("/api/backend/v1/me" if False else "/v1/me", headers=headers)
            ).json()
            tenant_id = me["workspaces"][0]["id"]
            created = await client.post(
                f"/v1/workspaces/{tenant_id}/documents",
                json={"title": "Offline-only"},
                headers=headers,
            )
            doc_id = created.json()["id"]
            resp = await client.post(
                f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-token",
                headers=headers,
            )
            assert resp.status_code == 503
            assert resp.json()["type"] == "urn:secondbrain:problem:realtime-not-configured"


async def test_service_snapshot_updates_document_versions_and_dedupes(
    client, admin_engine, settings
) -> None:
    ids = await _setup(client, admin_engine)
    tenant_id = ids["tenant_id"]
    doc_id = ids["doc_id"]
    secret = settings.realtime_secret or ""

    payload = {
        "tenant_id": str(tenant_id),
        "document_id": doc_id,
        "snapshot_id": "snap-1",
        "doc": _doc("First live edit", "Second line"),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    headers = {"x-realtime-signature": _sign(secret, raw), "content-type": "application/json"}
    resp = await client.post("/v1/realtime/snapshot", content=raw, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "updated"
    assert resp.json()["version"] == 2

    doc = await client.get(f"/v1/workspaces/{tenant_id}/documents/{doc_id}", headers=ids["headers"])
    assert doc.status_code == 200
    body = doc.json()
    assert body["version"] == 2
    assert body["plaintext"] == "First live edit\nSecond line"
    assert body["content"]["doc"]["content"][0]["content"][0]["text"] == "First live edit"
    assert body["updated_by"] == str(ids["user_id"])

    # Same snapshot id is idempotent.
    dup = await client.post("/v1/realtime/snapshot", content=raw, headers=headers)
    assert dup.status_code == 200
    assert dup.json() == {"status": "duplicate", "version": 2}

    # New snapshot id with identical content is unchanged (no new version).
    payload2 = {**payload, "snapshot_id": "snap-2"}
    raw2 = json.dumps(payload2, separators=(",", ":")).encode()
    unchanged = await client.post(
        "/v1/realtime/snapshot",
        content=raw2,
        headers={"x-realtime-signature": _sign(secret, raw2)},
    )
    assert unchanged.status_code == 200
    assert unchanged.json() == {"status": "unchanged", "version": 2}

    # New content creates version 3.
    payload3 = {**payload, "snapshot_id": "snap-3", "doc": _doc("Updated again")}
    raw3 = json.dumps(payload3, separators=(",", ":")).encode()
    updated = await client.post(
        "/v1/realtime/snapshot",
        content=raw3,
        headers={"x-realtime-signature": _sign(secret, raw3)},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "updated"
    assert updated.json()["version"] == 3

    async with admin_engine.connect() as conn:
        versions = (
            await conn.execute(
                select(document_versions.c.version, document_versions.c.source)
                .where(document_versions.c.document_id == uuid.UUID(doc_id))
                .order_by(document_versions.c.version)
            )
        ).all()
        snaps = await conn.scalar(
            select(func.count())
            .select_from(realtime_snapshots)
            .where(realtime_snapshots.c.document_id == uuid.UUID(doc_id))
        )
    assert [(r[0], r[1]) for r in versions] == [
        (1, "create"),
        (2, "realtime"),
        (3, "realtime"),
    ]
    assert snaps == 3


async def test_service_snapshot_auth_validation_and_tenant_isolation(
    client, admin_engine, settings
) -> None:
    ids = await _setup(client, admin_engine)
    tenant_id = ids["tenant_id"]
    doc_id = ids["doc_id"]
    secret = settings.realtime_secret or ""

    payload = {
        "tenant_id": str(tenant_id),
        "document_id": doc_id,
        "snapshot_id": "snap-auth",
        "doc": _doc("x"),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()

    missing = await client.post("/v1/realtime/snapshot", content=raw)
    assert missing.status_code == 401
    bad = await client.post(
        "/v1/realtime/snapshot",
        content=raw,
        headers={"x-realtime-signature": "0" * 64},
    )
    assert bad.status_code == 401
    assert bad.json()["type"] == "urn:secondbrain:problem:invalid-signature"

    # Valid signature but wrong tenant/document pair: document not found, no cross-tenant write.
    other_tenant = await seed_tenant(
        admin_engine, name="Other3", slug=f"rto3-{uuid.uuid4().hex[:8]}"
    )
    wrong_tenant = {**payload, "tenant_id": str(other_tenant)}
    raw_wrong = json.dumps(wrong_tenant, separators=(",", ":")).encode()
    not_found = await client.post(
        "/v1/realtime/snapshot",
        content=raw_wrong,
        headers={"x-realtime-signature": _sign(secret, raw_wrong)},
    )
    assert not_found.status_code == 404

    invalid_doc = {**payload, "doc": {"type": "not-a-doc"}}
    raw_invalid = json.dumps(invalid_doc, separators=(",", ":")).encode()
    invalid = await client.post(
        "/v1/realtime/snapshot",
        content=raw_invalid,
        headers={"x-realtime-signature": _sign(secret, raw_invalid)},
    )
    assert invalid.status_code == 422

    # No writes occurred.
    doc = await client.get(f"/v1/workspaces/{tenant_id}/documents/{doc_id}", headers=ids["headers"])
    assert doc.json()["version"] == 1


async def test_service_load_document_requires_token_and_returns_doc(
    client, admin_engine, settings
) -> None:
    ids = await _setup(client, admin_engine)
    url = f"/v1/realtime/documents/{ids['tenant_id']}/{ids['doc_id']}"

    missing = await client.get(url)
    assert missing.status_code == 401
    wrong = await client.get(url, headers={"x-realtime-token": "wrong"})
    assert wrong.status_code == 401

    ok = await client.get(url, headers={"x-realtime-token": settings.realtime_secret or ""})
    assert ok.status_code == 200
    body = ok.json()
    assert body["document_id"] == ids["doc_id"]
    assert body["title"] == "Live note"
    assert body["doc"]["content"][0]["content"][0]["text"] == "start"

    missing_doc = await client.get(
        f"/v1/realtime/documents/{ids['tenant_id']}/{uuid.uuid4()}",
        headers={"x-realtime-token": settings.realtime_secret or ""},
    )
    assert missing_doc.status_code == 404


async def test_user_realtime_snapshot_permissions(client, admin_engine) -> None:
    ids = await _setup(client, admin_engine)
    tenant_id = ids["tenant_id"]
    doc_id = ids["doc_id"]
    endpoint = f"/v1/workspaces/{tenant_id}/documents/{doc_id}/realtime-snapshot"

    viewer_id = await seed_user(admin_engine, "rt-viewer2@example.test")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "rt-viewer2@example.test")
    denied = await client.post(endpoint, json={"doc": _doc("nope")}, headers=viewer_headers)
    assert denied.status_code == 403

    member_id = await seed_user(admin_engine, "rt-member2@example.test")
    await seed_membership(admin_engine, tenant_id, member_id, "member")
    member_headers = await auth_headers(client, "rt-member2@example.test")
    saved = await client.post(
        endpoint,
        json={"doc": _doc("Manual collaborative save"), "snapshot_id": "manual-1"},
        headers=member_headers,
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["status"] == "updated"
    assert saved.json()["version"] == 2
    doc = await client.get(f"/v1/workspaces/{tenant_id}/documents/{doc_id}", headers=ids["headers"])
    assert doc.json()["plaintext"] == "Manual collaborative save"
    assert doc.json()["updated_by"] == str(member_id)


async def test_realtime_service_endpoints_503_when_unconfigured(
    settings: Settings, admin_engine
) -> None:
    disabled = settings.model_copy(update={"realtime_url": None, "realtime_secret": None})
    application = create_app(disabled)
    async with LifespanManager(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            resp = await client.post("/v1/realtime/snapshot", content=b"{}")
            assert resp.status_code == 503
            load = await client.get(f"/v1/realtime/documents/{uuid.uuid4()}/{uuid.uuid4()}")
            assert load.status_code == 503
    _ = admin_engine


async def test_service_snapshot_persists_and_loads_yjs_state(
    client, admin_engine, settings
) -> None:
    ids = await _setup(client, admin_engine)
    tenant_id = ids["tenant_id"]
    doc_id = ids["doc_id"]
    secret = settings.realtime_secret or ""
    state_bytes = b"\x01\x02\x03yjs-state"
    payload = {
        "tenant_id": str(tenant_id),
        "document_id": doc_id,
        "snapshot_id": "snap-state-1",
        "doc": _doc("With state"),
        "state": base64.b64encode(state_bytes).decode(),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    saved = await client.post(
        "/v1/realtime/snapshot",
        content=raw,
        headers={"x-realtime-signature": _sign(secret, raw)},
    )
    assert saved.status_code == 200, saved.text

    loaded = await client.get(
        f"/v1/realtime/documents/{tenant_id}/{doc_id}",
        headers={"x-realtime-token": secret},
    )
    assert loaded.status_code == 200
    body = loaded.json()
    assert body["state"] == base64.b64encode(state_bytes).decode()
    assert body["doc"]["content"][0]["content"][0]["text"] == "With state"

    # Updating state with same blocks still updates stored state.
    new_state = b"\x04\x05state-v2"
    payload2 = {
        **payload,
        "snapshot_id": "snap-state-2",
        "state": base64.b64encode(new_state).decode(),
    }
    raw2 = json.dumps(payload2, separators=(",", ":")).encode()
    second = await client.post(
        "/v1/realtime/snapshot",
        content=raw2,
        headers={"x-realtime-signature": _sign(secret, raw2)},
    )
    assert second.status_code == 200
    assert second.json()["status"] == "unchanged"
    loaded2 = await client.get(
        f"/v1/realtime/documents/{tenant_id}/{doc_id}",
        headers={"x-realtime-token": secret},
    )
    assert loaded2.json()["state"] == base64.b64encode(new_state).decode()

    bad_state = {**payload, "snapshot_id": "snap-state-3", "state": "not-base64!!"}
    raw_bad = json.dumps(bad_state, separators=(",", ":")).encode()
    rejected = await client.post(
        "/v1/realtime/snapshot",
        content=raw_bad,
        headers={"x-realtime-signature": _sign(secret, raw_bad)},
    )
    assert rejected.status_code == 422
