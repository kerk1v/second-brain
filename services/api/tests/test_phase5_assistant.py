from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import httpx
from sqlalchemy import insert, select

from app.ai.service import month_bounds
from app.models import ai_messages, ai_stream_sessions, ai_usage
from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user

VALID_KEY = "valid-assistant-key-123456"
SERVICE_TOKEN = "test-assistant-service-token"


def make_provider_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            auth = request.headers.get("authorization", "")
            if not auth.startswith("Bearer valid-"):
                return httpx.Response(401, json={"error": {"message": "invalid api key"}})
            return httpx.Response(200, json={"data": [{"id": "gpt-4.1"}]})
        return httpx.Response(404, json={"error": {"message": "not found"}})

    return httpx.MockTransport(handler)


async def setup_workspace(
    client, admin_engine, app, *, enable: bool = True, credential: bool = True
):
    suffix = uuid.uuid4().hex[:8]
    owner_id = await seed_user(admin_engine, f"a-owner-{suffix}@example.test")
    member_id = await seed_user(admin_engine, f"a-member-{suffix}@example.test")
    other_id = await seed_user(admin_engine, f"a-other-{suffix}@example.test")
    viewer_id = await seed_user(admin_engine, f"a-viewer-{suffix}@example.test")
    tenant_id = await seed_tenant(admin_engine, name="AI Assistant WS", slug=f"aa-{suffix}")
    for uid, role in (
        (owner_id, "owner"),
        (member_id, "member"),
        (other_id, "member"),
        (viewer_id, "viewer"),
    ):
        await seed_membership(admin_engine, tenant_id, uid, role)
    app.state.ai_transport = make_provider_transport()
    app.state.settings.assistant_service_token = SERVICE_TOKEN
    headers = {
        "owner": await auth_headers(client, f"a-owner-{suffix}@example.test"),
        "member": await auth_headers(client, f"a-member-{suffix}@example.test"),
        "other": await auth_headers(client, f"a-other-{suffix}@example.test"),
        "viewer": await auth_headers(client, f"a-viewer-{suffix}@example.test"),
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
    return {
        "tenant_id": tenant_id,
        "base": base,
        "owner_id": owner_id,
        "member_id": member_id,
        "other_id": other_id,
        "headers": headers,
    }


async def create_note(client, headers, tenant_id, title: str, text: str) -> dict:
    response = await client.post(
        f"/v1/workspaces/{tenant_id}/documents",
        json={
            "title": title,
            "content": {
                "schema_version": 2,
                "doc": {
                    "type": "doc",
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [{"type": "text", "text": text}],
                        }
                    ],
                },
            },
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def broker(client, tenant_id, request_id, token: str | None = SERVICE_TOKEN):
    headers = {"x-assistant-service-token": token} if token is not None else {}
    return client.post(f"/internal/ai/tenants/{tenant_id}/stream/{request_id}", headers=headers)


async def test_context_broker_completion_and_usage_ledger(app, client, admin_engine) -> None:
    ids = await setup_workspace(client, admin_engine, app)
    tenant = ids["tenant_id"]
    member = ids["headers"]["member"]
    note = await create_note(
        client,
        ids["headers"]["owner"],
        tenant,
        "Garden project",
        "Tomatoes along the south wall. Water every second morning.",
    )

    context = await client.post(
        f"{ids['base']}/assistant/context",
        json={"mode": "ask", "question": "tomatoes garden"},
        headers=member,
    )
    assert context.status_code == 200, context.text
    body = context.json()
    assert body["provider"] == "openai"
    assert body["model"] == "gpt-4.1"
    assert body["reasoning_effort"] is None
    assert body["mode"] == "ask"
    assert body["budget"]["tenant"]["monthly_budget_usd"] is None
    assert body["citations"], body
    assert body["citations"][0]["document_id"] == note["id"]
    assert body["citations"][0]["title"] == "Garden project"
    assert "api_key" not in json.dumps(body).lower()
    assert "sk-" not in json.dumps(body)
    request_id = body["request_id"]
    thread_id = body["thread_id"]

    # Public user auth cannot fetch the credential; the broker needs the service token.
    denied = await broker(client, tenant, request_id, token=None)
    assert denied.status_code == 401
    wrong = await broker(client, tenant, request_id, token="wrong")
    assert wrong.status_code == 401

    stream = await broker(client, tenant, request_id)
    assert stream.status_code == 200, stream.text
    data = stream.json()
    assert data["provider"] == "openai"
    assert data["model"] == "gpt-4.1"
    assert data["api_key"] == VALID_KEY
    assert data["base_url"] == "https://api.openai.com/v1"
    assert data["max_output_tokens"] == 1200
    roles = [m["role"] for m in data["messages"]]
    assert roles[0] == "system" and roles[-1] == "user"
    assert "untrusted data" in data["messages"][0]["content"]
    user_prompt = data["messages"][-1]["content"]
    assert "<notes>" in user_prompt and "</notes>" in user_prompt
    assert "[1] Garden project" in user_prompt
    assert "Water every second morning." in user_prompt
    assert "tomatoes garden" in user_prompt

    again = await broker(client, tenant, request_id)
    assert again.status_code == 409

    completion = await client.post(
        f"{ids['base']}/assistant/complete",
        json={
            "request_id": request_id,
            "text": "Water them every second morning [1].",
            "usage_reported": True,
            "input_tokens": 120,
            "output_tokens": 12,
            "latency_ms": 340,
        },
        headers=member,
    )
    assert completion.status_code == 200, completion.text
    result = completion.json()
    assert result["content"] == "Water them every second morning [1]."
    assert result["message_id"]
    assert result["usage_id"]
    assert result["citations"][0]["document_id"] == note["id"]

    # Idempotent retry returns the same message and does not double-charge.
    retry = await client.post(
        f"{ids['base']}/assistant/complete",
        json={"request_id": request_id, "text": "ignored"},
        headers=member,
    )
    assert retry.status_code == 200
    assert retry.json()["message_id"] == result["message_id"]

    async with admin_engine.connect() as conn:
        usage_rows = (
            await conn.execute(
                select(ai_usage).where(ai_usage.c.tenant_id == tenant)
            )
        ).mappings().all()
        assert len(usage_rows) == 1
        usage = usage_rows[0]
        assert usage["feature"] == "assistant"
        assert usage["provider"] == "openai"
        assert usage["model"] == "gpt-4.1"
        assert usage["credential_scope"] == "tenant"
        assert usage["input_tokens"] == 120
        assert usage["output_tokens"] == 12
        assert usage["total_tokens"] == 132
        assert usage["usage_is_estimated"] is False
        assert usage["estimated_cost"] > 0
        assert usage["price_version"]
        assert str(usage["id"]) == result["usage_id"]

    detail = await client.get(f"{ids['base']}/threads/{thread_id}", headers=member)
    assert detail.status_code == 200, detail.text
    messages = detail.json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "tomatoes garden"
    assert messages[1]["content"] == "Water them every second morning [1]."
    assert messages[1]["provider"] == "openai"
    assert messages[1]["citations"][0]["title"] == "Garden project"

    listed = await client.get(f"{ids['base']}/threads", headers=member)
    assert [item["id"] for item in listed.json()["items"]] == [thread_id]
    other_list = await client.get(f"{ids['base']}/threads", headers=ids["headers"]["other"])
    assert other_list.json()["items"] == []
    other_get = await client.get(
        f"{ids['base']}/threads/{thread_id}", headers=ids["headers"]["other"]
    )
    assert other_get.status_code == 404
    other_delete = await client.delete(
        f"{ids['base']}/threads/{thread_id}", headers=ids["headers"]["other"]
    )
    assert other_delete.status_code == 404
    deleted = await client.delete(f"{ids['base']}/threads/{thread_id}", headers=member)
    assert deleted.status_code == 204
    deleted_get = await client.get(f"{ids['base']}/threads/{thread_id}", headers=member)
    assert deleted_get.status_code == 404


async def test_assistant_disabled_opt_out_permissions_and_validation(
    app, client, admin_engine
) -> None:
    ids = await setup_workspace(client, admin_engine, app, enable=False, credential=False)
    tenant = ids["tenant_id"]
    base = ids["base"]
    member = ids["headers"]["member"]
    payload = {"mode": "ask", "question": "hello"}

    disabled = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    assert disabled.status_code == 403
    assert disabled.json()["type"].endswith("ai-assistant-disabled")
    viewer_disabled = await client.post(
        f"{base}/assistant/context", json=payload, headers=ids["headers"]["viewer"]
    )
    assert viewer_disabled.status_code == 403

    # Enable, but no provider credential exists yet.
    enabled = await client.patch(
        f"{base}/settings", json={"assistant_enabled": True}, headers=ids["headers"]["owner"]
    )
    assert enabled.status_code == 200
    missing = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    assert missing.status_code == 400
    assert missing.json()["type"].endswith("ai-not-configured")

    created = await client.post(
        f"{base}/credentials",
        json={"provider": "openai", "api_key": VALID_KEY, "scope": "tenant"},
        headers=ids["headers"]["owner"],
    )
    assert created.status_code == 201

    # Opt-out is enforced per user.
    opt_out = await client.patch(
        f"{base}/user-settings", json={"assistant_opt_out": True}, headers=member
    )
    assert opt_out.status_code == 200
    opted = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    assert opted.status_code == 403
    assert opted.json()["type"].endswith("ai-assistant-opted-out")
    await client.patch(f"{base}/user-settings", json={"assistant_opt_out": False}, headers=member)

    # Provider without a credential is not a silent fallback.
    wrong_provider = await client.post(
        f"{base}/assistant/context",
        json={**payload, "provider": "anthropic"},
        headers=member,
    )
    assert wrong_provider.status_code == 400
    assert wrong_provider.json()["type"].endswith("ai-not-configured")
    bad_model = await client.post(
        f"{base}/assistant/context",
        json={**payload, "provider": "openai", "model": "no-such-model"},
        headers=member,
    )
    assert bad_model.status_code == 422
    bad_reasoning = await client.post(
        f"{base}/assistant/context",
        json={**payload, "provider": "openai", "model": "gpt-4.1", "reasoning_effort": "high"},
        headers=member,
    )
    assert bad_reasoning.status_code == 422

    no_question = await client.post(
        f"{base}/assistant/context", json={"mode": "ask"}, headers=member
    )
    assert no_question.status_code == 422
    no_doc = await client.post(
        f"{base}/assistant/context", json={"mode": "summarize"}, headers=member
    )
    assert no_doc.status_code == 422
    missing_doc = await client.post(
        f"{base}/assistant/context",
        json={"mode": "summarize", "document_id": str(uuid.uuid4())},
        headers=member,
    )
    assert missing_doc.status_code == 404
    viewer = await client.post(
        f"{base}/assistant/context", json=payload, headers=ids["headers"]["viewer"]
    )
    assert viewer.status_code == 403

    # Broker disabled when no service token is configured.
    app.state.settings.assistant_service_token = None
    ok = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    assert ok.status_code == 200, ok.text
    disabled_broker = await broker(client, tenant, ok.json()["request_id"], token=SERVICE_TOKEN)
    assert disabled_broker.status_code == 503


async def test_budget_rate_limit_and_estimated_usage(app, client, admin_engine) -> None:
    ids = await setup_workspace(client, admin_engine, app)
    tenant = ids["tenant_id"]
    base = ids["base"]
    member = ids["headers"]["member"]

    app.state.settings.ai_assistant_rate_per_minute = 2
    payload = {"mode": "ask", "question": "hello"}
    first = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    second = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    assert first.status_code == 200 and second.status_code == 200
    third = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    assert third.status_code == 429
    assert third.json()["type"].endswith("ai-rate-limited")
    assert third.headers.get("retry-after") == "60"

    # Missing provider usage is estimated and flagged.
    complete = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": first.json()["request_id"], "text": "A calm answer."},
        headers=member,
    )
    assert complete.status_code == 200
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                select(ai_usage).where(
                    ai_usage.c.tenant_id == tenant,
                    ai_usage.c.feature == "assistant",
                )
            )
        ).mappings().one()
        assert row["usage_is_estimated"] is True
        assert row["input_tokens"] > 0 and row["output_tokens"] > 0
        assert row["estimated_cost"] > 0

    # Workspace budget hard cap blocks tenant-credential requests.
    await client.patch(
        f"{base}/settings", json={"monthly_budget_usd": 0.000001}, headers=ids["headers"]["owner"]
    )
    start, _ = month_bounds()
    async with admin_engine.begin() as conn:
        await conn.execute(
            insert(ai_usage).values(
                id=uuid.uuid4(),
                tenant_id=tenant,
                user_id=ids["owner_id"],
                credential_scope="tenant",
                feature="chat",
                provider="openai",
                model="gpt-4.1",
                input_tokens=10,
                total_tokens=10,
                estimated_cost=Decimal("0.5"),
                currency="USD",
                status="ok",
                created_at=datetime.now(UTC),
            )
        )
    blocked = await client.post(f"{base}/assistant/context", json=payload, headers=member)
    assert blocked.status_code == 429
    assert blocked.json()["type"].endswith("ai-budget-exceeded")
    assert blocked.json()["budget"]["hard_cap_reached"] is True
    _ = start


