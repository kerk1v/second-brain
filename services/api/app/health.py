from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import text

from app.errors import ProblemException

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request) -> dict:
    engine = request.app.state.engine
    try:
        async with engine.connect() as conn:
            await conn.execute(text("select 1"))
    except Exception as exc:
        raise ProblemException(503, "not-ready", "Database unavailable") from exc
    return {"status": "ready"}
