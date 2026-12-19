from __future__ import annotations

import json
import uuid

import httpx
from sqlalchemy import func, select, text

from app.ai.chunking import chunk_text
from app.ai.embedding import backfill_workspace, embed_workspace_document
from app.models import ai_usage, ai_workspace_settings, document_chunks
from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user

TENANT_KEY = "valid-tenant-key-for-embeddings"


def make_embedding_transport(state: dict | None = None) -> httpx.MockTransport:
    state = state if state is not None else {"calls": 0, "fail": False, "batch_sizes": []}

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        if state.get("fail"):
            return httpx.Response(500, json={"error": {"message": "provider exploded"}})
        body = json.loads(request.content)
        inputs = body["input"]
        dims = int(body.get("dimensions", 1536))
        state["batch_sizes"].append(len(inputs))
        data = []
        for index, item in enumerate(inputs):
            vector = [0.0] * dims
            vector[0] = 1.0
            vector[1] = float(len(item) % 7)
            data.append({"index": index, "embedding": vector})
        tokens = sum(max(1, len(item) // 4) for item in inputs)
        return httpx.Response(
            200,
            json={"data": data, "usage": {"prompt_tokens": tokens, "total_tokens": tokens}},
        )

    transport = httpx.MockTransport(handler)
    transport.state = state
    return transport


def _content(text_body: str) -> dict:
    return {
        "schema_version": 1,
        "blocks": [{"type": "paragraph", "content": [{"type": "text", "text": text_body}]}],
    }


async def _setup(client, admin_engine, *, text_body: str = "Hello embedding world."):
    suffix = uuid.uuid4().hex[:8]
    email = f"emb-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Embeddings", slug=f"emb-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    base = f"/v1/workspaces/{tenant_id}"
    cred = await client.post(
        f"{base}/ai/credentials",
        json={"provider": "openai", "api_key": TENANT_KEY, "scope": "tenant"},
        headers=headers,
    )
    assert cred.status_code == 201, cred.text
    settings = await client.patch(
        f"{base}/ai/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-small",
        },
        headers=headers,
    )
    assert settings.status_code == 200, settings.text
    doc = await client.post(
        f"{base}/documents",
        json={"title": "Embedding note", "content": _content(text_body)},
        headers=headers,
    )
    assert doc.status_code == 201, doc.text
    return {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "headers": headers,
        "doc_id": uuid.UUID(doc.json()["id"]),
        "settings_body": settings.json(),
        "client": client,
    }


async def test_embedding_pipeline_chunks_usage_and_skip_unchanged(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine, text_body="A short note about embedding.")
    transport = make_embedding_transport()
    engine = app.state.engine
    settings = app.state.settings

    result = await embed_workspace_document(
        engine,
        settings,
        env["tenant_id"],
        env["doc_id"],
        transport=transport,
    )
    assert result["status"] == "embedded", result
    chunks = chunk_text("A short note about embedding.")
    assert result["chunks"] == len(chunks)
    assert transport.state["calls"] == 1

    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                select(document_chunks).where(
                    document_chunks.c.tenant_id == env["tenant_id"],
                    document_chunks.c.document_id == env["doc_id"],
                )
            )
        ).mappings().all()
        assert len(rows) == len(chunks)
        assert all(row["embedding"] is not None for row in rows)
        assert all(row["embedding_model"] == "text-embedding-3-small" for row in rows)
        assert all(row["embedding_dimensions"] == 1536 for row in rows)
        assert all(
            row["generation"] == env["settings_body"]["embedding_generation"] for row in rows
        )
        usage_rows = (
            await conn.execute(select(ai_usage).where(ai_usage.c.tenant_id == env["tenant_id"]))
        ).mappings().all()
        assert len(usage_rows) == 1
        usage = usage_rows[0]
        assert usage["feature"] == "embedding"
        assert usage["credential_scope"] == "tenant"
        assert usage["provider"] == "openai"
        assert usage["model"] == "text-embedding-3-small"
        assert usage["input_tokens"] > 0
        assert usage["estimated_cost"] > 0
        assert usage["price_version"]
        assert usage["usage_is_estimated"] is False
        assert usage["status"] == "ok"
        sync = (
            await conn.execute(
                text(
                    "select status, indexed_version from search_sync_state "
                    "where tenant_id = :tid and document_id = :did and target = 'embedding'"
                ),
                {"tid": env["tenant_id"], "did": env["doc_id"]},
            )
        ).mappings().one()
        assert sync["status"] == "ok"
        assert sync["indexed_version"] == 1

    # Unchanged content: no provider call, no additional usage.
    again = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], transport=transport
    )
    assert again["status"] == "unchanged"
    assert transport.state["calls"] == 1
    async with admin_engine.connect() as conn:
        count = await conn.scalar(
            select(func.count())
            .select_from(ai_usage)
            .where(ai_usage.c.tenant_id == env["tenant_id"])
        )
    assert count == 1


async def test_embedding_updates_changed_content_and_removes_stale_chunks(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine, text_body="First version of the note.")
    transport = make_embedding_transport()
    engine = app.state.engine
    settings = app.state.settings
    await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], transport=transport
    )

    updated = await client.patch(
        f"/v1/workspaces/{env['tenant_id']}/documents/{env['doc_id']}",
        json={
            "expected_version": 1,
            "title": "Embedding note",
            "content": _content("Second version with much more new text to embed."),
        },
        headers=env["headers"],
    )
    assert updated.status_code == 200, updated.text
    result = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], transport=transport
    )
    assert result["status"] == "embedded"
    assert transport.state["calls"] == 2
    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                select(document_chunks.c.text, document_chunks.c.generation).where(
                    document_chunks.c.tenant_id == env["tenant_id"],
                    document_chunks.c.document_id == env["doc_id"],
                )
            )
        ).all()
        assert len(rows) == 1
        assert "Second version" in rows[0].text
        count = await conn.scalar(
            select(func.count())
            .select_from(ai_usage)
            .where(ai_usage.c.tenant_id == env["tenant_id"])
        )
    assert count == 2


