"""phase 6 billing: operator-managed plan catalog with monthly/yearly pricing

Revision ID: 0010_plan_catalog
Revises: 0009_phase6_accounts
Create Date: 2026-12-21
"""

from __future__ import annotations

from alembic import op

revision = "0010_plan_catalog"
down_revision = "0009_phase6_accounts"
branch_labels = None
depends_on = None

DEFAULT_PLANS = (
    (
        "free",
        "Free",
        "Small personal workspace with local features only.",
        1,
        500,
        100 * 1024 * 1024,
        0,
        0,
        0,
        0,
    ),
    (
        "pro",
        "Pro",
        "For individuals who want more room.",
        1,
        10_000,
        5 * 1024 * 1024 * 1024,
        8,
        80,
        14,
        1,
    ),
    (
        "team",
        "Team",
        "Shared workspace with members and larger limits.",
        25,
        50_000,
        50 * 1024 * 1024 * 1024,
        20,
        200,
        14,
        2,
    ),
)


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE plan_catalog (
          id text PRIMARY KEY,
          label text NOT NULL,
          description text NOT NULL DEFAULT '',
          max_members integer NOT NULL CHECK (max_members >= 0),
          max_documents integer NOT NULL CHECK (max_documents >= 0),
          storage_bytes bigint NOT NULL CHECK (storage_bytes >= 0),
          monthly_price_usd numeric(10, 2) NOT NULL DEFAULT 0 CHECK (monthly_price_usd >= 0),
          yearly_price_usd numeric(10, 2) NOT NULL DEFAULT 0 CHECK (yearly_price_usd >= 0),
          trial_days integer NOT NULL DEFAULT 0 CHECK (trial_days >= 0),
          is_active boolean NOT NULL DEFAULT true,
          position integer NOT NULL DEFAULT 0,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    for (
        plan_id,
        label,
        description,
        max_members,
        max_documents,
        storage_bytes,
        monthly,
        yearly,
        trial_days,
        position,
    ) in DEFAULT_PLANS:
        op.execute(
            f"""
            INSERT INTO plan_catalog
              (id, label, description, max_members, max_documents, storage_bytes,
               monthly_price_usd, yearly_price_usd, trial_days, is_active, position)
            VALUES
              ('{plan_id}', '{label}', '{description}', {max_members}, {max_documents},
               {storage_bytes}, {monthly}, {yearly}, {trial_days}, true, {position})
            ON CONFLICT (id) DO NOTHING
            """
        )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON plan_catalog TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS plan_catalog")
