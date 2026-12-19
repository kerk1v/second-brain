"""phase 4: BYO AI providers, usage ledger, chunks/embeddings, search projection

Revision ID: 0004_phase4
Revises: 0003_phase3
Create Date: 2026-12-19
"""

from __future__ import annotations

from alembic import op

revision = "0004_phase4"
down_revision = "0003_phase3"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "ai_provider_configs",
    "ai_workspace_settings",
    "ai_user_settings",
    "ai_usage",
    "document_chunks",
    "search_sync_state",
)


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE ai_provider_configs (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          scope text NOT NULL CHECK (scope IN ('tenant', 'user')),
          owner_user_id uuid REFERENCES users(id) ON DELETE CASCADE,
          provider text NOT NULL,
          label text NOT NULL DEFAULT '',
          encrypted_credentials bytea NOT NULL,
          credential_hint text NOT NULL DEFAULT '',
          config jsonb NOT NULL DEFAULT '{}'::jsonb,
          status text NOT NULL DEFAULT 'active',
          last_verified_at timestamptz,
          created_by uuid NOT NULL REFERENCES users(id),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          deleted_at timestamptz,
          CONSTRAINT ai_provider_configs_scope_owner_check CHECK (
            (scope = 'tenant' AND owner_user_id IS NULL)
            OR (scope = 'user' AND owner_user_id IS NOT NULL)
          )
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX ai_provider_configs_tenant_provider_key "
        "ON ai_provider_configs (tenant_id, provider) "
        "WHERE scope = 'tenant' AND deleted_at IS NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX ai_provider_configs_user_provider_key "
        "ON ai_provider_configs (tenant_id, owner_user_id, provider) "
        "WHERE scope = 'user' AND deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX ai_provider_configs_tenant_idx ON ai_provider_configs (tenant_id)"
    )

    op.execute(
        """
        CREATE TABLE ai_workspace_settings (
          tenant_id uuid PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
          semantic_enabled boolean NOT NULL DEFAULT false,
          embedding_provider text,
          embedding_model text,
          embedding_dimensions integer NOT NULL DEFAULT 1536,
          embedding_generation text NOT NULL DEFAULT 'gen-default',
          rerank_enabled boolean NOT NULL DEFAULT false,
          rerank_provider text,
          rerank_model text,
          monthly_budget_usd numeric(12, 4),
          soft_warning_percent integer NOT NULL DEFAULT 80
            CHECK (soft_warning_percent BETWEEN 1 AND 100),
          allow_personal_credentials boolean NOT NULL DEFAULT true,
          reembed_status text,
          reembed_target_provider text,
          reembed_target_model text,
          reembed_target_generation text,
          reembed_started_at timestamptz,
          updated_by uuid REFERENCES users(id),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT ai_workspace_settings_budget_check CHECK (
            monthly_budget_usd IS NULL OR monthly_budget_usd >= 0
          )
        )
        """
    )

    op.execute(
        """
        CREATE TABLE ai_user_settings (
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          monthly_budget_usd numeric(12, 4),
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, user_id),
          CONSTRAINT ai_user_settings_budget_check CHECK (
            monthly_budget_usd IS NULL OR monthly_budget_usd >= 0
          )
        )
        """
    )

    op.execute(
        """
        CREATE TABLE ai_usage (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          user_id uuid REFERENCES users(id) ON DELETE SET NULL,
          provider_config_id uuid REFERENCES ai_provider_configs(id) ON DELETE SET NULL,
          credential_scope text,
          feature text NOT NULL,
          provider text NOT NULL,
          model text NOT NULL,
          reasoning_effort text,
          input_tokens integer NOT NULL DEFAULT 0,
          output_tokens integer NOT NULL DEFAULT 0,
          cached_input_tokens integer NOT NULL DEFAULT 0,
          reasoning_tokens integer NOT NULL DEFAULT 0,
          total_tokens integer NOT NULL DEFAULT 0,
          request_units integer NOT NULL DEFAULT 1,
          usage_is_estimated boolean NOT NULL DEFAULT false,
          price_version text NOT NULL DEFAULT '',
          input_price_per_million numeric(18, 9) NOT NULL DEFAULT 0,
          output_price_per_million numeric(18, 9) NOT NULL DEFAULT 0,
          cached_input_price_per_million numeric(18, 9) NOT NULL DEFAULT 0,
          reasoning_price_per_million numeric(18, 9) NOT NULL DEFAULT 0,
          request_price_usd numeric(18, 9) NOT NULL DEFAULT 0,
          currency text NOT NULL DEFAULT 'USD',
          estimated_cost numeric(18, 9) NOT NULL DEFAULT 0,
          latency_ms integer,
          status text NOT NULL DEFAULT 'ok',
          request_id text,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ai_usage_tenant_created_idx ON ai_usage (tenant_id, created_at)"
    )
    op.execute(
        "CREATE INDEX ai_usage_tenant_user_created_idx "
        "ON ai_usage (tenant_id, user_id, created_at)"
    )

    op.execute(
        """
        CREATE TABLE document_chunks (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          document_id uuid NOT NULL,
          generation text NOT NULL DEFAULT 'gen-default',
          chunk_index integer NOT NULL,
          text text NOT NULL,
          token_count integer NOT NULL,
          content_hash text NOT NULL,
          embedding vector(1536),
          embedding_provider text,
          embedding_model text,
          embedding_dimensions integer,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE,
          CONSTRAINT document_chunks_unique_chunk
            UNIQUE (tenant_id, document_id, generation, chunk_index)
        )
        """
    )
    op.execute(
        "CREATE INDEX document_chunks_lookup_idx "
        "ON document_chunks (tenant_id, generation, embedding_model)"
    )
    op.execute(
        "CREATE INDEX document_chunks_embedding_idx "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )

    op.execute(
        """
        CREATE TABLE search_sync_state (
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          document_id uuid NOT NULL,
          target text NOT NULL,
          indexed_version integer NOT NULL DEFAULT 0,
          status text NOT NULL DEFAULT 'pending',
          last_error text,
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, document_id, target),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )

    for table in TENANT_TABLES:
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
              ON ai_provider_configs, ai_workspace_settings, ai_user_settings,
                 ai_usage, document_chunks, search_sync_state
              TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS search_sync_state")
    op.execute("DROP TABLE IF EXISTS document_chunks")
    op.execute("DROP TABLE IF EXISTS ai_usage")
    op.execute("DROP TABLE IF EXISTS ai_user_settings")
    op.execute("DROP TABLE IF EXISTS ai_workspace_settings")
    op.execute("DROP TABLE IF EXISTS ai_provider_configs")
