from __future__ import annotations

from app.config import Settings
from tests.conftest import MIGRATION_URL, RUNTIME_URL


def test_app_starts_without_otlp_endpoint(client) -> None:
    assert client is not None


def test_otel_settings_are_optional() -> None:
    settings = Settings(
        app_env="test",
        database_url=RUNTIME_URL,
        database_migration_url=MIGRATION_URL,
        auth_mode="dev",
        otel_exporter_otlp_endpoint=None,
    )
    assert settings.otel_service_name == "second-brain-api"
    assert settings.otel_exporter_otlp_endpoint is None


async def test_openapi_schema_exposes_document_routes(client) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "/healthz" in schema["paths"]
    assert "/v1/me" in schema["paths"]
    assert "/v1/workspaces/{tenant_id}/documents" in schema["paths"]
    assert "/v1/webhooks/clerk" in schema["paths"]