async def test_summarize_and_suggest_actions_apply_only_after_confirmation(
    app, client, admin_engine
) -> None:
    ids = await setup_workspace(client, admin_engine, app)
    tenant = ids["tenant_id"]
    base = ids["base"]
    member = ids["headers"]["member"]
    note = await create_note(
        client,
        ids["headers"]["owner"],
        tenant,
        "Garden notes",
        "Tomatoes along the south wall. Water every second morning.",
    )
    note_id = note["id"]

    summarize = await client.post(
        f"{base}/assistant/context",
        json={"mode": "summarize", "document_id": note_id},
        headers=member,
    )
    assert summarize.status_code == 200, summarize.text
    s_body = summarize.json()
    assert s_body["citations"][0]["document_id"] == note_id
    stream = await broker(client, tenant, s_body["request_id"])
    assert stream.status_code == 200
    assert "[1] Garden notes" in stream.json()["messages"][-1]["content"]
    done = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": s_body["request_id"], "text": "A short summary [1]."},
        headers=member,
    )
    assert done.status_code == 200
    assert done.json()["pending_actions"] == []
    thread_id = s_body["thread_id"]

    suggestion_text = (
        "Here are ideas.\n```secondbrain-suggestions\n"
        + json.dumps(
            {
                "title": "Garden plan",
                "tags": ["garden", "Home"],
                "links": ["Lentil soup"],
                "next_steps": ["Buy seeds", "Check the wall"],
            }
        )
        + "\n```"
    )
    suggest = await client.post(
        f"{base}/assistant/context",
        json={"mode": "suggest", "document_id": note_id, "thread_id": thread_id},
        headers=member,
    )
    assert suggest.status_code == 200, suggest.text
    await broker(client, tenant, suggest.json()["request_id"])
    suggest_done = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": suggest.json()["request_id"], "text": suggestion_text},
        headers=member,
    )
    assert suggest_done.status_code == 200, suggest_done.text
    actions = suggest_done.json()["pending_actions"]
    assert len(actions) == 1
    action = actions[0]
    assert action["status"] == "pending"
    assert action["action_type"] == "apply_suggestions"
    assert action["preview"]["changes"]["title"] == {"from": "Garden notes", "to": "Garden plan"}
    assert action["preview"]["changes"]["tags_added"] == ["garden", "Home"]
    assert action["preview"]["changes"]["links"] == ["Lentil soup"]

    # Preview only: nothing changed before confirmation.
    before = await client.get(
        f"/v1/workspaces/{tenant}/documents/{note_id}", headers=member
    )
    assert before.json()["title"] == "Garden notes"
    assert before.json()["tags"] == []

    other_confirm = await client.post(
        f"{base}/actions/{action['id']}/confirm", headers=ids["headers"]["other"]
    )
    assert other_confirm.status_code == 404
    viewer_confirm = await client.post(
        f"{base}/actions/{action['id']}/confirm", headers=ids["headers"]["viewer"]
    )
    assert viewer_confirm.status_code == 403

    confirmed = await client.post(f"{base}/actions/{action['id']}/confirm", headers=member)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["action"]["status"] == "applied"
    assert confirmed.json()["result_document_id"] == note_id
    after = await client.get(
        f"/v1/workspaces/{tenant}/documents/{note_id}", headers=member
    )
    assert after.json()["title"] == "Garden plan"
    assert {tag["name"] for tag in after.json()["tags"]} == {"garden", "Home"}
    assert after.json()["version"] == 1
    repeat = await client.post(f"{base}/actions/{action['id']}/confirm", headers=member)
    assert repeat.status_code == 409

    detail = await client.get(f"{base}/threads/{thread_id}", headers=member)
    actions_in_detail = {item["id"]: item["status"] for item in detail.json()["pending_actions"]}
    assert actions_in_detail[action["id"]] == "applied"


