"""target break-glass grants at users instead of workspaces

Revision ID: 0020_break_glass_user_target
Revises: 0019_usage_distinct_members
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0020_break_glass_user_target"
down_revision = "0019_usage_distinct_members"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE break_glass_grants
          ADD COLUMN IF NOT EXISTS user_id uuid REFERENCES users(id) ON DELETE CASCADE
        """
    )
    op.execute(
        """
        UPDATE break_glass_grants
        SET user_id = workspace_owner_id(tenant_id)
        WHERE user_id IS NULL
        """
    )
    op.execute("DELETE FROM break_glass_grants WHERE user_id IS NULL")
    op.execute("ALTER TABLE break_glass_grants ALTER COLUMN user_id SET NOT NULL")
    # Dropping tenant_id also removes the tenant-bound RLS policy and unique key.
    op.execute("ALTER TABLE break_glass_grants DROP COLUMN tenant_id CASCADE")
    op.execute("DROP INDEX IF EXISTS break_glass_grants_tenant_idx")
    op.execute(
        "CREATE INDEX IF NOT EXISTS break_glass_grants_user_idx "
        "ON break_glass_grants (user_id, expires_at DESC)"
    )
    op.execute(
        """
        CREATE POLICY break_glass_grants_operator_only ON break_glass_grants
        USING (current_setting('app.operator', true) = 'true')
        WITH CHECK (current_setting('app.operator', true) = 'true')
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS break_glass_grants_operator_only ON break_glass_grants")
    op.execute(
        """
        ALTER TABLE break_glass_grants
          ADD COLUMN IF NOT EXISTS tenant_id uuid REFERENCES tenants(id) ON DELETE CASCADE
        """
    )
    op.execute(
        """
        UPDATE break_glass_grants g
        SET tenant_id = (
          SELECT t.id FROM tenants t
          WHERE t.deleted_at IS NULL
            AND workspace_owner_id(t.id) = g.user_id
          ORDER BY t.created_at
          LIMIT 1
        )
        WHERE tenant_id IS NULL
        """
    )
    op.execute("DELETE FROM break_glass_grants WHERE tenant_id IS NULL")
    op.execute("ALTER TABLE break_glass_grants ALTER COLUMN tenant_id SET NOT NULL")
    op.execute("ALTER TABLE break_glass_grants DROP COLUMN IF EXISTS user_id CASCADE")
    op.execute("DROP INDEX IF EXISTS break_glass_grants_user_idx")
    op.execute(
        "CREATE INDEX IF NOT EXISTS break_glass_grants_tenant_idx "
        "ON break_glass_grants (tenant_id, expires_at DESC)"
    )
    op.execute(
        "ALTER TABLE break_glass_grants ADD CONSTRAINT break_glass_grants_tenant_id_id_key "
        "UNIQUE (tenant_id, id)"
    )
    op.execute(
        """
        CREATE POLICY break_glass_grants_tenant_isolation ON break_glass_grants
        USING (
          tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
          OR current_setting('app.operator', true) = 'true'
        )
        WITH CHECK (
          tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
          OR current_setting('app.operator', true) = 'true'
        )
        """
    )
