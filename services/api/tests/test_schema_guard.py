from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.conftest import RUNTIME_URL
from tests.helpers import seed_document, seed_membership, seed_tenant, seed_user


async def test_tenant_tables_have_forced_rls_and_policies(admin_engine) -> None:
    async with admin_engine.connect() as conn:
        tenant_tables = (
            (
                await conn.execute(
                    text(
                        """
                    select distinct c.relname
                    from pg_class c
                    join pg_namespace n on n.oid = c.relnamespace
                    join information_schema.columns col
                      on col.table_schema = n.nspname
                     and col.table_name = c.relname
                     and col.column_name = 'tenant_id'
                    where n.nspname = 'public' and c.relkind = 'r'
                    """
                    )
                )
            )
            .scalars()
            .all()
        )
        assert set(tenant_tables) == {
            "memberships",
            "documents",
            "spaces",
            "tags",
            "document_tags",
            "document_links",
            "document_versions",
            "pins",
            "attachments",
            "user_workspace_preferences",
            "reminders",
            "notifications",
            "outbox_events",
            "realtime_snapshots",
            "realtime_document_states",
            "ai_provider_configs",
            "ai_workspace_settings",
            "ai_user_settings",
            "ai_usage",
            "document_chunks",
            "search_sync_state",
            "ai_threads",
            "ai_messages",
            "ai_pending_actions",
            "ai_stream_sessions",
            "workspace_invitations",
            "audit_events",
            "break_glass_grants",
            "support_tickets",
            "support_messages",
            "attachment_summary_sessions",
            "tag_embeddings",
            "document_share_links",
        }
        for table in tenant_tables:
            row = (
                await conn.execute(
                    text(
                        """
                        select c.relrowsecurity, c.relforcerowsecurity
                        from pg_class c
                        join pg_namespace n on n.oid = c.relnamespace
                        where n.nspname = 'public' and c.relname = :table
                        """
                    ),
                    {"table": table},
                )
            ).one()
            assert row.relrowsecurity is True, f"{table} RLS not enabled"
            assert row.relforcerowsecurity is True, f"{table} RLS not forced"
            policies = (
                await conn.execute(
                    text(
                        """
                        select polname, polcmd, pg_get_expr(polqual, polrelid) as qual,
                               pg_get_expr(polwithcheck, polrelid) as with_check
                        from pg_policy p
                        join pg_class c on c.oid = p.polrelid
                        join pg_namespace n on n.oid = c.relnamespace
                        where n.nspname = 'public' and c.relname = :table
                        """
                    ),
                    {"table": table},
                )
            ).all()
            assert policies, f"{table} has no RLS policy"
            for policy in policies:
                assert policy.qual and policy.with_check


async def test_runtime_role_is_not_owner_and_cannot_bypass_rls(admin_engine) -> None:
    runtime = create_async_engine(RUNTIME_URL)
    try:
        async with runtime.connect() as conn:
            role = (
                await conn.execute(
                    text(
                        """
                        select current_user as name, rolsuper, rolbypassrls
                        from pg_roles where rolname = current_user
                        """
                    )
                )
            ).one()
            assert role.name != "postgres"
            assert role.rolsuper is False
            assert role.rolbypassrls is False
            owners = (
                await conn.execute(
                    text(
                        """
                        select tablename, tableowner from pg_tables
                        where schemaname = 'public'
                          and tablename in ('memberships', 'documents')
                        """
                    )
                )
            ).all()
            for row in owners:
                assert row.tableowner != role.name
    finally:
        await runtime.dispose()
    _ = admin_engine


async def test_vector_extension_and_alembic_revision(admin_engine) -> None:
    async with admin_engine.connect() as conn:
        has_vector = await conn.scalar(
            text("select count(*) from pg_extension where extname = 'vector'")
        )
        revision = await conn.scalar(text("select version_num from alembic_version"))
    assert has_vector == 1
    assert revision == "0019_usage_distinct_members"


async def test_identity_schema_is_local_only(admin_engine) -> None:
    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "select table_name, column_name from information_schema.columns "
                    "where table_schema = 'public' and table_name in ('users', 'tenants')"
                )
            )
        ).all()
    columns: dict[str, set[str]] = {}
    for table_name, column_name in rows:
        columns.setdefault(table_name, set()).add(column_name)
    assert columns["users"] == {
        "id",
        "email",
        "display_name",
        "password_hash",
        "email_verified_at",
        "is_operator",
        "failed_login_attempts",
        "locked_until",
        "created_at",
        "updated_at",
        "deleted_at",
    }
    assert columns["tenants"] == {
        "id",
        "slug",
        "name",
        "settings",
        "created_at",
        "updated_at",
        "deleted_at",
    }


async def test_user_billing_table_columns(admin_engine) -> None:
    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "select column_name from information_schema.columns "
                    "where table_schema = 'public' and table_name = 'user_billing'"
                )
            )
        ).scalars().all()
    assert set(rows) == {
        "user_id",
        "plan",
        "subscription_status",
        "plan_source",
        "billing_interval",
        "stripe_customer_id",
        "stripe_subscription_id",
        "current_period_end",
        "trial_ends_at",
        "trial_used",
        "feature_overrides",
        "created_at",
        "updated_at",
    }


async def test_document_chunks_embedding_is_local_384_dimensions(admin_engine) -> None:
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "select format_type(a.atttypid, a.atttypmod) as type "
                    "from pg_attribute a join pg_class c on c.oid = a.attrelid "
                    "where c.relname = 'document_chunks' and a.attname = 'embedding'"
                )
            )
        ).one()
    assert row.type == "vector(384)"


async def test_fts_generated_column_indexes_title_and_body(admin_engine) -> None:
    user_id = await seed_user(admin_engine, "fts@example.test")
    tenant_id = await seed_tenant(admin_engine, name="FTS", slug="fts-ws")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    await seed_document(
        admin_engine,
        tenant_id,
        user_id,
        title="Searchable Heading",
        plaintext="Body contains unicorn",
    )
    async with admin_engine.connect() as conn:
        title_match = await conn.scalar(
            text(
                "select count(*) from documents where tenant_id = :tid "
                "and search_vector @@ websearch_to_tsquery('simple', 'Searchable')"
            ),
            {"tid": tenant_id},
        )
        body_match = await conn.scalar(
            text(
                "select count(*) from documents where tenant_id = :tid "
                "and search_vector @@ websearch_to_tsquery('simple', 'unicorn')"
            ),
            {"tid": tenant_id},
        )
    assert title_match == 1
    assert body_match == 1