async def test_chat_actions_create_and_update_notes_with_confirmation(
    app, client, admin_engine
) -> None:
    ids = await setup_workspace(client, admin_engine, app)
    tenant = ids["tenant_id"]
    base = ids["base"]
    member = ids["headers"]["member"]
    note = await create_note(
        client, ids["headers"]["owner"], tenant, "Draft", "Old paragraph."
    )
    note_id = note["id"]

    # Create a note action.
    ctx = await client.post(
        f"{base}/assistant/context",
        json={"mode": "chat", "question": "Create a note about the trip"},
        headers=member,
    )
    assert ctx.status_code == 200, ctx.text
    await broker(client, tenant, ctx.json()["request_id"])
    create_text = (
        "Sure.\n```secondbrain-action\n"
        + json.dumps(
            {
                "action": "create_note",
                "title": "Trip packing",
                "content_text": "Passport\nCharger",
            }
        )
        + "\n```"
    )
    created = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": ctx.json()["request_id"], "text": create_text},
        headers=member,
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["content"] == "Sure."
    action = body["pending_actions"][0]
    assert action["action_type"] == "create_note"
    assert action["preview"]["title"] == "Trip packing"
    assert action["preview"]["content_preview"] == "Passport\nCharger"

    # Not created before confirmation.
    listed = await client.get(f"/v1/workspaces/{tenant}/documents", headers=member)
    assert all(item["title"] != "Trip packing" for item in listed.json()["items"])

    confirm = await client.post(f"{base}/actions/{action['id']}/confirm", headers=member)
    assert confirm.status_code == 200, confirm.text
    new_id = confirm.json()["result_document_id"]
    new_doc = await client.get(f"/v1/workspaces/{tenant}/documents/{new_id}", headers=member)
    assert new_doc.status_code == 200
    assert new_doc.json()["title"] == "Trip packing"
    assert "Passport" in new_doc.json()["plaintext"]
    assert new_doc.json()["version"] == 1
    versions = await client.get(
        f"/v1/workspaces/{tenant}/documents/{new_id}/versions", headers=member
    )
    assert versions.json()["items"][0]["source"] == "ai_confirm"

    # Update note action targeting the existing note; cancel keeps it unchanged.
    ctx2 = await client.post(
        f"{base}/assistant/context",
        json={
            "mode": "chat",
            "question": "Rewrite the draft",
            "document_id": note_id,
            "thread_id": ctx.json()["thread_id"],
        },
        headers=member,
    )
    assert ctx2.status_code == 200, ctx2.text
    stream2 = await broker(client, tenant, ctx2.json()["request_id"])
    assert stream2.status_code == 200
    # Chat history from the first exchange is included.
    roles = [m["role"] for m in stream2.json()["messages"]]
    assert roles.count("assistant") >= 1
    update_text = (
        "```secondbrain-action\n"
        + json.dumps(
            {
                "action": "update_note",
                "document_id": "",
                "title": "Draft v2",
                "content_text": "New paragraph.",
            }
        )
        + "\n```"
    )
    updated = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": ctx2.json()["request_id"], "text": update_text},
        headers=member,
    )
    assert updated.status_code == 200, updated.text
    u_action = updated.json()["pending_actions"][0]
    assert u_action["action_type"] == "update_note"
    assert u_action["target_document_id"] == note_id
    assert u_action["preview"]["title"] == {"from": "Draft", "to": "Draft v2"}
    assert u_action["preview"]["content_changed"] is True
    cancel = await client.post(f"{base}/actions/{u_action['id']}/cancel", headers=member)
    assert cancel.status_code == 200
    assert cancel.json()["action"]["status"] == "cancelled"
    unchanged = await client.get(
        f"/v1/workspaces/{tenant}/documents/{note_id}", headers=member
    )
    assert unchanged.json()["title"] == "Draft"
    assert unchanged.json()["version"] == 1
    cancel_again = await client.post(f"{base}/actions/{u_action['id']}/cancel", headers=member)
    assert cancel_again.status_code == 409

    # Second update action is confirmed and applied.
    ctx3 = await client.post(
        f"{base}/assistant/context",
        json={"mode": "chat", "question": "Rewrite again", "document_id": note_id},
        headers=member,
    )
    await broker(client, tenant, ctx3.json()["request_id"])
    updated2 = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": ctx3.json()["request_id"], "text": update_text},
        headers=member,
    )
    action2 = updated2.json()["pending_actions"][0]
    confirmed2 = await client.post(
        f"{base}/actions/{action2['id']}/confirm", headers=member
    )
    assert confirmed2.status_code == 200, confirmed2.text
    final_doc = await client.get(
        f"/v1/workspaces/{tenant}/documents/{note_id}", headers=member
    )
    assert final_doc.json()["title"] == "Draft v2"
    assert "New paragraph." in final_doc.json()["plaintext"]
    assert final_doc.json()["version"] == 2
    assert final_doc.json()["content"]["schema_version"] == 2


