from __future__ import annotations

import json
import re
import uuid

import httpx
from sqlalchemy import select, text

from app.ai.embedding import embed_workspace_document
from app.models import ai_usage, document_chunks
from app.search.meili import MeiliClient
from app.search.projection import (
    delete_document_derived,
    project_document,
    reindex_workspace,
)
from tests.helpers import (
    FakeLocalRuntime,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)

LOCAL_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
LOCAL_RERANK_MODEL = "ms-marco-MiniLM-L-6-v2"


def _content(text_body: str) -> dict:
    return {
        "schema_version": 1,
        "blocks": [{"type": "paragraph", "content": [{"type": "text", "text": text_body}]}],
    }


async def _setup(client, admin_engine):
    suffix = uuid.uuid4().hex[:8]
    email = f"srch-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Search4", slug=f"s4-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    base = f"/v1/workspaces/{tenant_id}"
    return {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "headers": headers,
        "base": base,
    }


async def _add_doc(client, env, title, text_body, tag_names=None):
    payload = {"title": title, "content": _content(text_body)}
    if tag_names:
        payload["tag_names"] = tag_names
    response = await client.post(f"{env['base']}/documents", json=payload, headers=env["headers"])
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


async def _enable_semantic(client, env, app):
    settings = await client.patch(
        f"{env['base']}/ai/settings",
        json={"semantic_enabled": True},
        headers=env["headers"],
    )
    assert settings.status_code == 200, settings.text
    return settings.json()


async def test_hybrid_search_fuses_vector_and_keyword_and_meters_usage(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    app.state.local_runtime = runtime
    settings = await _enable_semantic(client, env, app)
    assert settings["embedding_provider"] == "local"
    assert settings["embedding_model"] == LOCAL_EMBEDDING_MODEL
    semantic_only = await _add_doc(
        client, env, "Equine notes", "Striped equine animals roam the savannah", ["alpha"]
    )
    literal = await _add_doc(client, env, "Zebra facts", "Zebra facts and stripes", ["beta"])
    unrelated = await _add_doc(client, env, "Quantum notes", "Quantum mechanics", ["alpha"])
    for doc_id in (semantic_only, literal, unrelated):
        result = await embed_workspace_document(
            app.state.engine,
            app.state.settings,
            env["tenant_id"],
            doc_id,
            runtime=runtime,
        )
        assert result["status"] == "embedded", result

    response = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "hybrid"
    assert body["degraded"] is False
    assert body["semantic_enabled"] is True
    ids = [item["id"] for item in body["items"]]
    assert set(ids) == {str(semantic_only), str(literal)}
    assert str(unrelated) not in ids
    assert ids[0] == str(literal)
    assert body["total"] == 2
    assert "query: zebra" in runtime.embed_inputs
    assert runtime.embed_calls >= 4

    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                select(ai_usage).where(
                    ai_usage.c.tenant_id == env["tenant_id"],
                    ai_usage.c.feature == "query_embedding",
                )
            )
        ).mappings().all()
        assert len(rows) == 1
        usage = rows[0]
        assert usage["user_id"] == env["user_id"]
        assert usage["credential_scope"] == "local"
        assert usage["provider_config_id"] is None
        assert usage["provider"] == "local"
        assert usage["model"] == LOCAL_EMBEDDING_MODEL
        assert usage["input_tokens"] > 0
        assert usage["estimated_cost"] == 0
        assert usage["usage_is_estimated"] is True

    filtered = await client.get(
        f"{env['base']}/search",
        params={"q": "zebra", "tag": "alpha"},
        headers=env["headers"],
    )
    assert filtered.status_code == 200
    filtered_ids = [item["id"] for item in filtered.json()["items"]]
    assert filtered_ids == [str(semantic_only)]


