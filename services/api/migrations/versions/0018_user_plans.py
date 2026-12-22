"""user-owned plans across all owned workspaces (ADR 0053)

Revision ID: 0018_user_plans
Revises: 0017_plan_access
Create Date: 2026-12-22
"""

from __future__ import annotations

from alembic import op

revision = "0018_user_plans"
down_revision = "0017_plan_access"
branch_labels = None
depends_on = None

FUNCTIONS = (
    "workspace_owner_id",
    "user_owned_workspace_ids",
    "user_owned_usage",
)


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_billing (
          user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          plan text NOT NULL DEFAULT 'free',
          subscription_status text NOT NULL DEFAULT 'active',
          plan_source text,
          billing_interval text,
          stripe_customer_id text,
          stripe_subscription_id text,
          current_period_end timestamptz,
          trial_ends_at text,
          trial_used boolean NOT NULL DEFAULT false,
          feature_overrides jsonb NOT NULL DEFAULT '{}'::jsonb,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS user_billing_stripe_customer_idx "
        "ON user_billing (stripe_customer_id) WHERE stripe_customer_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS user_billing_stripe_subscription_idx "
        "ON user_billing (stripe_subscription_id) WHERE stripe_subscription_id IS NOT NULL"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION workspace_owner_id(p_tenant_id uuid)
        RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
        AS $$
          SELECT m.user_id
          FROM memberships m
          JOIN users u ON u.id = m.user_id
          WHERE m.tenant_id = p_tenant_id
            AND m.role = 'owner'
            AND m.status = 'active'
            AND u.deleted_at IS NULL
          ORDER BY m.created_at, m.user_id
          LIMIT 1;
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION user_owned_workspace_ids(p_user_id uuid)
        RETURNS SETOF uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
        AS $$
          SELECT t.id
          FROM tenants t
          WHERE t.deleted_at IS NULL
            AND workspace_owner_id(t.id) = p_user_id;
        $$
        """
    )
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
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON user_billing TO secondbrain_app;
            GRANT EXECUTE ON FUNCTION workspace_owner_id(uuid) TO secondbrain_app;
            GRANT EXECUTE ON FUNCTION user_owned_workspace_ids(uuid) TO secondbrain_app;
            GRANT EXECUTE ON FUNCTION user_owned_usage(uuid) TO secondbrain_app;
          END IF;
          REVOKE ALL ON FUNCTION workspace_owner_id(uuid) FROM PUBLIC;
          REVOKE ALL ON FUNCTION user_owned_workspace_ids(uuid) FROM PUBLIC;
          REVOKE ALL ON FUNCTION user_owned_usage(uuid) FROM PUBLIC;
        END $$;
        """
    )
    # Migrate each user's plan from the best plan among workspaces they own.
    op.execute(
        """
        DO $$
        DECLARE rec record;
        BEGIN
          FOR rec IN
            SELECT DISTINCT ON (x.owner_id)
              x.owner_id,
              x.settings,
              x.stripe_customer_id,
              x.stripe_subscription_id,
              x.billing_interval,
              x.current_period_end
            FROM (
              SELECT t.id,
                     t.settings,
                     t.stripe_customer_id,
                     t.stripe_subscription_id,
                     t.billing_interval,
                     t.current_period_end,
                     t.created_at,
                     workspace_owner_id(t.id) AS owner_id
              FROM tenants t
              WHERE t.deleted_at IS NULL
            ) x
            LEFT JOIN plan_catalog pc
              ON pc.id = coalesce(x.settings->>'plan', 'free')
            WHERE x.owner_id IS NOT NULL
            ORDER BY x.owner_id,
                     coalesce(pc.monthly_price_usd * 12 + pc.yearly_price_usd, -1) DESC,
                     x.created_at
          LOOP
            INSERT INTO user_billing (
              user_id, plan, subscription_status, plan_source, billing_interval,
              stripe_customer_id, stripe_subscription_id, current_period_end,
              trial_ends_at, trial_used, feature_overrides
            )
            VALUES (
              rec.owner_id,
              CASE
                WHEN EXISTS (
                  SELECT 1 FROM plan_catalog pc
                  WHERE pc.id = coalesce(rec.settings->>'plan', 'free')
                ) THEN coalesce(rec.settings->>'plan', 'free')
                ELSE 'free'
              END,
              coalesce(rec.settings->>'subscription_status', 'active'),
              rec.settings->>'plan_source',
              rec.billing_interval,
              rec.stripe_customer_id,
              rec.stripe_subscription_id,
              rec.current_period_end,
              rec.settings->>'trial_ends_at',
              coalesce((rec.settings->>'trial_used')::boolean, false),
              CASE
                WHEN jsonb_typeof(rec.settings->'feature_overrides') = 'object'
                  THEN rec.settings->'feature_overrides'
                ELSE '{}'::jsonb
              END
            )
            ON CONFLICT (user_id) DO NOTHING;
          END LOOP;
        END $$;
        """
    )
    op.execute(
        "INSERT INTO user_billing (user_id, plan) SELECT id, 'free' FROM users "
        "ON CONFLICT (user_id) DO NOTHING"
    )
    # Workspace rows no longer carry billing settings.
    op.execute(
        """
        UPDATE tenants
        SET settings = coalesce(settings, '{}'::jsonb)
          - 'plan'
          - 'plan_source'
          - 'subscription_status'
          - 'trial_ends_at'
          - 'trial_used'
          - 'feature_overrides'
          - 'storage_quota_bytes'
        """
    )
    op.execute(
        """
        ALTER TABLE tenants
          DROP COLUMN IF EXISTS stripe_customer_id,
          DROP COLUMN IF EXISTS stripe_subscription_id,
          DROP COLUMN IF EXISTS billing_interval,
          DROP COLUMN IF EXISTS current_period_end
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE tenants
          ADD COLUMN IF NOT EXISTS stripe_customer_id text,
          ADD COLUMN IF NOT EXISTS stripe_subscription_id text,
          ADD COLUMN IF NOT EXISTS billing_interval text,
          ADD COLUMN IF NOT EXISTS current_period_end timestamptz
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS tenants_stripe_customer_idx "
        "ON tenants (stripe_customer_id) WHERE stripe_customer_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS tenants_stripe_subscription_idx "
        "ON tenants (stripe_subscription_id) WHERE stripe_subscription_id IS NOT NULL"
    )
    op.execute(
        """
        DO $$
        DECLARE rec record;
        BEGIN
          FOR rec IN
            SELECT t.id, b.*
            FROM tenants t
            JOIN user_billing b ON b.user_id = workspace_owner_id(t.id)
          LOOP
            UPDATE tenants
            SET stripe_customer_id = rec.stripe_customer_id,
                stripe_subscription_id = rec.stripe_subscription_id,
                billing_interval = rec.billing_interval,
                current_period_end = rec.current_period_end,
                settings = coalesce(settings, '{}'::jsonb) || jsonb_build_object(
                  'plan', rec.plan,
                  'subscription_status', rec.subscription_status,
                  'plan_source', rec.plan_source,
                  'trial_ends_at', rec.trial_ends_at,
                  'trial_used', rec.trial_used,
                  'feature_overrides', rec.feature_overrides
                )
            WHERE id = rec.id;
          END LOOP;
        END $$;
        """
    )
    op.execute("DROP FUNCTION IF EXISTS user_owned_usage(uuid)")
    op.execute("DROP FUNCTION IF EXISTS user_owned_workspace_ids(uuid)")
    op.execute("DROP FUNCTION IF EXISTS workspace_owner_id(uuid)")
    op.execute("DROP TABLE IF EXISTS user_billing")
