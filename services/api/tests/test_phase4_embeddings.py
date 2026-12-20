from __future__ import annotations

import uuid

from sqlalchemy import func, select, text, update

from app.ai.chunking import chunk_text
from app.ai.embedding import backfill_workspace, embed_workspace_document
from app.models import ai_usage, ai_workspace_settings, document_chunks
from tests.helpers import (
    FakeLocalRuntime,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)

LOCAL_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"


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
    settings = await client.patch(
        f"{base}/ai/settings",
        json={"semantic_enabled": True},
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
        "base": base,
    }


async def test_local_embedding_pipeline_chunks_usage_and_skip_unchanged(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine, text_body="A short note about embedding.")
    runtime = FakeLocalRuntime()
    app.state.local_runtime = runtime
    engine = app.state.engine
    settings = app.state.settings

    result = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], runtime=runtime
    )
    assert result["status"] == "embedded", result
    chunks = chunk_text("A short note about embedding.")
    assert result["chunks"] == len(chunks)
    assert runtime.embed_calls == 1
    assert runtime.embed_inputs and runtime.embed_inputs[0].startswith("passage: ")
    assert result["model"] == LOCAL_EMBEDDING_MODEL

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
        assert all(row["embedding_model"] == LOCAL_EMBEDDING_MODEL for row in rows)
        assert all(row["embedding_dimensions"] == 384 for row in rows)
        assert all(row["embedding_provider"] == "local" for row in rows)
        assert all(
            row["generation"] == env["settings_body"]["embedding_generation"] for row in rows
        )
        usage_rows = (
            await conn.execute(select(ai_usage).where(ai_usage.c.tenant_id == env["tenant_id"]))
        ).mappings().all()
        assert len(usage_rows) == 1
        usage = usage_rows[0]
        assert usage["feature"] == "embedding"
        assert usage["credential_scope"] == "local"
        assert usage["provider_config_id"] is None
        assert usage["provider"] == "local"
        assert usage["model"] == LOCAL_EMBEDDING_MODEL
        assert usage["input_tokens"] > 0
        assert usage["estimated_cost"] == 0
        assert usage["usage_is_estimated"] is True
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

    again = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], runtime=runtime
    )
    assert again["status"] == "unchanged"
    assert runtime.embed_calls == 1
    async with admin_engine.connect() as conn:
        count = await conn.scalar(
            select(func.count())
            .select_from(ai_usage)
            .where(ai_usage.c.tenant_id == env["tenant_id"])
        )
    assert count == 1


async def test_local_embedding_updates_changed_content_and_removes_stale_chunks(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine, text_body="First version of the note.")
    runtime = FakeLocalRuntime()
    engine = app.state.engine
    settings = app.state.settings
    await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], runtime=runtime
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
        engine, settings, env["tenant_id"], env["doc_id"], runtime=runtime
    )
    assert result["status"] == "embedded"
    assert runtime.embed_calls == 2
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


async def test_local_model_failure_records_usage_and_allows_retry(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    runtime.fail_embeddings = True
    engine = app.state.engine
    settings = app.state.settings
    result = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], runtime=runtime
    )
    assert result["status"] == "model-unavailable"
    async with admin_engine.connect() as conn:
        usage = (
            await conn.execute(select(ai_usage).where(ai_usage.c.tenant_id == env["tenant_id"]))
        ).mappings().all()
        assert len(usage) == 1
        assert usage[0]["status"] == "error"
        assert usage[0]["provider"] == "local"
        chunks_count = await conn.scalar(
            select(func.count())
            .select_from(document_chunks)
            .where(document_chunks.c.tenant_id == env["tenant_id"])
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

    runtime.fail_embeddings = False
    retried = await embed_workspace_document(
        engine, settings, env["tenant_id"], env["doc_id"], runtime=runtime
    )
    assert retried["status"] == "embedded"


async def test_local_embedding_ignores_provider_budget(app, client, admin_engine) -> None:
    env = await _setup(client, admin_engine)
    from decimal import Decimal

    from app.models import ai_usage as usage_table

    async with admin_engine.begin() as conn:
        await conn.execute(
            usage_table.insert().values(
                id=uuid.uuid4(),
                tenant_id=env["tenant_id"],
                credential_scope="tenant",
                feature="chat",
                provider="openai",
                model="gpt-4.1",
                input_tokens=100,
                total_tokens=100,
                estimated_cost=Decimal("0.01"),
                currency="USD",
                status="ok",
            )
        )
    await client.patch(
        f"{env['base']}/ai/settings",
        json={"monthly_budget_usd": 0.001},
        headers=env["headers"],
    )
    runtime = FakeLocalRuntime()
    result = await embed_workspace_document(
        app.state.engine,
        app.state.settings,
        env["tenant_id"],
        env["doc_id"],
        runtime=runtime,
    )
    assert result["status"] == "embedded"
    assert runtime.embed_calls == 1


async def test_backfill_and_reembed_switches_generation_atomically(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine, text_body="Initial content for reembedding.")
    engine = app.state.engine
    settings = app.state.settings
    runtime = FakeLocalRuntime()
    result = await backfill_workspace(
        engine,
        settings,
        env["tenant_id"],
        generation=env["settings_body"]["embedding_generation"],
        provider="local",
        model=LOCAL_EMBEDDING_MODEL,
        runtime=runtime,
    )
    assert result["status"] == "completed", result
    assert result["embedded_chunks"] == 1

    target_generation = f"gen-{uuid.uuid4().hex}"
    async with admin_engine.begin() as conn:
        await conn.execute(
            update(ai_workspace_settings)
            .where(ai_workspace_settings.c.tenant_id == env["tenant_id"])
            .values(
                reembed_status="pending",
                reembed_target_provider="local",
                reembed_target_model=LOCAL_EMBEDDING_MODEL,
                reembed_target_generation=target_generation,
            )
        )

    runtime.fail_embeddings = True
    failed = await backfill_workspace(
        engine,
        settings,
        env["tenant_id"],
        generation=target_generation,
        provider="local",
        model=LOCAL_EMBEDDING_MODEL,
        runtime=runtime,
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
        assert row["embedding_generation"] == env["settings_body"]["embedding_generation"]
        assert row["reembed_status"] == "failed"

    runtime.fail_embeddings = False
    done = await backfill_workspace(
        engine,
        settings,
        env["tenant_id"],
        generation=target_generation,
        provider="local",
        model=LOCAL_EMBEDDING_MODEL,
        runtime=runtime,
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
        assert gens[0].embedding_model == LOCAL_EMBEDDING_MODEL
