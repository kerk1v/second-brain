"""count distinct members across owned workspaces for user plan usage

Revision ID: 0019_usage_distinct_members
Revises: 0018_user_plans
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0019_usage_distinct_members"
down_revision = "0018_user_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION user_owned_usage(p_user_id uuid)
        RETURNS jsonb
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
        AS $$
          WITH owned AS (
            SELECT w AS id FROM user_owned_workspace_ids(p_user_id) AS w
          )
          SELECT jsonb_build_object(
            'workspaces', (SELECT count(*) FROM owned),
            'documents', (
              SELECT count(*) FROM documents d
              WHERE d.tenant_id IN (SELECT id FROM owned)
                AND d.deleted_at IS NULL
            ),
            'members', (
              SELECT count(DISTINCT m.user_id) FROM memberships m
              WHERE m.tenant_id IN (SELECT id FROM owned)
                AND m.status = 'active'
            ),
            'pending_invitations', (
              SELECT count(DISTINCT lower(i.email)) FROM workspace_invitations i
              WHERE i.tenant_id IN (SELECT id FROM owned)
                AND i.status = 'pending'
                AND i.expires_at > now()
            ),
            'storage_bytes', (
              SELECT coalesce(sum(a.size_bytes), 0) FROM attachments a
              WHERE a.tenant_id IN (SELECT id FROM owned)
                AND a.deleted_at IS NULL
                AND a.status NOT IN ('failed', 'deleted')
            )
          );
        $$
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT EXECUTE ON FUNCTION user_owned_usage(uuid) TO secondbrain_app;
          END IF;
          REVOKE ALL ON FUNCTION user_owned_usage(uuid) FROM PUBLIC;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION user_owned_usage(p_user_id uuid)
        RETURNS jsonb
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
        AS $$
          WITH owned AS (
            SELECT w AS id FROM user_owned_workspace_ids(p_user_id) AS w
          )
          SELECT jsonb_build_object(
            'workspaces', (SELECT count(*) FROM owned),
            'documents', (
              SELECT count(*) FROM documents d
              WHERE d.tenant_id IN (SELECT id FROM owned)
                AND d.deleted_at IS NULL
            ),
            'members', (
              SELECT count(*) FROM memberships m
              WHERE m.tenant_id IN (SELECT id FROM owned)
                AND m.status = 'active'
            ),
            'pending_invitations', (
              SELECT count(*) FROM workspace_invitations i
              WHERE i.tenant_id IN (SELECT id FROM owned)
                AND i.status = 'pending'
                AND i.expires_at > now()
            ),
            'storage_bytes', (
              SELECT coalesce(sum(a.size_bytes), 0) FROM attachments a
              WHERE a.tenant_id IN (SELECT id FROM owned)
                AND a.deleted_at IS NULL
                AND a.status NOT IN ('failed', 'deleted')
            )
          );
        $$
        """
    )
