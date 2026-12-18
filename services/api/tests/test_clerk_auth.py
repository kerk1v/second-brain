from __future__ import annotations

import time
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import jwt
import pytest
from asgi_lifespan import LifespanManager
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth.clerk import ClerkVerifier
from app.config import Settings
from app.main import create_app
from tests.conftest import MIGRATION_URL, RUNTIME_URL
from tests.helpers import seed_membership, seed_tenant, seed_user

ISSUER = "https://clerk.example.test"
AUDIENCE = "second-brain-api"


class FakeJWKClient:
    def __init__(self, public_key) -> None:
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token: str):
        return SimpleNamespace(key=self.public_key)


def _keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_key, serialization.load_pem_public_key(public_key)


def _token(
    private_key, *, sub: str, issuer: str = ISSUER, audience: str = AUDIENCE, exp_delta: int = 600
) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": sub,
            "iss": issuer,
            "aud": audience,
            "iat": now,
            "exp": now + exp_delta,
        },
        private_key,
        algorithm="RS256",
    )


async def test_clerk_token_verifies_and_maps_user(admin_engine) -> None:
    private_key, public_key = _keys()
    user_id = await seed_user(admin_engine, "clerk@example.test", clerk_user_id="user_clerk_1")
    tenant_id = await seed_tenant(admin_engine, name="Clerk Workspace", slug="clerk-ws")
    await seed_membership(admin_engine, tenant_id, user_id, role="owner")

    settings = Settings(
        app_env="test",
        database_url=RUNTIME_URL,
        database_migration_url=MIGRATION_URL,
        auth_mode="clerk",
        clerk_issuer=ISSUER,
        clerk_audience=AUDIENCE,
        clerk_webhook_secret="whsec_test",
    )
    application = create_app(settings)
    application.state.clerk_verifier = ClerkVerifier(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_url=f"{ISSUER}/.well-known/jwks.json",
        jwk_client=FakeJWKClient(public_key),
    )
    async with LifespanManager(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            response = await client.get(
                "/v1/me",
                headers={"Authorization": f"Bearer {_token(private_key, sub='user_clerk_1')}"},
            )
            assert response.status_code == 200, response.text
            assert response.json()["workspaces"][0]["id"] == str(tenant_id)
            assert response.json()["user"]["email"] == "clerk@example.test"

            bad_aud_token = _token(private_key, sub="user_clerk_1", audience="other")
            bad_aud = await client.get(
                "/v1/me",
                headers={"Authorization": f"Bearer {bad_aud_token}"},
            )
            assert bad_aud.status_code == 401
            bad_iss = await client.get(
                "/v1/me",
                headers={
                    "Authorization": f"Bearer {_token(private_key, sub='user_clerk_1', issuer='https://evil.test')}"
                },
            )
            assert bad_iss.status_code == 401
            expired_token = _token(private_key, sub="user_clerk_1", exp_delta=-10)
            expired = await client.get(
                "/v1/me",
                headers={"Authorization": f"Bearer {expired_token}"},
            )
            assert expired.status_code == 401
            unknown = await client.get(
                "/v1/me",
                headers={"Authorization": f"Bearer {_token(private_key, sub='user_missing')}"},
            )
            assert unknown.status_code == 401


async def test_clerk_deleted_user_is_rejected(admin_engine) -> None:
    private_key, public_key = _keys()
    user_id = await seed_user(admin_engine, "gone@example.test", clerk_user_id="user_gone")
    async with admin_engine.begin() as conn:
        from app.models import users

        await conn.execute(
            users.update().where(users.c.id == user_id).values(deleted_at=datetime.now(UTC))
        )
    settings = Settings(
        app_env="test",
        database_url=RUNTIME_URL,
        database_migration_url=MIGRATION_URL,
        auth_mode="clerk",
        clerk_issuer=ISSUER,
        clerk_audience=AUDIENCE,
        clerk_webhook_secret="whsec_test",
    )
    application = create_app(settings)
    application.state.clerk_verifier = ClerkVerifier(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_url=f"{ISSUER}/.well-known/jwks.json",
        jwk_client=FakeJWKClient(public_key),
    )
    async with LifespanManager(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            response = await client.get(
                "/v1/me",
                headers={"Authorization": f"Bearer {_token(private_key, sub='user_gone')}"},
            )
            assert response.status_code == 401


def test_clerk_settings_derive_jwks_url() -> None:
    settings = Settings(
        app_env="test",
        auth_mode="clerk",
        clerk_issuer="https://clerk.example.test/",
        clerk_audience=AUDIENCE,
        clerk_webhook_secret="whsec_test",
    )
    assert settings.resolved_clerk_jwks_url == "https://clerk.example.test/.well-known/jwks.json"


@pytest.mark.parametrize("missing", ["clerk_issuer", "clerk_audience", "clerk_webhook_secret"])
def test_clerk_mode_requires_configuration(missing: str) -> None:
    kwargs = {
        "app_env": "test",
        "auth_mode": "clerk",
        "clerk_issuer": ISSUER,
        "clerk_audience": AUDIENCE,
        "clerk_webhook_secret": "whsec_test",
    }
    kwargs[missing] = None
    with pytest.raises(ValueError):
        Settings(**kwargs)
