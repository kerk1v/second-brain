from __future__ import annotations

import json
import re
import uuid

import httpx
from sqlalchemy import select, text

from app.ai.embedding import embed_workspace_document
from app.models import ai_usage, document_chunks
from app.search.meili import MeiliClient
from app.search.projection import delete_document_derived, project_document, reindex_workspace
from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user

TENANT_KEY = "valid-tenant-key-for-search"


def make_ai_transport(state: dict | None = None) -> httpx.MockTransport:
    state = state if state is not None else {
        "embed_calls": 0,
        "rerank_calls": 0,
        "fail_embeddings": False,
        "fail_rerank": False,
        "rerank_documents": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer valid-"):
            return httpx.Response(401, json={"error": {"message": "invalid api key"}})
        body = json.loads(request.content)
        if path.endswith("/embeddings"):
            state["embed_calls"] += 1
            if state["fail_embeddings"]:
                return httpx.Response(500, json={"error": {"message": "embedding down"}})
            inputs = body["input"]
            dims = int(body.get("dimensions", 1536))
            data = []
            for index, item in enumerate(inputs):
                lower = item.lower()
                vector = [0.0] * dims
                if any(word in lower for word in ("zebra", "equine", "stripes")):
                    vector[0] = 1.0
                elif "quantum" in lower:
                    vector[1] = 1.0
                else:
                    vector[2] = 1.0
                data.append({"index": index, "embedding": vector})
            tokens = sum(max(1, len(item) // 4) for item in inputs)
            return httpx.Response(
                200,
                json={"data": data, "usage": {"prompt_tokens": tokens, "total_tokens": tokens}},
            )
        if path.endswith("/rerank"):
            state["rerank_calls"] += 1
            if state["fail_rerank"]:
                return httpx.Response(500, json={"error": {"message": "rerank down"}})
            docs = body["documents"]
            state["rerank_documents"] = docs
            results = [
                {"index": index, "relevance_score": round(0.1 + index * 0.1, 2)}
                for index in range(len(docs))
            ]
            if path.endswith("/v2/rerank"):
                return httpx.Response(
                    200,
                    json={"results": results, "meta": {"billed_units": {"search_units": 1}}},
                )
            return httpx.Response(
                200, json={"data": results, "usage": {"total_tokens": 42}}
            )
        return httpx.Response(404, json={"error": {"message": "not found"}})

    transport = httpx.MockTransport(handler)
    transport.state = state
    return transport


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


async def _enable_semantic(client, env, transport):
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
    return settings.json()


async def test_hybrid_search_fuses_vector_and_keyword_and_meters_usage(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    transport = make_ai_transport()
    app.state.ai_transport = transport
    await _enable_semantic(client, env, transport)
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
            transport=transport,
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
    # Keyword + vector agreement puts the literal match first.
    assert ids[0] == str(literal)
    assert body["total"] == 2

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
        assert usage["credential_scope"] == "tenant"
        assert usage["provider"] == "openai"
        assert usage["model"] == "text-embedding-3-small"
        assert usage["input_tokens"] > 0
        assert usage["estimated_cost"] > 0

    # Filters apply to the vector candidate query as well.
    filtered = await client.get(
        f"{env['base']}/search",
        params={"q": "zebra", "tag": "alpha"},
        headers=env["headers"],
    )
    assert filtered.status_code == 200
    filtered_ids = [item["id"] for item in filtered.json()["items"]]
    assert filtered_ids == [str(semantic_only)]


async def test_hybrid_search_falls_back_to_fts_on_provider_failure_and_budget(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    transport = make_ai_transport()
    app.state.ai_transport = transport
    await _enable_semantic(client, env, transport)
    semantic_only = await _add_doc(client, env, "Equine notes", "Striped equine animals")
    literal = await _add_doc(client, env, "Zebra facts", "Zebra facts and stripes")
    for doc_id in (semantic_only, literal):
        await embed_workspace_document(
            app.state.engine,
            app.state.settings,
            env["tenant_id"],
            doc_id,
            transport=transport,
        )

    transport.state["fail_embeddings"] = True
    failed = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert failed.status_code == 200, failed.text
    failed_body = failed.json()
    assert failed_body["mode"] == "fts"
    assert failed_body["degraded"] is True
    assert failed_body["degraded_reason"] == "provider-error"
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

    transport.state["fail_embeddings"] = False
    from decimal import Decimal

    from app.models import ai_usage as usage_table

    async with admin_engine.begin() as conn:
        await conn.execute(
            usage_table.insert().values(
                id=uuid.uuid4(),
                tenant_id=env["tenant_id"],
                credential_scope="tenant",
                feature="embedding",
                provider="openai",
                model="text-embedding-3-small",
                input_tokens=100,
                total_tokens=100,
                estimated_cost=Decimal("0.01"),
                currency="USD",
                status="ok",
            )
        )
    await client.patch(
        f"{env['base']}/ai/settings",
        json={"monthly_budget_usd": 0.005},
        headers=env["headers"],
    )
    calls_before = transport.state["embed_calls"]
    budgeted = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert budgeted.status_code == 200
    budget_body = budgeted.json()
    assert budget_body["mode"] == "fts"
    assert budget_body["degraded"] is True
    assert budget_body["degraded_reason"] == "budget"
    assert transport.state["embed_calls"] == calls_before
    assert [item["id"] for item in budget_body["items"]] == [str(literal)]


async def test_rerank_reorders_results_records_usage_and_falls_back(
    app, client, admin_engine
) -> None:
    env = await _setup(client, admin_engine)
    transport = make_ai_transport()
    app.state.ai_transport = transport
    cred = await client.post(
        f"{env['base']}/ai/credentials",
        json={"provider": "cohere", "api_key": TENANT_KEY, "scope": "tenant"},
        headers=env["headers"],
    )
    assert cred.status_code == 201, cred.text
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
        json={
            "rerank_enabled": True,
            "rerank_provider": "cohere",
            "rerank_model": "rerank-v3.5",
        },
        headers=env["headers"],
    )
    assert settings.status_code == 200, settings.text

    reranked = await client.get(
        f"{env['base']}/search", params={"q": "zebra"}, headers=env["headers"]
    )
    assert reranked.status_code == 200, reranked.text
    body = reranked.json()
    assert body["reranked"] is True
    assert body["degraded"] is False
    # Fake reranker gives later candidates higher scores; order is reversed.
    assert [item["id"] for item in body["items"]] == list(reversed(baseline_ids))
    assert transport.state["rerank_calls"] == 1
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
        assert usage["provider"] == "cohere"
        assert usage["model"] == "rerank-v3.5"
        assert usage["credential_scope"] == "tenant"
        assert usage["user_id"] == env["user_id"]
        assert usage["request_units"] == 1
        assert usage["estimated_cost"] > 0

    transport.state["fail_rerank"] = True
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

    # Search for tenant A uses Meili with the derived search-only key and tenant filter.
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

    # Tag filter is passed to Meili.
    tagged = await client.get(
        f"{env_a['base']}/search", params={"q": "zebra", "tag": "beta"}, headers=env_a["headers"]
    )
    assert tagged.status_code == 200
    assert 'tags = "beta"' in meili_state["search_filters"][-1]

    # Meili failure falls back to PostgreSQL FTS with degraded flag.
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

    # Reindex endpoint authorization and outbox event.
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

    # Delete soft-deletes the document and removes projection state + Meili doc.
    deleted = await client.delete(f"{env_a['base']}/documents/{doc_a}", headers=env_a["headers"])
    assert deleted.status_code == 204
    gone = await project_document(
        app.state.engine, meili_settings, env_a["tenant_id"], doc_a, meili=meili
    )
    assert gone["status"] == "deleted"
    assert str(doc_a) not in meili_state["documents"]

    # Reindex projects all live documents of the tenant.
    extra = await _add_doc(client, env_b, "Second B", "zebra b2", [])
    result = await reindex_workspace(
        app.state.engine, meili_settings, env_b["tenant_id"], meili=meili
    )
    assert result["status"] == "completed"
    assert result["documents"] == 2
    assert str(extra) in meili_state["documents"]

    # Derived data deletion clears embeddings and search state and Meili entry.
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
