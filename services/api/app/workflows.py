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
