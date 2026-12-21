"""phase 6 launch polish: break-glass grants and support tickets

Revision ID: 0012_phase6_support
Revises: 0011_stripe_billing
Create Date: 2026-12-21
"""

from __future__ import annotations

from alembic import op

revision = "0012_phase6_support"
down_revision = "0011_stripe_billing"
branch_labels = None
depends_on = None

TENANT_TABLES = ("break_glass_grants", "support_tickets", "support_messages")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE break_glass_grants (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          operator_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          reason text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL,
          revoked_at timestamptz,
          last_used_at timestamptz,
          CONSTRAINT break_glass_grants_tenant_id_id_key UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        "CREATE INDEX break_glass_grants_tenant_idx "
        "ON break_glass_grants (tenant_id, expires_at DESC)"
    )

    op.execute(
        """
        CREATE TABLE support_tickets (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          subject text NOT NULL,
          status text NOT NULL DEFAULT 'open'
            CHECK (status IN ('open', 'answered', 'closed')),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT support_tickets_tenant_id_id_key UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        "CREATE INDEX support_tickets_tenant_user_idx "
        "ON support_tickets (tenant_id, user_id, updated_at DESC)"
    )

    op.execute(
        """
        CREATE TABLE support_messages (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          ticket_id uuid NOT NULL,
          author_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          author_role text NOT NULL CHECK (author_role IN ('user', 'support')),
          body text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          FOREIGN KEY (tenant_id, ticket_id) REFERENCES support_tickets (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX support_messages_ticket_idx "
        "ON support_messages (tenant_id, ticket_id, created_at)"
    )

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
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
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE
              ON break_glass_grants, support_tickets, support_messages
              TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS support_messages")
    op.execute("DROP TABLE IF EXISTS support_tickets")
    op.execute("DROP TABLE IF EXISTS break_glass_grants")
