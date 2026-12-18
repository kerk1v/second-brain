from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Protocol

from temporalio.client import Client

from app.workflows import ReminderWorkflow

logger = logging.getLogger("second_brain.scheduler")


class ReminderScheduler(Protocol):
    async def schedule_reminder(
        self, tenant_id: uuid.UUID, reminder_id: uuid.UUID, remind_at: datetime
    ) -> str | None: ...

    async def cancel_reminder(self, workflow_id: str | None) -> None: ...


class NullScheduler:
    async def schedule_reminder(
        self, tenant_id: uuid.UUID, reminder_id: uuid.UUID, remind_at: datetime
    ) -> str | None:
        return None

    async def cancel_reminder(self, workflow_id: str | None) -> None:
        return None


class TemporalScheduler:
    def __init__(
        self,
        target: str,
        *,
        namespace: str = "default",
        task_queue: str = "secondbrain",
    ) -> None:
        self.target = target
        self.namespace = namespace
        self.task_queue = task_queue
        self._client: Client | None = None
        self._lock = asyncio.Lock()

    async def _get_client(self) -> Client:
        if self._client is not None:
            return self._client
        async with self._lock:
            if self._client is None:
                self._client = await Client.connect(self.target, namespace=self.namespace)
        return self._client

    async def schedule_reminder(
        self, tenant_id: uuid.UUID, reminder_id: uuid.UUID, remind_at: datetime
    ) -> str | None:
        client = await self._get_client()
        workflow_id = f"reminder-{reminder_id}"
        try:
            await client.start_workflow(
                ReminderWorkflow.run,
                args=[str(tenant_id), str(reminder_id), remind_at.isoformat()],
                id=workflow_id,
                task_queue=self.task_queue,
            )
        except Exception:
            logger.warning("failed to start reminder workflow", exc_info=True)
            return None
        return workflow_id

    async def cancel_reminder(self, workflow_id: str | None) -> None:
        if not workflow_id:
            return
        try:
            client = await self._get_client()
            await client.get_workflow_handle(workflow_id).cancel()
        except Exception:
            logger.warning("failed to cancel reminder workflow", exc_info=True)
