from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine


@asynccontextmanager
async def user_transaction(
    engine: AsyncEngine, user_id: uuid.UUID
) -> AsyncIterator[AsyncConnection]:
    """Transaction with only app.user_id set; app.tenant_id is explicitly empty."""
    async with engine.begin() as conn:
        await conn.execute(text("select set_config('app.tenant_id', '', true)"))
        await conn.execute(
            text("select set_config('app.user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
        yield conn


@asynccontextmanager
async def tenant_transaction(
    engine: AsyncEngine, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> AsyncIterator[AsyncConnection]:
    """Transaction with both tenant and user context set locally."""
    async with engine.begin() as conn:
        await conn.execute(
            text("select set_config('app.tenant_id', :tid, true)"),
            {"tid": str(tenant_id)},
        )
        await conn.execute(
            text("select set_config('app.user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
        yield conn


@asynccontextmanager
async def operator_transaction(
    engine: AsyncEngine, user_id: uuid.UUID
) -> AsyncIterator[AsyncConnection]:
    """Cross-tenant operator transaction: explicit operator flag, no tenant id."""
    async with engine.begin() as conn:
        await conn.execute(text("select set_config('app.tenant_id', '', true)"))
        await conn.execute(
            text("select set_config('app.user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
        await conn.execute(text("select set_config('app.operator', 'true', true)"))
        yield conn