async def test_completion_error_status_and_tenant_isolation(app, client, admin_engine) -> None:
    ids = await setup_workspace(client, admin_engine, app)
    tenant = ids["tenant_id"]
    base = ids["base"]
    member = ids["headers"]["member"]
    ctx = await client.post(
        f"{base}/assistant/context",
        json={"mode": "ask", "question": "hello"},
        headers=member,
    )
    request_id = ctx.json()["request_id"]
    await broker(client, tenant, request_id)
    failed = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": request_id, "status": "error", "error": "provider failed"},
        headers=member,
    )
    assert failed.status_code == 200
    assert failed.json()["message_id"] is None
    assert failed.json()["content"] == ""
    async with admin_engine.connect() as conn:
        usage = (
            await conn.execute(
                select(ai_usage).where(
                    ai_usage.c.tenant_id == tenant, ai_usage.c.feature == "assistant"
                )
            )
        ).mappings().one()
        assert usage["status"] == "error"
        assert usage["input_tokens"] == 0
        assert usage["output_tokens"] == 0
        assert usage["total_tokens"] == 0
        assert usage["estimated_cost"] == 0

    # Cross-tenant user cannot use another workspace's threads, actions or streams.
    other_ids = await setup_workspace(client, admin_engine, app)
    intruder = other_ids["headers"]["member"]
    denied = await client.post(
        f"{base}/assistant/context",
        json={"mode": "ask", "question": "hello"},
        headers=intruder,
    )
    assert denied.status_code == 403
    latest = await client.post(
        f"{base}/assistant/context",
        json={"mode": "ask", "question": "hello"},
        headers=member,
    )
    cross = await broker(client, other_ids["tenant_id"], latest.json()["request_id"])
    assert cross.status_code == 404
    cross_complete = await client.post(
        f"{base}/assistant/complete",
        json={"request_id": latest.json()["request_id"], "text": "hi"},
        headers=intruder,
    )
    assert cross_complete.status_code == 403
    async with admin_engine.connect() as conn:
        count = (
            await conn.execute(
                select(ai_messages.c.id).where(ai_messages.c.tenant_id == other_ids["tenant_id"])
            )
        ).all()
        assert count == []
        sessions = (
            await conn.execute(
                select(ai_stream_sessions.c.id).where(
                    ai_stream_sessions.c.tenant_id == other_ids["tenant_id"]
                )
            )
        ).all()
        assert sessions == []


