from __future__ import annotations

from typing import Any, Protocol

import jwt
from jwt import PyJWKClient

from app.errors import ProblemException


class JWKClientLike(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> Any: ...


class ClerkVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str,
        jwk_client: JWKClientLike | None = None,
    ) -> None:
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.jwks_url = jwks_url
        self._jwk_client: JWKClientLike = jwk_client or PyJWKClient(
            jwks_url, cache_keys=True, lifespan=300
        )

    def verify(self, token: str) -> str:
        try:
            signing_key = self._jwk_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iss", "sub", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise ProblemException(
                401,
                "unauthorized",
                "Invalid or expired session token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject:
            raise ProblemException(
                401,
                "unauthorized",
                "Session token has no subject",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return subject
