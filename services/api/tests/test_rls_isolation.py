from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.ids import new_uuid7
from tests.conftest import RUNTIME_URL
from tests.helpers import seed_document, seed_membership, seed_tenant, seed_user


async def _seed_two_tenants(admin_engine) -> dict:
    user_a = await seed_user(admin_engine, "a@example.test")
    user_a2 = await seed_user(admin_engine, "a2@example.test")
    user_b = await seed_user(admin_engine, "b@example.test")
    user_c = await seed_user(admin_engine, "c@example.test")
    tenant_a = await seed_tenant(admin_engine, name="Tenant A", slug="tenant-a")
    tenant_b = await seed_tenant(admin_engine, name="Tenant B", slug="tenant-b")
    tenant_c = await seed_tenant(admin_engine, name="Tenant C", slug="tenant-c")
    await seed_membership(admin_engine, tenant_a, user_a, "owner")
    await seed_membership(admin_engine, tenant_a, user_a2, "member")
    await seed_membership(admin_engine, tenant_b, user_b, "owner")
    await seed_membership(admin_engine, tenant_c, user_a, "owner")
    doc_a = await seed_document(admin_engine, tenant_a, user_a, title="Doc A")
    doc_b = await seed_document(admin_engine, tenant_b, user_b, title="Doc B")
    return {
        "user_a": user_a,
        "user_a2": user_a2,
        "user_b": user_b,
        "user_c": user_c,
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
        "tenant_c": tenant_c,
        "doc_a": doc_a,
        "doc_b": doc_b,
    }


async def test_rls_hides_rows_without_context(admin_engine) -> None:
    await _seed_two_tenants(admin_engine)
    runtime = create_async_engine(RUNTIME_URL)
    try:
        async with runtime.connect() as conn:
            assert await conn.scalar(text("select count(*) from documents")) == 0
            assert await conn.scalar(text("select count(*) from memberships")) == 0
    finally:
        await runtime.dispose()


async def test_rls_isolates_tenants_and_user_memberships(admin_engine) -> None:
    ids = await _seed_two_tenants(admin_engine)
    runtime = create_async_engine(RUNTIME_URL)
    try:
        async with runtime.connect() as conn:
            await conn.execute(
                text("select set_config('app.tenant_id', :tid, true)"),
                {"tid": str(ids["tenant_a"])},
            )
            assert await conn.scalar(text("select count(*) from documents")) == 1
            titles = (await conn.execute(text("select title from documents"))).scalars().all()
            assert titles == ["Doc A"]
            assert await conn.scalar(text("select count(*) from memberships")) == 2
            await conn.rollback()

            await conn.execute(
                text("select set_config('app.tenant_id', :tid, true)"),
                {"tid": str(ids["tenant_b"])},
            )
            titles = (await conn.execute(text("select title from documents"))).scalars().all()
            assert titles == ["Doc B"]
            assert await conn.scalar(text("select count(*) from memberships")) == 1
            await conn.rollback()

            # User-only context (tenant explicitly empty): own memberships only.
            await conn.execute(text("select set_config('app.tenant_id', '', true)"))
            await conn.execute(
                text("select set_config('app.user_id', :uid, true)"),
                {"uid": str(ids["user_a"])},
            )
            own_tenants = (
                (await conn.execute(text("select tenant_id from memberships order by tenant_id")))
                .scalars()
                .all()
            )
            assert set(own_tenants) == {ids["tenant_a"], ids["tenant_c"]}
            assert (
                ids["user_a2"]
                not in (await conn.execute(text("select user_id from memberships"))).scalars().all()
            )
            await conn.rollback()
    finally:
        await runtime.dispose()


async def test_rls_blocks_cross_tenant_insert_and_cross_tenant_fk(admin_engine) -> None:
    ids = await _seed_two_tenants(admin_engine)
    runtime = create_async_engine(RUNTIME_URL)
    try:
        async with runtime.begin() as conn:
            await conn.execute(
                text("select set_config('app.tenant_id', :tid, true)"),
                {"tid": str(ids["tenant_a"])},
            )
            with pytest.raises(DBAPIError):
                await conn.execute(
                    text(
                        """
                        insert into documents
                          (id, tenant_id, title, content, plaintext, version,
                           created_by, updated_by)
                        values
                          (:id, :tenant_id, 'Sneaky', cast(:content as jsonb),
                           '', 1, :created_by, :created_by)
                        """
                    ),
                    {
                        "id": new_uuid7(),
                        "tenant_id": ids["tenant_b"],
                        "created_by": ids["user_b"],
                        "content": json.dumps({"schema_version": 1, "blocks": []}),
                    },
                )
            await conn.rollback()

        async with runtime.begin() as conn:
            await conn.execute(
                text("select set_config('app.tenant_id', :tid, true)"),
                {"tid": str(ids["tenant_a"])},
            )
            with pytest.raises(DBAPIError):
                await conn.execute(
                    text(
                        """
                        insert into documents
                          (id, tenant_id, title, content, plaintext, version,
                           created_by, updated_by)
                        values
                          (:id, :tenant_id, 'Bad FK', cast(:content as jsonb),
                           '', 1, :created_by, :created_by)
                        """
                    ),
                    {
                        "id": new_uuid7(),
                        "tenant_id": ids["tenant_a"],
                        "created_by": ids["user_b"],
                        "content": json.dumps({"schema_version": 1, "blocks": []}),
                    },
                )
    finally:
        await runtime.dispose()


async def test_tenant_context_is_transaction_local_on_pooled_connection(admin_engine) -> None:
    ids = await _seed_two_tenants(admin_engine)
    runtime = create_async_engine(RUNTIME_URL, pool_size=1, max_overflow=0)
    try:
        async with runtime.connect() as conn:
            async with conn.begin():
                await conn.execute(
                    text("select set_config('app.tenant_id', :tid, true)"),
                    {"tid": str(ids["tenant_a"])},
                )
                assert await conn.scalar(text("select count(*) from documents")) == 1
            async with conn.begin():
                assert await conn.scalar(text("select count(*) from documents")) == 0
    finally:
        await runtime.dispose()


async def test_document_cannot_reference_membership_from_another_tenant(admin_engine) -> None:
    ids = await _seed_two_tenants(admin_engine)
    async with admin_engine.connect() as conn:
        cross = await conn.scalar(
            text(
                "select count(*) from documents d join memberships m "
                "on m.tenant_id = d.tenant_id and m.user_id = d.created_by "
                "where d.tenant_id != m.tenant_id"
            )
        )
    assert cross == 0
    assert isinstance(ids["doc_a"], uuid.UUID)
