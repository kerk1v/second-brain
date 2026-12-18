"""Initial schema: tenancy, RLS, documents and webhook idempotency.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-18
"""

from __future__ import annotations

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute(
        """
        CREATE TABLE tenants (
          id uuid PRIMARY KEY,
          slug text NOT NULL UNIQUE,
          name text NOT NULL,
          clerk_org_id text UNIQUE,
          settings jsonb NOT NULL DEFAULT '{}'::jsonb,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          deleted_at timestamptz
        )
        """
    )

    op.execute(
        """
        CREATE TABLE users (
          id uuid PRIMARY KEY,
          clerk_user_id text NOT NULL UNIQUE,
          email text NOT NULL,
          display_name text NOT NULL DEFAULT '',
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          deleted_at timestamptz
        )
        """
    )

    op.execute(
        """
        CREATE TABLE memberships (
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          role text NOT NULL CHECK (role IN ('owner', 'admin', 'member', 'viewer')),
          status text NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'disabled', 'removed')),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, user_id)
        )
        """
    )
    op.execute("CREATE INDEX memberships_user_idx ON memberships (user_id)")

    op.execute(
        """
        CREATE TABLE documents (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          title text NOT NULL DEFAULT '',
          content jsonb NOT NULL DEFAULT '{"schema_version": 1, "blocks": []}'::jsonb,
          plaintext text NOT NULL DEFAULT '',
          search_vector tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('simple', coalesce(title, '')), 'A') ||
            setweight(to_tsvector('simple', coalesce(plaintext, '')), 'B')
          ) STORED,
          language text NOT NULL DEFAULT 'simple',
          version integer NOT NULL DEFAULT 1,
          created_by uuid NOT NULL,
          updated_by uuid NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          deleted_at timestamptz,
          UNIQUE (tenant_id, id),
          CONSTRAINT documents_tenant_created_by_fk
            FOREIGN KEY (tenant_id, created_by) REFERENCES memberships (tenant_id, user_id),
          CONSTRAINT documents_tenant_updated_by_fk
            FOREIGN KEY (tenant_id, updated_by) REFERENCES memberships (tenant_id, user_id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX documents_tenant_updated_idx
          ON documents (tenant_id, updated_at DESC, id DESC)
          WHERE deleted_at IS NULL
        """
    )
    op.execute("CREATE INDEX documents_search_vector_idx ON documents USING gin (search_vector)")

    op.execute(
        """
        CREATE TABLE webhook_events (
          event_id text PRIMARY KEY,
          event_type text NOT NULL,
          processed_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    # Forced RLS on every tenant-owned table.
    op.execute("ALTER TABLE memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY memberships_tenant_or_self ON memberships
        USING (
          tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
          OR (
            nullif(current_setting('app.tenant_id', true), '') IS NULL
            AND user_id = nullif(current_setting('app.user_id', true), '')::uuid
          )
        )
        WITH CHECK (
          tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
        )
        """
    )

    op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE documents FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY documents_tenant_isolation ON documents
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
            GRANT USAGE ON SCHEMA public TO secondbrain_app;
            GRANT SELECT, INSERT, UPDATE, DELETE
              ON tenants, users, memberships, documents, webhook_events
              TO secondbrain_app;
            GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS webhook_events")
    op.execute("DROP TABLE IF EXISTS documents")
    op.execute("DROP TABLE IF EXISTS memberships")
    op.execute("DROP TABLE IF EXISTS users")
    op.execute("DROP TABLE IF EXISTS tenants")