async def test_hybrid_search_falls_back_to_fts_on_local_model_failure(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    app.state.local_runtime = runtime
    await _enable_semantic(client, env, app)
    semantic_only = await _add_doc(client, env, "Equine notes", "Striped equine animals")
    literal = await _add_doc(client, env, "Zebra facts", "Zebra facts and stripes")
    for doc_id in (semantic_only, literal):
        await embed_workspace_document(
            app.state.engine,
            app.state.settings,
            env["tenant_id"],
            doc_id,
            runtime=runtime,
        )

    runtime.fail_embeddings = True
    failed = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert failed.status_code == 200, failed.text
    failed_body = failed.json()
    assert failed_body["mode"] == "fts"
    assert failed_body["degraded"] is True
    assert failed_body["degraded_reason"] == "embedding-unavailable"
    assert [item["id"] for item in failed_body["items"]] == [str(literal)]
    async with admin_engine.connect() as conn:
        error_rows = (
            await conn.execute(
                select(ai_usage).where(
                    ai_usage.c.tenant_id == env["tenant_id"],
                    ai_usage.c.feature == "query_embedding",
                    ai_usage.c.status == "error",
                )
            )
        ).mappings().all()
        assert len(error_rows) == 1
        assert error_rows[0]["provider"] == "local"

    # Local embeddings have zero cost and are not blocked by provider budgets.
    runtime.fail_embeddings = False
    await client.patch(
        f"{env['base']}/ai/settings",
        json={"monthly_budget_usd": 0.000000001},
        headers=env["headers"],
    )
    calls_before = runtime.embed_calls
    budgeted = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert budgeted.status_code == 200
    budget_body = budgeted.json()
    assert budget_body["mode"] == "hybrid"
    assert budget_body["degraded"] is False
    assert runtime.embed_calls == calls_before + 1
    assert str(semantic_only) in [item["id"] for item in budget_body["items"]]


async def test_rerank_reorders_results_records_usage_and_falls_back(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    runtime = FakeLocalRuntime()
    app.state.local_runtime = runtime
    first = await _add_doc(client, env, "Zebra one", "zebra alpha")
    second = await _add_doc(client, env, "Zebra two", "zebra beta")
    baseline = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    baseline_ids = [item["id"] for item in baseline.json()["items"]]
    assert set(baseline_ids) == {str(first), str(second)}
    assert baseline.json()["reranked"] is False
    settings = await client.patch(
        f"{env['base']}/ai/settings",
        json={"rerank_enabled": True},
        headers=env["headers"],
    )
    assert settings.status_code == 200, settings.text
    assert settings.json()["rerank_provider"] == "local"
    assert settings.json()["rerank_model"] == LOCAL_RERANK_MODEL

    reranked = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert reranked.status_code == 200, reranked.text
    body = reranked.json()
    assert body["reranked"] is True
    assert body["degraded"] is False
    assert [item["id"] for item in body["items"]] == list(reversed(baseline_ids))
    assert runtime.rerank_calls == 1
    assert runtime.rerank_inputs and len(runtime.rerank_inputs[0]) == 2
    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                select(ai_usage).where(
                    ai_usage.c.tenant_id == env["tenant_id"],
                    ai_usage.c.feature == "rerank",
                )
            )
        ).mappings().all()
        assert len(rows) == 1
        usage = rows[0]
        assert usage["provider"] == "local"
        assert usage["model"] == LOCAL_RERANK_MODEL
        assert usage["credential_scope"] == "local"
        assert usage["provider_config_id"] is None
        assert usage["user_id"] == env["user_id"]
        assert usage["request_units"] == 1
        assert usage["estimated_cost"] == 0
        assert usage["usage_is_estimated"] is True

    runtime.fail_rerank = True
    fallback = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert fallback.status_code == 200
    fallback_body = fallback.json()
    assert fallback_body["reranked"] is False
    assert fallback_body["degraded"] is True
    assert fallback_body["degraded_reason"] == "rerank-failed"
    assert [item["id"] for item in fallback_body["items"]] == baseline_ids
    async with admin_engine.connect() as conn:
        error_rows = (
            await conn.execute(
                select(ai_usage).where(
                    ai_usage.c.tenant_id == env["tenant_id"],
                    ai_usage.c.feature == "rerank",
                    ai_usage.c.status == "error",
                )
            )
        ).mappings().all()
        assert len(error_rows) == 1


