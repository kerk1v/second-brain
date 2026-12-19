from __future__ import annotations

from datetime import UTC, datetime, timedelta

from temporalio import workflow


@workflow.defn
class ReminderWorkflow:
    @workflow.run
    async def run(self, tenant_id: str, reminder_id: str, remind_at: str) -> str:
        target = datetime.fromisoformat(remind_at)
        if target.tzinfo is None:
            target = target.replace(tzinfo=UTC)
        delay = (target - workflow.now()).total_seconds()
        if delay > 0:
            await workflow.sleep(timedelta(seconds=delay))
        while True:
            result = await workflow.execute_activity(
                "deliver_reminder",
                args=[tenant_id, reminder_id],
                start_to_close_timeout=timedelta(seconds=30),
            )
            status = result.get("status", "done")
            if status == "deferred":
                wait = float(result.get("wait_seconds", 0))
                if wait > 0:
                    await workflow.sleep(timedelta(seconds=wait))
                    continue
            return status


@workflow.defn
class AttachmentPreviewWorkflow:
    @workflow.run
    async def run(self, tenant_id: str, attachment_id: str) -> str:
        result = await workflow.execute_activity(
            "generate_attachment_preview",
            args=[tenant_id, attachment_id],
            start_to_close_timeout=timedelta(seconds=60),
        )
        return str(result.get("status", "done"))


@workflow.defn
class DocumentProcessingWorkflow:
    @workflow.run
    async def run(self, tenant_id: str, document_id: str, event_type: str) -> str:
        result = await workflow.execute_activity(
            "process_document_event",
            args=[tenant_id, document_id, event_type],
            start_to_close_timeout=timedelta(seconds=120),
        )
        if isinstance(result, dict):
            return str(result.get("embedding") or "done")
        return "done"


@workflow.defn
class SemanticBackfillWorkflow:
    @workflow.run
    async def run(
        self, tenant_id: str, generation: str, provider: str, model: str
    ) -> str:
        result = await workflow.execute_activity(
            "backfill_workspace",
            args=[tenant_id, generation, provider, model],
            start_to_close_timeout=timedelta(hours=6),
        )
        if isinstance(result, dict):
            return str(result.get("status") or "done")
        return "done"


@workflow.defn
class SearchReindexWorkflow:
    @workflow.run
    async def run(self, tenant_id: str) -> str:
        result = await workflow.execute_activity(
            "reindex_workspace",
            args=[tenant_id],
            start_to_close_timeout=timedelta(hours=1),
        )
        if isinstance(result, dict):
            return str(result.get("status") or "done")
        return "done"
