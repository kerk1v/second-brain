from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine

from app.ai.embedding import backfill_workspace, embed_workspace_document
from app.search.projection import (
    delete_document_derived,
    project_document,
    reindex_workspace,
)


async def process_document_event(
    engine: AsyncEngine,
    settings,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    event_type: str,
    *,
    runtime=None,
    transport=None,
    meili=None,
) -> dict[str, Any]:
    if event_type == "deleted":
        removed = await delete_document_derived(
            engine, settings, tenant_id, document_id, meili=meili, transport=transport
        )
        return {"embedding": "deleted", "projection": removed.get("status")}
    embed_result = await embed_workspace_document(
        engine, settings, tenant_id, document_id, runtime=runtime
    )
    projection = await project_document(
        engine, settings, tenant_id, document_id, meili=meili, transport=transport
    )
    return {
        "embedding": embed_result.get("status"),
        "projection": projection.get("status"),
    }


async def run_semantic_backfill(
    engine: AsyncEngine,
    settings,
    tenant_id: uuid.UUID,
    generation: str,
    provider: str,
    model: str,
    *,
    runtime=None,
) -> dict[str, Any]:
    return await backfill_workspace(
        engine,
        settings,
        tenant_id,
        generation=generation,
        provider=provider,
        model=model,
        runtime=runtime,
    )


async def run_search_reindex(
    engine: AsyncEngine, settings, tenant_id: uuid.UUID, *, meili=None, transport=None
) -> dict[str, Any]:
    return await reindex_workspace(
        engine, settings, tenant_id, meili=meili, transport=transport
    )
