from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import asyncpg
import httpx
import pytest
from asgi_lifespan import LifespanManager
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import Settings
from app.main import create_app

MIGRATION_URL = os.environ.get(
    "TEST_MIGRATION_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/secondbrain_test",
)
RUNTIME_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://secondbrain_app:apppass@127.0.0.1:5432/secondbrain_test",
)

API_DIR = Path(__file__).resolve().parents[1]
TEST_AI_KEY = base64.b64encode(bytes(range(32))).decode()


def _plain_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


async def _ensure_role(migration_url: str, runtime_url: str) -> None:
    parsed = urlparse(runtime_url)
    role = parsed.username or "secondbrain_app"
    password = parsed.password or ""
    conn = await asyncpg.connect(_plain_dsn(migration_url))
    try:
        exists = await conn.fetchval("select 1 from pg_roles where rolname = $1", role)
        if exists:
            await conn.execute(
                f"alter role {role} with login password {_sql_literal(password)} "
                "nosuperuser nobypassrls"
            )
        else:
            await conn.execute(
                f"create role {role} with login password {_sql_literal(password)} "
                "nosuperuser nobypassrls"
            )
    finally:
        await conn.close()


async def _reset_schema(migration_url: str) -> None:
    conn = await asyncpg.connect(_plain_dsn(migration_url))
    try:
        await conn.execute("drop schema if exists public cascade")
        await conn.execute("create schema public")
    finally:
        await conn.close()


def _prepare_database() -> None:
    asyncio.run(_ensure_role(MIGRATION_URL, RUNTIME_URL))
    asyncio.run(_reset_schema(MIGRATION_URL))
    env = os.environ.copy()
    env["DATABASE_MIGRATION_URL"] = MIGRATION_URL
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(API_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("alembic upgrade head failed:\n" + result.stdout + "\n" + result.stderr)


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    _prepare_database()


@pytest.fixture
async def admin_engine() -> AsyncEngine:
    engine = create_async_engine(MIGRATION_URL, pool_pre_ping=True)
    yield engine
    await engine.dispose()


@pytest.fixture(autouse=True)
async def reset_db(admin_engine: AsyncEngine) -> None:
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("truncate table webhook_events, documents, memberships, tenants, users cascade")
        )


@pytest.fixture
def settings() -> Settings:
    return Settings(
        app_env="test",
        database_url=RUNTIME_URL,
        database_migration_url=MIGRATION_URL,
        auth_mode="dev",
        dev_session_secret="test-session-secret-not-for-production",
        dev_allow_signup=True,
        dev_seed=False,
        otel_exporter_otlp_endpoint=None,
        realtime_url="wss://realtime.test/realtime",
        realtime_secret="test-realtime-secret-not-for-production",
        realtime_ttl_seconds=900,
        ai_credential_encryption_key=TEST_AI_KEY,
        ai_credential_key_id="v1",
        ai_credential_previous_keys=None,
    )


@pytest.fixture
async def app(settings: Settings):
    application = create_app(settings)
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def sign_svix_headers(secret: str, msg_id: str, body: bytes, timestamp: str) -> dict[str, str]:
    key = base64.b64decode(secret.split("_", 1)[1])
    signed = f"{msg_id}.{timestamp}.".encode() + body
    signature = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return {
        "svix-id": msg_id,
        "svix-timestamp": timestamp,
        "svix-signature": f"v1,{signature}",
        "content-type": "application/json",
    }
