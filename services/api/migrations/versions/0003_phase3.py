"""Phase 3: realtime snapshot idempotency table with forced RLS.

Revision ID: 0003_phase3
Revises: 0002_phase2
Create Date: 2026-12-18
"""

from __future__ import annotations

from alembic import op

revision = "0003_phase3"
down_revision = "0002_phase2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE realtime_snapshots (
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          snapshot_id text NOT NULL,
          document_id uuid NOT NULL,
          version integer NOT NULL,
          content_hash text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, snapshot_id),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX realtime_snapshots_document_idx "
        "ON realtime_snapshots (tenant_id, document_id)"
    )
    op.execute(
        """
        CREATE TABLE realtime_document_states (
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          document_id uuid NOT NULL,
          state bytea NOT NULL,
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, document_id),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    for table in ("realtime_snapshots", "realtime_document_states"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (
              tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
            )
            WITH CHECK (
              tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
            )
            """
        )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE
              ON realtime_snapshots, realtime_document_states
              TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS realtime_document_states")
    op.execute("DROP TABLE IF EXISTS realtime_snapshots")
