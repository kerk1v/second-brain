from __future__ import annotations

import asyncio
import logging
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from temporalio import activity
from temporalio.client import Client
from temporalio.common import WorkflowIDConflictPolicy
from temporalio.worker import Worker

from app.ai.activities import process_document_event, run_search_reindex, run_semantic_backfill
from app.ai.local_models import default_local_runtime
from app.attachments.activities import generate_attachment_preview
from app.attachments.storage import S3Storage
from app.config import Settings, get_settings
from app.db import create_db_engine
from app.reminders.activities import deliver_reminder
from app.tenancy import tenant_transaction
from app.workflows import (
    AttachmentPreviewWorkflow,
    DocumentProcessingWorkflow,
    ReminderWorkflow,
    SearchReindexWorkflow,
    SemanticBackfillWorkflow,
)

logger = logging.getLogger("second_brain.worker")

_engine: AsyncEngine | None = None
_storage = None
_settings: Settings | None = None
_local_runtime = None


@activity.defn(name="deliver_reminder")
async def deliver_reminder_activity(tenant_id: str, reminder_id: str) -> dict:
    assert _engine is not None
    return await deliver_reminder(_engine, tenant_id, reminder_id)


@activity.defn(name="generate_attachment_preview")
async def generate_attachment_preview_activity(tenant_id: str, attachment_id: str) -> dict:
    assert _engine is not None
    if _storage is None:
        return {"status": "storage-not-configured"}
    return await generate_attachment_preview(_engine, _storage, tenant_id, attachment_id)


@activity.defn(name="process_document_event")
async def process_document_event_activity(
    tenant_id: str, document_id: str, event_type: str
) -> dict:
    assert _engine is not None and _settings is not None
    return await process_document_event(
        _engine,
        _settings,
        uuid.UUID(tenant_id),
        uuid.UUID(document_id),
        event_type,
        runtime=_local_runtime,
    )


@activity.defn(name="backfill_workspace")
async def backfill_workspace_activity(
    tenant_id: str, generation: str, provider: str, model: str
) -> dict:
    assert _engine is not None and _settings is not None
    return await run_semantic_backfill(
        _engine,
        _settings,
        uuid.UUID(tenant_id),
        generation,
        provider,
        model,
        runtime=_local_runtime,
    )


@activity.defn(name="reindex_workspace")
async def reindex_workspace_activity(tenant_id: str) -> dict:
    assert _engine is not None and _settings is not None
    return await run_search_reindex(_engine, _settings, uuid.UUID(tenant_id))


async def dispatch_outbox_event(client, task_queue: str, row) -> None:
    event_type = row["event_type"]
    payload = row["payload"] or {}
    tenant_id = str(row["tenant_id"])
    event_id = str(row["id"])
    if event_type == "attachment.ready":
        attachment_id = str(payload.get("attachment_id") or row["aggregate_id"])
        await client.start_workflow(
            AttachmentPreviewWorkflow.run,
            args=[tenant_id, attachment_id],
            id=f"attachment-preview-{attachment_id}",
            task_queue=task_queue,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
        )
    elif event_type in ("document.changed", "document.deleted"):
        document_id = str(payload.get("document_id") or row["aggregate_id"])
        short_event = "deleted" if event_type == "document.deleted" else "changed"
        await client.start_workflow(
            DocumentProcessingWorkflow.run,
            args=[tenant_id, document_id, short_event],
            id=f"document-processing-{event_id}",
            task_queue=task_queue,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
        )
    elif event_type in ("semantic.backfill", "semantic.reembed"):
        await client.start_workflow(
            SemanticBackfillWorkflow.run,
            args=[
                tenant_id,
                str(payload.get("generation") or ""),
                str(payload.get("provider") or ""),
                str(payload.get("model") or ""),
            ],
            id=f"semantic-backfill-{event_id}",
            task_queue=task_queue,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
        )
    elif event_type == "search.reindex":
        await client.start_workflow(
            SearchReindexWorkflow.run,
            args=[tenant_id],
            id=f"search-reindex-{event_id}",
            task_queue=task_queue,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
        )


async def relay_outbox(engine: AsyncEngine, client: Client, task_queue: str) -> None:
    while True:
        try:
            async with engine.connect() as conn:
                rows = (
                    (
                        await conn.execute(
                            text(
                                "select id, tenant_id, event_type, aggregate_type, "
                                "aggregate_id, payload from fetch_unpublished_outbox(20)"
                            )
                        )
                    )
                    .mappings()
                    .all()
                )
            for row in rows:
                try:
                    await dispatch_outbox_event(client, task_queue, row)
                    async with tenant_transaction(
                        engine, row["tenant_id"], uuid.UUID(int=0)
                    ) as conn:
                        await conn.execute(
                            text(
                                "update outbox_events set published_at = now(), "
                                "attempts = attempts + 1 where id = :id"
                            ),
                            {"id": row["id"]},
                        )
                except Exception:
                    logger.warning("failed to publish outbox event %s", row["id"], exc_info=True)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("outbox relay iteration failed", exc_info=True)
        await asyncio.sleep(2)


async def run_worker(settings: Settings) -> None:
    global _engine, _storage, _settings, _local_runtime
    if not settings.temporal_target:
        raise RuntimeError("TEMPORAL_TARGET is required to run the worker")
    _engine = create_db_engine(settings.database_url)
    _settings = settings
    _local_runtime = default_local_runtime(settings)
    if (
        settings.s3_endpoint
        and settings.s3_bucket
        and settings.s3_access_key_id
        and settings.s3_secret_access_key
    ):
        _storage = S3Storage(settings)
    while True:
        try:
            client = await Client.connect(
                settings.temporal_target, namespace=settings.temporal_namespace
            )
            break
        except Exception:
            logger.warning("waiting for Temporal at %s", settings.temporal_target)
            await asyncio.sleep(3)
    relay = asyncio.create_task(relay_outbox(_engine, client, settings.temporal_task_queue))
    worker = Worker(
        client,
        task_queue=settings.temporal_task_queue,
        workflows=[
            ReminderWorkflow,
            AttachmentPreviewWorkflow,
            DocumentProcessingWorkflow,
            SemanticBackfillWorkflow,
            SearchReindexWorkflow,
        ],
        activities=[
            deliver_reminder_activity,
            generate_attachment_preview_activity,
            process_document_event_activity,
            backfill_workspace_activity,
            reindex_workspace_activity,
        ],
    )
    try:
        await worker.run()
    finally:
        relay.cancel()
        await _engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker(get_settings()))


if __name__ == "__main__":
    main()