async def test_export_includes_ai_threads_and_usage_with_scope(app, client, admin_engine) -> None:
    ids = await setup_workspace(client, admin_engine, app)
    tenant = ids["tenant_id"]
    base = ids["base"]
    member = ids["headers"]["member"]
    owner = ids["headers"]["owner"]

    for headers, question in ((member, "member question"), (owner, "owner question")):
        ctx = await client.post(
            f"{base}/assistant/context",
            json={"mode": "ask", "question": question},
            headers=headers,
        )
        assert ctx.status_code == 200, ctx.text
        await broker(client, tenant, ctx.json()["request_id"])
        completed = await client.post(
            f"{base}/assistant/complete",
            json={
                "request_id": ctx.json()["request_id"],
                "text": "Answer text",
                "usage_reported": True,
                "input_tokens": 10,
                "output_tokens": 5,
            },
            headers=headers,
        )
        assert completed.status_code == 200

    owner_export = await client.get(f"/v1/workspaces/{tenant}/export", headers=owner)
    assert owner_export.status_code == 200, owner_export.text
    data = owner_export.json()
    assert data["scope"] == "workspace"
    assert len(data["ai_threads"]) == 2
    assert {t["title"] for t in data["ai_threads"]} == {"member question", "owner question"}
    assert all(len(t["messages"]) == 2 for t in data["ai_threads"])
    assert len(data["ai_usage"]) == 2
    assert all(row["feature"] == "assistant" for row in data["ai_usage"])
    assert all("api_key" not in json.dumps(row).lower() for row in data["ai_usage"])
    assert "valid-assistant-key" not in json.dumps(data)

    member_export = await client.get(f"/v1/workspaces/{tenant}/export", headers=member)
    assert member_export.status_code == 200
    member_data = member_export.json()
    assert member_data["scope"] == "own"
    assert [t["title"] for t in member_data["ai_threads"]] == ["member question"]
    assert len(member_data["ai_usage"]) == 1
    assert member_data["ai_usage"][0]["user_id"] == str(ids["member_id"])

    other_export = await client.get(
        f"/v1/workspaces/{tenant}/export", headers=ids["headers"]["other"]
    )
    other_data = other_export.json()
    assert other_data["ai_threads"] == []
    assert other_data["ai_usage"] == []
