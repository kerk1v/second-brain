from __future__ import annotations

import time
import uuid

import jwt

from app.config import Settings
from app.errors import ProblemException

DEV_ISSUER = "second-brain-dev"
API_AUDIENCE = "second-brain-api"


def create_dev_token(user_id: uuid.UUID, settings: Settings) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "iss": DEV_ISSUER,
        "aud": API_AUDIENCE,
        "iat": now,
        "exp": now + settings.dev_session_ttl_seconds,
        "scope": "dev-session",
    }
    return jwt.encode(payload, settings.dev_session_secret, algorithm="HS256")


def verify_dev_token(token: str, settings: Settings) -> uuid.UUID:
    try:
        payload = jwt.decode(
            token,
            settings.dev_session_secret,
            algorithms=["HS256"],
            audience=API_AUDIENCE,
            issuer=DEV_ISSUER,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise ProblemException(
            401,
            "unauthorized",
            "Invalid or expired session token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if payload.get("scope") != "dev-session":
        raise ProblemException(
            401,
            "unauthorized",
            "Invalid session token scope",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise ProblemException(
            401,
            "unauthorized",
            "Invalid session token subject",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