def make_meili_transport(state: dict | None = None) -> httpx.MockTransport:
    state = state if state is not None else {
        "documents": {},
        "requests": [],
        "fail_search": False,
        "search_auth": [],
        "search_filters": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        auth = request.headers.get("authorization", "")
        state["requests"].append((request.method, path))
        if path == "/keys" and request.method == "GET":
            if auth != "Bearer meili-admin-key":
                return httpx.Response(403, json={"message": "bad admin key"})
            return httpx.Response(200, json={"results": []})
        if path == "/keys" and request.method == "POST":
            if auth != "Bearer meili-admin-key":
                return httpx.Response(403, json={"message": "bad admin key"})
            body = json.loads(request.content)
            assert body["actions"] == ["search"]
            return httpx.Response(201, json={"key": "meili-search-key"})
        if path == "/indexes/documents" and request.method == "GET":
            return httpx.Response(200, json={"uid": "documents"})
        if path == "/indexes/documents/settings" and request.method == "PATCH":
            return httpx.Response(202, json={"taskUid": 1})
        if path == "/indexes/documents/documents" and request.method == "POST":
            body = json.loads(request.content)
            if auth != "Bearer meili-admin-key":
                return httpx.Response(403, json={"message": "bad admin key"})
            for doc in body:
                state["documents"][doc["id"]] = doc
            return httpx.Response(202, json={"taskUid": 2})
        if path.startswith("/indexes/documents/documents/") and request.method == "DELETE":
            doc_id = path.rsplit("/", 1)[-1]
            state["documents"].pop(doc_id, None)
            return httpx.Response(202, json={"taskUid": 3})
        if path == "/indexes/documents/search" and request.method == "POST":
            state["search_auth"].append(auth)
            if state["fail_search"]:
                return httpx.Response(500, json={"message": "meili down"})
            body = json.loads(request.content)
            filter_text = body.get("filter", "")
            state["search_filters"].append(filter_text)
            match = re.search(r'tenant_id = "([^"]+)"', filter_text)
            tenant = match.group(1) if match else None
            hits = []
            for doc in state["documents"].values():
                if tenant and doc["tenant_id"] != tenant:
                    continue
                query = (body.get("q") or "").lower()
                if query and query not in (doc["title"] + " " + doc["plaintext"]).lower():
                    continue
                if 'tags = "beta"' in filter_text and "beta" not in doc.get("tags", []):
                    continue
                hits.append(
                    {
                        "id": doc["id"],
                        "title": doc["title"],
                        "plaintext": doc["plaintext"],
                        "_formatted": {"plaintext": doc["plaintext"][:120]},
                        "_rankingScore": 0.9,
                    }
                )
            return httpx.Response(
                200,
                json={"hits": hits, "estimatedTotalHits": len(hits)},
            )
        return httpx.Response(404, json={"message": f"unknown {path}"})

    transport = httpx.MockTransport(handler)
    transport.state = state
    return transport


async def test_meilisearch_projection_tenant_filter_fallback_reindex_and_delete(
    app, client, admin_engine
) -> None:
    meili_state = {
        "documents": {},
        "requests": [],
        "fail_search": False,
        "search_auth": [],
        "search_filters": [],
    }
    meili_transport = make_meili_transport(meili_state)
    meili_settings = app.state.settings.model_copy(
        update={
            "meilisearch_url": "http://meili.test",
            "meilisearch_api_key": "meili-admin-key",
            "meilisearch_search_key": None,
            "meilisearch_enabled": True,
        }
    )
    meili = MeiliClient(meili_settings, transport=meili_transport)
    app.state.meili_client = meili

    env_a = await _setup(client, admin_engine)
    env_b = await _setup(client, admin_engine)
    doc_a = await _add_doc(client, env_a, "Zebra A", "zebra in tenant a", ["beta"])
    doc_b = await _add_doc(client, env_b, "Zebra B", "zebra in tenant b", ["beta"])

    projected_a = await project_document(
        app.state.engine, meili_settings, env_a["tenant_id"], doc_a, meili=meili
    )
    assert projected_a["status"] == "projected", projected_a
    projected_b = await project_document(
        app.state.engine, meili_settings, env_b["tenant_id"], doc_b, meili=meili
    )
    assert projected_b["status"] == "projected", projected_b
    stored_a = meili_state["documents"][str(doc_a)]
    assert stored_a["tenant_id"] == str(env_a["tenant_id"])
    assert stored_a["tags"] == ["beta"]
    assert "updated_at_ts" in stored_a

    async with admin_engine.connect() as conn:
        sync = (
            await conn.execute(
                text(
                    "select target, status, indexed_version from search_sync_state "
                    "where tenant_id = :tid and document_id = :did"
                ),
                {"tid": env_a["tenant_id"], "did": doc_a},
            )
        ).mappings().one()
    assert sync["status"] == "ok"
    assert sync["indexed_version"] == 1

    found = await client.get(
        f"{env_a['base']}/search", params={"q": "zebra"}, headers=env_a["headers"]
    )
    assert found.status_code == 200, found.text
    body = found.json()
    assert [item["id"] for item in body["items"]] == [str(doc_a)]
    assert body["degraded"] is False
    assert meili_state["search_auth"][-1] == "Bearer meili-search-key"
    assert f'tenant_id = "{env_a["tenant_id"]}"' in meili_state["search_filters"][-1]
    assert str(env_b["tenant_id"]) not in meili_state["search_filters"][-1]

    tagged = await client.get(
        f"{env_a['base']}/search", params={"q": "zebra", "tag": "beta"}, headers=env_a["headers"]
    )
    assert tagged.status_code == 200
    assert 'tags = "beta"' in meili_state["search_filters"][-1]

    meili_state["fail_search"] = True
    fallback = await client.get(
        f"{env_a['base']}/search", params={"q": "zebra"}, headers=env_a["headers"]
    )
    assert fallback.status_code == 200
    fallback_body = fallback.json()
    assert fallback_body["degraded"] is True
    assert fallback_body["degraded_reason"] == "meilisearch-unavailable"
    assert [item["id"] for item in fallback_body["items"]] == [str(doc_a)]
    meili_state["fail_search"] = False

    reindex = await client.post(f"{env_a['base']}/search/reindex", headers=env_a["headers"])
    assert reindex.status_code == 202
    async with admin_engine.connect() as conn:
        events = (
            await conn.execute(
                text(
                    "select event_type from outbox_events where tenant_id = :tid "
                    "and event_type = 'search.reindex'"
                ),
                {"tid": env_a["tenant_id"]},
            )
        ).scalars().all()
    assert events == ["search.reindex"]

    deleted = await client.delete(f"{env_a['base']}/documents/{doc_a}", headers=env_a["headers"])
    assert deleted.status_code == 204
    gone = await project_document(
        app.state.engine, meili_settings, env_a["tenant_id"], doc_a, meili=meili
    )
    assert gone["status"] == "deleted"
    assert str(doc_a) not in meili_state["documents"]

    extra = await _add_doc(client, env_b, "Second B", "zebra b2", [])
    result = await reindex_workspace(
        app.state.engine, meili_settings, env_b["tenant_id"], meili=meili
    )
    assert result["status"] == "completed"
    assert result["documents"] == 2
    assert str(extra) in meili_state["documents"]

    async with admin_engine.connect() as conn:
        await conn.execute(
            text(
                "insert into document_chunks (id, tenant_id, document_id, generation, "
                "chunk_index, text, token_count, content_hash) values "
                "(:id, :tid, :did, 'gen-default', 0, 't', 1, 'h')"
            ),
            {"id": uuid.uuid4(), "tid": env_b["tenant_id"], "did": extra},
        )
    removed = await delete_document_derived(
        app.state.engine, meili_settings, env_b["tenant_id"], extra, meili=meili
    )
    assert removed["status"] == "deleted"
    assert str(extra) not in meili_state["documents"]
    async with admin_engine.connect() as conn:
        chunks = (
            await conn.execute(
                select(document_chunks).where(document_chunks.c.document_id == extra)
            )
        ).all()
    assert chunks == []
