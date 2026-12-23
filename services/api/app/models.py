from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.types import UserDefinedType


class Vector(UserDefinedType):
    """pgvector vector(1536) column type without a runtime dependency."""

    cache_ok = True

    def __init__(self, dimensions: int = 1536) -> None:
        self.dimensions = dimensions

    def get_col_spec(self, **kw: object) -> str:
        return f"vector({self.dimensions})"

    def bind_processor(self, dialect):  # noqa: ANN001, ANN201
        def process(value):  # noqa: ANN001, ANN202
            if value is None or isinstance(value, str):
                return value
            return "[" + ",".join(f"{float(item):.8g}" for item in value) + "]"

        return process


metadata = MetaData()

tenants = Table(
    "tenants",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("slug", Text, nullable=False, unique=True),
    Column("name", Text, nullable=False),
    Column("settings", JSONB, nullable=False, server_default="{}"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
)

users = Table(
    "users",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("email", Text, nullable=False),
    Column("display_name", Text, nullable=False, server_default=""),
    Column("password_hash", Text, nullable=True),
    Column("email_verified_at", DateTime(timezone=True), nullable=True),
    Column("is_operator", Boolean, nullable=False, server_default="false"),
    Column("failed_login_attempts", Integer, nullable=False, server_default="0"),
    Column("locked_until", DateTime(timezone=True), nullable=True),
    Column("password_changed_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
)
Index("users_email_lower_unique_idx", func.lower(users.c.email), unique=True)

user_billing = Table(
    "user_billing",
    metadata,
    Column("user_id", UUID(as_uuid=True), primary_key=True),
    Column("plan", Text, nullable=False, server_default="free"),
    Column("subscription_status", Text, nullable=False, server_default="active"),
    Column("plan_source", Text, nullable=True),
    Column("billing_interval", Text, nullable=True),
    Column("stripe_customer_id", Text, nullable=True),
    Column("stripe_subscription_id", Text, nullable=True),
    Column("current_period_end", DateTime(timezone=True), nullable=True),
    Column("trial_ends_at", Text, nullable=True),
    Column("trial_used", Boolean, nullable=False, server_default="false"),
    Column("feature_overrides", JSONB, nullable=False, server_default="{}"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
)

email_tokens = Table(
    "email_tokens",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("purpose", Text, nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

workspace_invitations = Table(
    "workspace_invitations",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("email", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("invited_by", UUID(as_uuid=True), nullable=False),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("accepted_at", DateTime(timezone=True), nullable=True),
    Column("accepted_by", UUID(as_uuid=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "id", name="workspace_invitations_tenant_id_id_key"),
)

break_glass_grants = Table(
    "break_glass_grants",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("operator_user_id", UUID(as_uuid=True), nullable=False),
    Column("reason", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    Column("last_used_at", DateTime(timezone=True), nullable=True),
    ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    Index("break_glass_grants_user_idx", "user_id", "expires_at"),
)

support_tickets = Table(
    "support_tickets",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("subject", Text, nullable=False),
    Column("status", Text, nullable=False, server_default="open"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "id", name="support_tickets_tenant_id_id_key"),
)

support_messages = Table(
    "support_messages",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("ticket_id", UUID(as_uuid=True), nullable=False),
    Column("author_user_id", UUID(as_uuid=True), nullable=False),
    Column("author_role", Text, nullable=False),
    Column("body", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

stripe_events = Table(
    "stripe_events",
    metadata,
    Column("event_id", Text, primary_key=True),
    Column("event_type", Text, nullable=False),
    Column("processed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

plan_catalog = Table(
    "plan_catalog",
    metadata,
    Column("id", Text, primary_key=True),
    Column("label", Text, nullable=False),
    Column("description", Text, nullable=False, server_default=""),
    Column("max_members", Integer, nullable=False),
    Column("max_documents", Integer, nullable=False),
    Column("storage_bytes", BigInteger, nullable=False),
    Column("monthly_price_usd", Numeric(10, 2), nullable=False, server_default="0"),
    Column("yearly_price_usd", Numeric(10, 2), nullable=False, server_default="0"),
    Column("trial_days", Integer, nullable=False, server_default="0"),
    Column("is_active", Boolean, nullable=False, server_default="true"),
    Column("position", Integer, nullable=False, server_default="0"),
    Column("access_policy", Text, nullable=False, server_default="public"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

plan_grants = Table(
    "plan_grants",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("plan_id", Text, nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("granted_by", UUID(as_uuid=True), nullable=False),
    Column("reason", Text, nullable=False, server_default=""),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    Column("expires_at", DateTime(timezone=True), nullable=True),
    ForeignKeyConstraint(["plan_id"], ["plan_catalog.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["granted_by"], ["users.id"], ondelete="CASCADE"),
    Index(
        "plan_grants_active_unique",
        "plan_id",
        "user_id",
        unique=True,
        postgresql_where=text("revoked_at IS NULL"),
    ),
)

audit_events = Table(
    "audit_events",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=True),
    Column("actor_user_id", UUID(as_uuid=True), nullable=True),
    Column("action", Text, nullable=False),
    Column("target_type", Text, nullable=False),
    Column("target_id", Text, nullable=True),
    Column("metadata", JSONB, nullable=False, server_default="{}"),
    Column("ip_hash", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

memberships = Table(
    "memberships",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("role", Text, nullable=False),
    Column("status", Text, nullable=False, server_default="active"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    UniqueConstraint("tenant_id", "user_id", name="memberships_pkey"),
)

documents = Table(
    "documents",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("title", Text, nullable=False, server_default=""),
    Column("space_id", UUID(as_uuid=True), nullable=True),
    Column("inbox", Boolean, nullable=False, server_default="true"),
    Column("content", JSONB, nullable=False),
    Column("plaintext", Text, nullable=False, server_default=""),
    Column("language", Text, nullable=False, server_default="simple"),
    Column("archived_at", DateTime(timezone=True), nullable=True),
    Column("summary", Text, nullable=True),
    Column("source_url", Text, nullable=True),
    Column("content_hash", Text, nullable=False, server_default=""),
    Column("version", Integer, nullable=False, server_default="1"),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("updated_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("tenant_id", "id", name="documents_tenant_id_id_key"),
)

webhook_events = Table(
    "webhook_events",
    metadata,
    Column("event_id", Text, primary_key=True),
    Column("event_type", Text, nullable=False),
    Column("processed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

spaces = Table(
    "spaces",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("name", Text, nullable=False),
    Column("icon", Text, nullable=True),
    Column("position", Integer, nullable=False, server_default="0"),
    Column("kind", Text, nullable=False, server_default="resource"),
    Column("outcome", Text, nullable=True),
    Column("status", Text, nullable=False, server_default="active"),
    Column("due_date", Date, nullable=True),
    Column("archived_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("tenant_id", "id", name="spaces_tenant_id_id_key"),
)

document_share_links = Table(
    "document_share_links",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("token_hash", Text, nullable=False),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("expires_at", DateTime(timezone=True), nullable=True),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("tenant_id", "id", name="document_share_links_tenant_id_id_key"),
    ForeignKeyConstraint(
        ["tenant_id", "document_id"],
        ["documents.tenant_id", "documents.id"],
        ondelete="CASCADE",
        name="document_share_links_document_fk",
    ),
)

tags = Table(
    "tags",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("name", Text, nullable=False),
    Column("color", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "id", name="tags_tenant_id_id_key"),
)

document_tags = Table(
    "document_tags",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("tag_id", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "document_id", "tag_id", name="document_tags_pkey"),
)

tag_embeddings = Table(
    "tag_embeddings",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), primary_key=True),
    Column("tag_id", UUID(as_uuid=True), primary_key=True),
    Column("model", Text, primary_key=True),
    Column("dimensions", Integer, nullable=False, server_default="384"),
    Column("embedding", Vector(384), nullable=False),
    Column("source_hash", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(
        ["tenant_id", "tag_id"],
        ["tags.tenant_id", "tags.id"],
        ondelete="CASCADE",
        name="tag_embeddings_tag_fk",
    ),
)

document_links = Table(
    "document_links",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("source_document_id", UUID(as_uuid=True), nullable=False),
    Column("target_document_id", UUID(as_uuid=True), nullable=True),
    Column("target_title", Text, nullable=False),
    Column("link_type", Text, nullable=False, server_default="wiki"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

document_versions = Table(
    "document_versions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("version", Integer, nullable=False),
    Column("title", Text, nullable=False, server_default=""),
    Column("content", JSONB, nullable=False),
    Column("plaintext", Text, nullable=False, server_default=""),
    Column("content_hash", Text, nullable=False),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("source", Text, nullable=False, server_default="autosave"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "document_id", "version", name="document_versions_version_key"),
)

pins = Table(
    "pins",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("position", Integer, nullable=False, server_default="0"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

attachments = Table(
    "attachments",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=True),
    Column("s3_key", Text, nullable=False),
    Column("preview_key", Text, nullable=True),
    Column("filename", Text, nullable=False),
    Column("content_type", Text, nullable=False),
    Column("size_bytes", Integer, nullable=False),
    Column("sha256", Text, nullable=True),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("summary", Text, nullable=True),
    Column("summary_status", Text, nullable=False, server_default="none"),
    Column("summary_provider", Text, nullable=True),
    Column("summary_model", Text, nullable=True),
    Column("summary_generated_at", DateTime(timezone=True), nullable=True),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("tenant_id", "id", name="attachments_tenant_id_id_key"),
)

attachment_summary_sessions = Table(
    "attachment_summary_sessions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("attachment_id", UUID(as_uuid=True), nullable=False),
    Column("provider", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=True),
    Column("provider_config_id", UUID(as_uuid=True), nullable=True),
    Column("credential_scope", Text, nullable=False),
    Column("prompt", JSONB, nullable=False, server_default="[]"),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("consumed_at", DateTime(timezone=True), nullable=True),
    Column("completed_at", DateTime(timezone=True), nullable=True),
    Column("usage_id", UUID(as_uuid=True), nullable=True),
    UniqueConstraint("tenant_id", "id", name="attachment_summary_sessions_tenant_id_id_key"),
)

user_workspace_preferences = Table(
    "user_workspace_preferences",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("settings", JSONB, nullable=False, server_default="{}"),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

reminders = Table(
    "reminders",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=True),
    Column("message", Text, nullable=False, server_default=""),
    Column("remind_at", DateTime(timezone=True), nullable=False),
    Column("timezone", Text, nullable=False, server_default="UTC"),
    Column("status", Text, nullable=False, server_default="scheduled"),
    Column("workflow_id", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("delivered_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("tenant_id", "id", name="reminders_tenant_id_id_key"),
)

notifications = Table(
    "notifications",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("reminder_id", UUID(as_uuid=True), nullable=True),
    Column("title", Text, nullable=False),
    Column("body", Text, nullable=False, server_default=""),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("read_at", DateTime(timezone=True), nullable=True),
)

outbox_events = Table(
    "outbox_events",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("event_type", Text, nullable=False),
    Column("aggregate_type", Text, nullable=False),
    Column("aggregate_id", UUID(as_uuid=True), nullable=False),
    Column("payload", JSONB, nullable=False, server_default="{}"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("published_at", DateTime(timezone=True), nullable=True),
    Column("attempts", Integer, nullable=False, server_default="0"),
)

realtime_snapshots = Table(
    "realtime_snapshots",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("snapshot_id", Text, nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("version", Integer, nullable=False),
    Column("content_hash", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "snapshot_id", name="realtime_snapshots_pkey"),
)

realtime_document_states = Table(
    "realtime_document_states",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("state", LargeBinary, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "document_id", name="realtime_document_states_pkey"),
)

ai_provider_configs = Table(
    "ai_provider_configs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("scope", Text, nullable=False),
    Column("owner_user_id", UUID(as_uuid=True), nullable=True),
    Column("provider", Text, nullable=False),
    Column("label", Text, nullable=False, server_default=""),
    Column("encrypted_credentials", LargeBinary, nullable=False),
    Column("credential_hint", Text, nullable=False, server_default=""),
    Column("config", JSONB, nullable=False, server_default="{}"),
    Column("status", Text, nullable=False, server_default="active"),
    Column("last_verified_at", DateTime(timezone=True), nullable=True),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
)

ai_workspace_settings = Table(
    "ai_workspace_settings",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), primary_key=True),
    Column("semantic_enabled", Boolean, nullable=False, server_default="false"),
    Column("embedding_provider", Text, nullable=True),
    Column("embedding_model", Text, nullable=True),
    Column("embedding_dimensions", Integer, nullable=False, server_default="1536"),
    Column("embedding_generation", Text, nullable=False, server_default="gen-default"),
    Column("rerank_enabled", Boolean, nullable=False, server_default="false"),
    Column("rerank_provider", Text, nullable=True),
    Column("rerank_model", Text, nullable=True),
    Column("monthly_budget_usd", Numeric(12, 4), nullable=True),
    Column("soft_warning_percent", Integer, nullable=False, server_default="80"),
    Column("allow_personal_credentials", Boolean, nullable=False, server_default="true"),
    Column("assistant_enabled", Boolean, nullable=False, server_default="false"),
    Column("default_provider", Text, nullable=True),
    Column("default_model", Text, nullable=True),
    Column("default_reasoning_effort", Text, nullable=True),
    Column("reembed_status", Text, nullable=True),
    Column("reembed_target_provider", Text, nullable=True),
    Column("reembed_target_model", Text, nullable=True),
    Column("reembed_target_generation", Text, nullable=True),
    Column("reembed_started_at", DateTime(timezone=True), nullable=True),
    Column("updated_by", UUID(as_uuid=True), nullable=True),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

ai_user_settings = Table(
    "ai_user_settings",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("monthly_budget_usd", Numeric(12, 4), nullable=True),
    Column("default_provider", Text, nullable=True),
    Column("default_model", Text, nullable=True),
    Column("default_reasoning_effort", Text, nullable=True),
    Column("assistant_opt_out", Boolean, nullable=False, server_default="false"),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "user_id", name="ai_user_settings_pkey"),
)

ai_usage = Table(
    "ai_usage",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=True),
    Column("provider_config_id", UUID(as_uuid=True), nullable=True),
    Column("credential_scope", Text, nullable=True),
    Column("feature", Text, nullable=False),
    Column("provider", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=True),
    Column("input_tokens", Integer, nullable=False, server_default="0"),
    Column("output_tokens", Integer, nullable=False, server_default="0"),
    Column("cached_input_tokens", Integer, nullable=False, server_default="0"),
    Column("reasoning_tokens", Integer, nullable=False, server_default="0"),
    Column("total_tokens", Integer, nullable=False, server_default="0"),
    Column("request_units", Integer, nullable=False, server_default="1"),
    Column("usage_is_estimated", Boolean, nullable=False, server_default="false"),
    Column("price_version", Text, nullable=False, server_default=""),
    Column("input_price_per_million", Numeric(18, 9), nullable=False, server_default="0"),
    Column("output_price_per_million", Numeric(18, 9), nullable=False, server_default="0"),
    Column("cached_input_price_per_million", Numeric(18, 9), nullable=False, server_default="0"),
    Column("reasoning_price_per_million", Numeric(18, 9), nullable=False, server_default="0"),
    Column("request_price_usd", Numeric(18, 9), nullable=False, server_default="0"),
    Column("currency", Text, nullable=False, server_default="USD"),
    Column("estimated_cost", Numeric(18, 9), nullable=False, server_default="0"),
    Column("latency_ms", Integer, nullable=True),
    Column("status", Text, nullable=False, server_default="ok"),
    Column("request_id", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

ai_threads = Table(
    "ai_threads",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("title", Text, nullable=False, server_default=""),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("tenant_id", "id", name="ai_threads_tenant_id_id_key"),
)

ai_messages = Table(
    "ai_messages",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("thread_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("role", Text, nullable=False),
    Column("mode", Text, nullable=False),
    Column("content", Text, nullable=False, server_default=""),
    Column("citations", JSONB, nullable=False, server_default="[]"),
    Column("provider", Text, nullable=True),
    Column("model", Text, nullable=True),
    Column("reasoning_effort", Text, nullable=True),
    Column("usage_id", UUID(as_uuid=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

ai_pending_actions = Table(
    "ai_pending_actions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("thread_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("action_type", Text, nullable=False),
    Column("target_document_id", UUID(as_uuid=True), nullable=True),
    Column("payload", JSONB, nullable=False, server_default="{}"),
    Column("preview", JSONB, nullable=False, server_default="{}"),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("result_document_id", UUID(as_uuid=True), nullable=True),
    Column("error", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("resolved_at", DateTime(timezone=True), nullable=True),
)

ai_stream_sessions = Table(
    "ai_stream_sessions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("thread_id", UUID(as_uuid=True), nullable=False),
    Column("user_message_id", UUID(as_uuid=True), nullable=False),
    Column("provider", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=True),
    Column("provider_config_id", UUID(as_uuid=True), nullable=True),
    Column("credential_scope", Text, nullable=False),
    Column("mode", Text, nullable=False),
    Column("citations", JSONB, nullable=False, server_default="[]"),
    Column("prompt", JSONB, nullable=False, server_default="[]"),
    Column("target_document_id", UUID(as_uuid=True), nullable=True),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("consumed_at", DateTime(timezone=True), nullable=True),
    Column("completed_at", DateTime(timezone=True), nullable=True),
    Column("assistant_message_id", UUID(as_uuid=True), nullable=True),
)

document_chunks = Table(
    "document_chunks",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("generation", Text, nullable=False, server_default="gen-default"),
    Column("chunk_index", Integer, nullable=False),
    Column("text", Text, nullable=False),
    Column("token_count", Integer, nullable=False),
    Column("content_hash", Text, nullable=False),
    Column("embedding", Vector(1536), nullable=True),
    Column("embedding_provider", Text, nullable=True),
    Column("embedding_model", Text, nullable=True),
    Column("embedding_dimensions", Integer, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint(
        "tenant_id", "document_id", "generation", "chunk_index", name="document_chunks_unique_chunk"
    ),
)

search_sync_state = Table(
    "search_sync_state",
    metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("target", Text, nullable=False),
    Column("indexed_version", Integer, nullable=False, server_default="0"),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("last_error", Text, nullable=True),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "document_id", "target", name="search_sync_state_pkey"),
)
