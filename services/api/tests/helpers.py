from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine

from app.ids import new_uuid7
from app.models import documents, memberships, tenants, users


async def seed_user(
    engine: AsyncEngine,
    email: str,
    *,
    display_name: str = "Test User",
    clerk_user_id: str | None = None,
) -> uuid.UUID:
    user_id = new_uuid7()
    async with engine.begin() as conn:
        await conn.execute(
            users.insert().values(
                id=user_id,
                clerk_user_id=clerk_user_id or f"clerk:{email}",
                email=email,
                display_name=display_name,
            )
        )
    return user_id


async def seed_tenant(
    engine: AsyncEngine,
    *,
    name: str = "Workspace",
    slug: str | None = None,
    clerk_org_id: str | None = None,
) -> uuid.UUID:
    tenant_id = new_uuid7()
    slug = slug or f"ws-{tenant_id.hex[:10]}"
    async with engine.begin() as conn:
        await conn.execute(
            tenants.insert().values(
                id=tenant_id,
                slug=slug,
                name=name,
                clerk_org_id=clerk_org_id,
                settings={},
            )
        )
    return tenant_id


async def seed_membership(
    engine: AsyncEngine,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str = "owner",
    status: str = "active",
) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            memberships.insert().values(
                tenant_id=tenant_id,
                user_id=user_id,
                role=role,
                status=status,
            )
        )


DEFAULT_CONTENT: dict[str, Any] = {
    "schema_version": 1,
    "blocks": [{"type": "paragraph", "content": [{"type": "text", "text": "Hello world"}]}],
}


async def seed_document(
    engine: AsyncEngine,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    title: str = "Seed note",
    content: dict[str, Any] | None = None,
    plaintext: str | None = None,
    version: int = 1,
) -> uuid.UUID:
    doc_id = new_uuid7()
    content = content or DEFAULT_CONTENT
    plaintext = plaintext if plaintext is not None else "Hello world"
    async with engine.begin() as conn:
        await conn.execute(
            documents.insert().values(
                id=doc_id,
                tenant_id=tenant_id,
                title=title,
                content=content,
                plaintext=plaintext,
                version=version,
                created_by=user_id,
                updated_by=user_id,
            )
        )
    return doc_id


async def auth_headers(client, email: str) -> dict[str, str]:
    response = await client.post("/v1/dev/session", json={"email": email})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.deleted: list[str] = []
        self.presigned_gets: list[dict] = []

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def presign_put(self, key: str, content_type: str, expires: int) -> str:
        return f"https://silo-api.test/{key}?method=put&expires={expires}"

    def head_object(self, key: str):
        item = self.objects.get(key)
        if item is None:
            return None
        data, content_type = item
        return {"size": len(data), "content_type": content_type}

    def presign_get(
        self, key: str, expires: int, *, filename: str, content_type: str, inline: bool
    ) -> str:
        self.presigned_gets.append(
            {"key": key, "filename": filename, "content_type": content_type, "inline": inline}
        )
        return f"https://silo-api.test/{key}?method=get&expires={expires}"

    def delete_object(self, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop(key, None)

    def get_object(self, key: str) -> tuple[bytes, str]:
        return self.objects[key]

    def put_object(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)


class FakeScheduler:
    def __init__(self) -> None:
        self.scheduled: list[tuple] = []
        self.cancelled: list[str | None] = []

    async def schedule_reminder(self, tenant_id, reminder_id, remind_at):
        workflow_id = f"reminder-{reminder_id}"
        self.scheduled.append((tenant_id, reminder_id, remind_at, workflow_id))
        return workflow_id

    async def cancel_reminder(self, workflow_id):
        self.cancelled.append(workflow_id)


class FakeLocalRuntime:
    """Deterministic CPU-model stand-in for local embeddings and reranking."""

    def __init__(self) -> None:
        self.embed_calls = 0
        self.rerank_calls = 0
        self.embed_inputs: list[str] = []
        self.rerank_inputs: list[list[str]] = []
        self.embed_batch_sizes: list[int] = []
        self.fail_embeddings = False
        self.fail_rerank = False

    def embed_texts(self, texts: list[str], model: str) -> list[list[float]]:
        from app.ai.local_models import LocalModelError
        from app.ai.registry import LOCAL_EMBEDDING_MODEL

        assert model == LOCAL_EMBEDDING_MODEL
        self.embed_calls += 1
        self.embed_batch_sizes.append(len(texts))
        self.embed_inputs.extend(texts)
        if self.fail_embeddings:
            raise LocalModelError("local embedding unavailable")
        vectors: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            vector = [0.0] * 384
            if any(word in lower for word in ("zebra", "equine", "stripes")):
                vector[0] = 1.0
            elif "quantum" in lower:
                vector[1] = 1.0
            else:
                vector[2] = 1.0
            vectors.append(vector)
        return vectors

    def rerank(self, query: str, documents: list[str], model: str) -> list[float]:
        from app.ai.local_models import LocalModelError
        from app.ai.registry import LOCAL_RERANK_MODEL

        assert model == LOCAL_RERANK_MODEL
        self.rerank_calls += 1
        self.rerank_inputs.append(list(documents))
        if self.fail_rerank:
            raise LocalModelError("local rerank model unavailable")
        return [round(0.1 + index * 0.1, 2) for index in range(len(documents))]
