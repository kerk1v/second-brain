from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:3000"
    database_url: str = (
        "postgresql+asyncpg://secondbrain_app:secondbrain_app@127.0.0.1:5432/secondbrain"
    )
    database_migration_url: str | None = None

    auth_mode: Literal["clerk", "dev", "local"] = "dev"
    clerk_issuer: str | None = None
    clerk_jwks_url: str | None = None
    clerk_audience: str | None = None
    clerk_webhook_secret: str | None = None

    dev_session_secret: str = "dev-insecure-session-secret-change-me"
    dev_session_ttl_seconds: int = 8 * 3600
    dev_allow_signup: bool = True
    dev_seed: bool = False
    dev_demo_email: str = "demo@secondbrain.test"
    local_allow_signup: bool = True
    password_min_length: int = 10
    login_max_failed_attempts: int = 5
    login_lockout_seconds: int = 900
    email_token_verify_ttl_seconds: int = 86400
    email_token_reset_ttl_seconds: int = 3600
    invitation_ttl_seconds: int = 7 * 86400
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_from_name: str = "Second Brain"
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    smtp_timeout_seconds: float = 15.0

    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_api_base_url: str = "https://api.stripe.com"
    stripe_portal_return_url: str | None = None
    stripe_timeout_seconds: float = 20.0
    stripe_webhook_tolerance_seconds: int = 300

    s3_endpoint: str | None = None
    s3_signing_endpoint: str | None = None
    s3_region: str = "us-east-1"
    s3_bucket: str | None = None
    s3_path_style: bool = True
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_presign_ttl_seconds: int = 600
    attachment_max_bytes: int = 100 * 1024 * 1024
    tenant_storage_quota_bytes: int = 1024 * 1024 * 1024
    temporal_target: str | None = None
    temporal_namespace: str = "default"
    temporal_task_queue: str = "secondbrain"
    realtime_url: str | None = None
    realtime_secret: str | None = None
    realtime_ttl_seconds: int = 900

    ai_credential_encryption_key: str | None = None
    ai_credential_key_id: str = "v1"
    ai_credential_previous_keys: str | None = None
    ai_openai_base_url: str = "https://api.openai.com/v1"
    ai_anthropic_base_url: str = "https://api.anthropic.com"
    ai_deepseek_base_url: str = "https://api.deepseek.com"
    ai_google_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    ai_mistral_base_url: str = "https://api.mistral.ai/v1"
    ai_openrouter_base_url: str = "https://openrouter.ai/api/v1"
    ai_provider_timeout_seconds: float = 20.0
    assistant_service_token: str | None = None
    ai_assistant_context_notes: int = 8
    ai_assistant_context_chars: int = 1500
    ai_assistant_rate_per_minute: int = 20
    ai_assistant_stream_ttl_seconds: int = 120
    ai_assistant_max_output_tokens: int = 1200
    local_model_cache_dir: str | None = None

    meilisearch_url: str | None = None
    meilisearch_api_key: str | None = None
    meilisearch_search_key: str | None = None
    meilisearch_enabled: bool = True
    meilisearch_timeout_seconds: float = 3.0

    cors_origins: list[str] = []
    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = "second-brain-api"
    log_level: str = "INFO"

    @model_validator(mode="after")
    def _validate_auth(self) -> "Settings":
        if self.app_env == "production" and self.auth_mode == "dev":
            raise ValueError("AUTH_MODE=dev is not permitted when APP_ENV=production")
        if self.auth_mode == "clerk":
            missing = [
                name
                for name, value in (
                    ("CLERK_ISSUER", self.clerk_issuer),
                    ("CLERK_AUDIENCE", self.clerk_audience),
                    ("CLERK_WEBHOOK_SECRET", self.clerk_webhook_secret),
                )
                if not value
            ]
            if missing:
                raise ValueError("AUTH_MODE=clerk requires " + ", ".join(missing))
        if self.app_env == "production" and self.dev_session_secret.startswith("dev-"):
            raise ValueError("DEV_SESSION_SECRET must be set in production")
        return self

    @property
    def resolved_clerk_jwks_url(self) -> str:
        if self.clerk_jwks_url:
            return self.clerk_jwks_url
        if not self.clerk_issuer:
            raise ValueError("CLERK_ISSUER is required")
        return self.clerk_issuer.rstrip("/") + "/.well-known/jwks.json"

    @property
    def migration_database_url(self) -> str:
        return self.database_migration_url or self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