async def test_embedding_provider_failure_records_error_and_allows_retry(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    transport = make_embedding_transport({"calls": 0, "fail": True, "batch_sizes": []})
    engine = app.state.engine
    settings = app.state.settings
    result = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], transport=transport
    )
    assert result["status"] == "provider-error"
    async with admin_engine.connect() as conn:
        usage = (
            await conn.execute(select(ai_usage).where(ai_usage.c.tenant_id == env["tenant_id"]))
        ).mappings().all()
        assert len(usage) == 1
        assert usage[0]["status"] == "error"
        chunks_count = await conn.scalar(
            select(func.count()).select_from(document_chunks).where(
                document_chunks.c.tenant_id == env["tenant_id"]
            )
        )
        assert chunks_count == 0
        sync_status = await conn.scalar(
            text(
                "select status from search_sync_state where tenant_id = :tid "
                "and document_id = :did and target = 'embedding'"
            ),
            {"tid": env["tenant_id"], "did": env["doc_id"]},
        )
        assert sync_status == "error"

    transport.state["fail"] = False
    retried = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], transport=transport
    )
    assert retried["status"] == "embedded"


async def test_embedding_respects_hard_budget_without_calling_provider(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    from app.ai.pricing import compute_cost, get_price
    from app.ids import new_uuid7
    from app.models import ai_usage as usage_table

    price = get_price("openai", "text-embedding-3-small", "embeddings")
    async with admin_engine.begin() as conn:
        await conn.execute(
            usage_table.insert().values(
                id=new_uuid7(),
                tenant_id=env["tenant_id"],
                credential_scope="tenant",
                feature="embedding",
                provider="openai",
                model="text-embedding-3-small",
                input_tokens=1_000_000,
                total_tokens=1_000_000,
                estimated_cost=compute_cost(price, input_tokens=1_000_000),
                currency="USD",
                status="ok",
            )
        )
    await client.patch(
        f"/v1/workspaces/{env['tenant_id']}/ai/settings",
        json={"monthly_budget_usd": 0.01},
        headers=env["headers"],
    )
    transport = make_embedding_transport()
    result = await embed_workspace_document(
        app.state.engine,
        app.state.settings,
        env["tenant_id"],
        env["doc_id"],
        transport=transport,
    )
    assert result["status"] == "budget-exceeded"
    assert transport.state["calls"] == 0


async def test_backfill_and_reembed_switches_generation_atomically(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine, text_body="Initial content for reembedding.")
    engine = app.state.engine
    settings = app.state.settings
    transport = make_embedding_transport()
    # Backfill the active generation.
    result = await backfill_workspace(
        engine,
        settings,
        env["tenant_id"],
        generation=env["settings_body"]["embedding_generation"],
        provider="openai",
        model="text-embedding-3-small",
        transport=transport,
    )
    assert result["status"] == "completed", result
    assert result["embedded_chunks"] == 1

    # Request a model change -> pending reembed target.
    changed = await client.patch(
        f"/v1/workspaces/{env['tenant_id']}/ai/settings",
        json={
            "semantic_enabled": True,
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-large",
        },
        headers=env["headers"],
    )
    assert changed.status_code == 200, changed.text
    target_generation = changed.json()["reembed_target_generation"]
    assert target_generation

    # Simulate failure during reembed: active model/generation stays.
    transport.state["fail"] = True
    failed = await backfill_workspace(
        engine,
        settings,
        env["tenant_id"],
        generation=target_generation,
        provider="openai",
        model="text-embedding-3-large",
        transport=transport,
    )
    assert failed["status"] == "failed"
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                select(ai_workspace_settings).where(
                    ai_workspace_settings.c.tenant_id == env["tenant_id"]
                )
            )
        ).mappings().one()
        assert row["embedding_model"] == "text-embedding-3-small"
        assert row["embedding_generation"] == env["settings_body"]["embedding_generation"]
        assert row["reembed_status"] == "failed"

    # Retry successfully -> switch active model/generation and delete old chunks.
    transport.state["fail"] = False
    done = await backfill_workspace(
        engine,
        settings,
        env["tenant_id"],
        generation=target_generation,
        provider="openai",
        model="text-embedding-3-large",
        transport=transport,
    )
    assert done["status"] == "completed", done
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                select(ai_workspace_settings).where(
                    ai_workspace_settings.c.tenant_id == env["tenant_id"]
                )
            )
        ).mappings().one()
        assert row["embedding_model"] == "text-embedding-3-large"
        assert row["embedding_generation"] == target_generation
        assert row["reembed_status"] == "completed"
        gens = (
            await conn.execute(
                select(document_chunks.c.generation, document_chunks.c.embedding_model).where(
                    document_chunks.c.tenant_id == env["tenant_id"]
                )
            )
        ).all()
        assert len(gens) == 1
        assert gens[0].generation == target_generation
        assert gens[0].embedding_model == "text-embedding-3-large"
        usage_models = (
            await conn.execute(
                select(ai_usage.c.model).where(ai_usage.c.tenant_id == env["tenant_id"])
            )
        ).scalars().all()
        assert "text-embedding-3-large" in usage_models
