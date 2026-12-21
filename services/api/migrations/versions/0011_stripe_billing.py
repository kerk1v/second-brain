"""phase 6 billing: Stripe subscription fields on tenants and webhook events

Revision ID: 0011_stripe_billing
Revises: 0010_plan_catalog
Create Date: 2026-12-21
"""

from __future__ import annotations

from alembic import op

revision = "0011_stripe_billing"
down_revision = "0010_plan_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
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
        CREATE TABLE stripe_events (
          event_id text PRIMARY KEY,
          event_type text NOT NULL,
          processed_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON stripe_events TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS stripe_events")
    op.execute("DROP INDEX IF EXISTS tenants_stripe_subscription_idx")
    op.execute("DROP INDEX IF EXISTS tenants_stripe_customer_idx")
    op.execute(
        """
        ALTER TABLE tenants
          DROP COLUMN IF EXISTS current_period_end,
          DROP COLUMN IF EXISTS billing_interval,
          DROP COLUMN IF EXISTS stripe_subscription_id,
          DROP COLUMN IF EXISTS stripe_customer_id
        """
    )
