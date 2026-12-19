from __future__ import annotations

import json
import uuid

import httpx
from sqlalchemy import select, text

from app.ai.activities import process_document_event
from app.models import document_chunks, outbox_events
from app.search.meili import MeiliClient
from app.worker import dispatch_outbox_event
from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user

TENANT_KEY = "valid-tenant-key-for-processing"


def make_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/embeddings"):
            body = json.loads(request.content)
            dims = int(body.get("dimensions", 1536))
            inputs = body["input"]
            data = [
                {"index": index, "embedding": [1.0] + [0.0] * (dims - 1)}
                for index in range(len(inputs))
            ]
            tokens = sum(max(1, len(item) // 4) for item in inputs)
            return httpx.Response(
                200,
                json={"data": data, "usage": {"prompt_tokens": tokens, "total_tokens": tokens}},
            )
        return httpx.Response(404, json={"message": "not found"})

    return httpx.MockTransport(handler)


def make_meili_transport(store: dict) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/keys" and request.method == "GET":
            return httpx.Response(200, json={"results": []})
        if path == "/keys" and request.method == "POST":
            return httpx.Response(201, json={"key": "meili-search-key"})
        if path == "/indexes/documents" and request.method == "GET":
            return httpx.Response(200, json={"uid": "documents"})
        if path == "/indexes/documents/settings" and request.method == "PATCH":
            return httpx.Response(202, json={"taskUid": 1})
        if path == "/indexes/documents/documents" and request.method == "POST":
            for doc in json.loads(request.content):
                store[doc["id"]] = doc
            return httpx.Response(202, json={"taskUid": 2})
        if path.startswith("/indexes/documents/documents/") and request.method == "DELETE":
            store.pop(path.rsplit("/", 1)[-1], None)
            return httpx.Response(202, json={"taskUid": 3})
        return httpx.Response(404, json={"message": "unknown"})

    return httpx.MockTransport(handler)


async def _setup(client, admin_engine):
    suffix = uuid.uuid4().hex[:8]
    email = f"proc-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Proc", slug=f"proc-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    return {"tenant_id": tenant_id, "headers": headers, "base": f"/v1/workspaces/{tenant_id}"}


async def test_document_lifecycle_emits_outbox_events(client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    created = await client.post(
        f"{env['base']}/documents",
        json={
            "title": "Evented",
            "content": {
                "schema_version": 1,
                "blocks": [
                    {"type": "paragraph", "content": [{"type": "text", "text": "Body"}]}
                ],
            },
        },
        headers=env["headers"],
    )
    assert created.status_code == 201
    doc_id = created.json()["id"]
    updated = await client.patch(
        f"{env['base']}/documents/{doc_id}",
        json={
            "expected_version": 1,
            "title": "Evented v2",
            "content": {
                "schema_version": 1,
                "blocks": [
                    {"type": "paragraph", "content": [{"type": "text", "text": "Body v2"}]}
                ],
            },
        },
        headers=env["headers"],
    )
    assert updated.status_code == 200
    deleted = await client.delete(
        f"{env['base']}/documents/{doc_id}", headers=env["headers"]
    )
    assert deleted.status_code == 204

    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                select(outbox_events.c.event_type, outbox_events.c.payload).where(
                    outbox_events.c.tenant_id == env["tenant_id"],
                    outbox_events.c.aggregate_id == uuid.UUID(doc_id),
                )
            )
        ).mappings().all()
    assert [row["event_type"] for row in rows] == [
        "document.changed",
        "document.changed",
        "document.deleted",
    ]
    assert all(row["payload"]["document_id"] == doc_id for row in rows)


async def test_process_document_event_embeds_and_projects_and_cleans_up(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    ai_transport = make_transport()
    app.state.ai_transport = ai_transport
    meili_settings = app.state.settings.model_copy(
        update={
            "meilisearch_url": "http://meili.test",
            "meilisearch_api_key": "meili-admin-key",
            "meilisearch_search_key": "meili-static-search-key",
            "meilisearch_enabled": True,
        }
    )
    store: dict = {}
    meili = MeiliClient(meili_settings, transport=make_meili_transport(store))

    cred = await client.post(
        f"{env['base']}/ai/credentials",
        json={"provider": "openai", "api_key": TENANT_KEY, "scope": "tenant"},
        headers=env["headers"],
    )
    assert cred.status_code == 201, cred.text
    settings = await client.patch(
        f"{env['base']}/ai/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-small",
        },
        headers=env["headers"],
    )
    assert settings.status_code == 200, settings.text

    created = await client.post(
        f"{env['base']}/documents",
        json={
            "title": "Processing note",
            "content": {
                "schema_version": 1,
                "blocks": [
                    {
                        "type": "paragraph",
                        "content": [{"type": "text", "text": "Zebra content for indexing"}],
                    }
                ],
            },
        },
        headers=env["headers"],
    )
    doc_id = uuid.UUID(created.json()["id"])
    result = await process_document_event(
        app.state.engine,
        app.state.settings,
        env["tenant_id"],
        doc_id,
        "changed",
        transport=ai_transport,
        meili=meili,
    )
    assert result == {"embedding": "embedded", "projection": "projected"}, result
    async with admin_engine.connect() as conn:
        chunks = (
            await conn.execute(
                select(document_chunks).where(
                    document_chunks.c.tenant_id == env["tenant_id"],
                    document_chunks.c.document_id == doc_id,
                )
            )
        ).mappings().all()
    assert len(chunks) == 1
    assert str(doc_id) in store
    assert store[str(doc_id)]["tenant_id"] == str(env["tenant_id"])

    await client.delete(f"{env['base']}/documents/{doc_id}", headers=env["headers"])
    deleted = await process_document_event(
        app.state.engine,
        app.state.settings,
        env["tenant_id"],
        doc_id,
        "deleted",
        transport=ai_transport,
        meili=meili,
    )
    assert deleted == {"embedding": "deleted", "projection": "deleted"}
    assert str(doc_id) not in store
    async with admin_engine.connect() as conn:
        remaining = (
            await conn.execute(
                select(document_chunks).where(
                    document_chunks.c.tenant_id == env["tenant_id"],
                    document_chunks.c.document_id == doc_id,
                )
            )
        ).all()
    assert remaining == []


async def test_process_document_event_makes_no_ai_or_search_calls_when_disabled(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    created = await client.post(
        f"{env['base']}/documents",
        json={"title": "Plain note", "content": {"schema_version": 1, "blocks": []}},
        headers=env["headers"],
    )
    doc_id = uuid.UUID(created.json()["id"])
    state = {"embed_calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["embed_calls"] += 1
        return httpx.Response(500)

    result = await process_document_event(
        app.state.engine,
        app.state.settings,
        env["tenant_id"],
        doc_id,
        "changed",
        transport=httpx.MockTransport(handler),
    )
    assert result["embedding"] == "skipped"
    assert result["projection"] == "disabled"
    assert state["embed_calls"] == 0
    async with admin_engine.connect() as conn:
        usage_count = await conn.scalar(
            text("select count(*) from ai_usage where tenant_id = :tid"),
            {"tid": env["tenant_id"]},
        )
    assert usage_count == 0


class FakeTemporalClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def start_workflow(self, workflow_run, *, args, id, task_queue, id_conflict_policy):
        self.calls.append(
            {
                "args": args,
                "id": id,
                "task_queue": task_queue,
                "name": getattr(workflow_run, "__qualname__", str(workflow_run)),
            }
        )


async def test_dispatch_outbox_event_maps_events_to_workflows() -> None:
    client = FakeTemporalClient()
    tenant_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    attachment_id = uuid.uuid4()
    rows = [
        {
            "id": uuid.uuid4(),
            "tenant_id": tenant_id,
            "event_type": "document.changed",
            "aggregate_id": doc_id,
            "payload": {"document_id": str(doc_id)},
        },
        {
            "id": uuid.uuid4(),
            "tenant_id": tenant_id,
            "event_type": "document.deleted",
            "aggregate_id": doc_id,
            "payload": {},
        },
        {
            "id": uuid.uuid4(),
            "tenant_id": tenant_id,
            "event_type": "semantic.backfill",
            "aggregate_id": tenant_id,
            "payload": {
                "generation": "gen-1",
                "provider": "openai",
                "model": "text-embedding-3-small",
            },
        },
        {
            "id": uuid.uuid4(),
            "tenant_id": tenant_id,
            "event_type": "search.reindex",
            "aggregate_id": tenant_id,
            "payload": {},
        },
        {
            "id": uuid.uuid4(),
            "tenant_id": tenant_id,
            "event_type": "attachment.ready",
            "aggregate_id": attachment_id,
            "payload": {"attachment_id": str(attachment_id)},
        },
    ]
    for row in rows:
        await dispatch_outbox_event(client, "secondbrain", row)
    assert len(client.calls) == 5
    by_name = {call["name"]: call for call in client.calls}
    doc_calls = [call for call in client.calls if call["name"] == "DocumentProcessingWorkflow.run"]
    assert [call["args"] for call in doc_calls] == [
        [str(tenant_id), str(doc_id), "changed"],
        [str(tenant_id), str(doc_id), "deleted"],
    ]
    assert by_name["SemanticBackfillWorkflow.run"]["args"] == [
        str(tenant_id),
        "gen-1",
        "openai",
        "text-embedding-3-small",
    ]
    assert by_name["SearchReindexWorkflow.run"]["args"] == [str(tenant_id)]
    assert by_name["AttachmentPreviewWorkflow.run"]["args"] == [
        str(tenant_id),
        str(attachment_id),
    ]
    assert all(call["task_queue"] == "secondbrain" for call in client.calls)
