from __future__ import annotations

import hashlib
import time
import uuid

import jwt

from app.config import Settings
from app.errors import ProblemException

SESSION_ISSUER = "second-brain-dev"
API_AUDIENCE = "second-brain-api"


def password_version(password_hash: str | None) -> str | None:
    """Short opaque fingerprint of the stored password hash.

    Session tokens carry this value; changing the password changes the hash
    and therefore the fingerprint, invalidating tokens issued before the
    change even when they share the same second-level timestamp.
    """
    if not password_hash:
        return None
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


def create_session_token(
    user_id: uuid.UUID, settings: Settings, password_hash: str | None = None
) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "iss": SESSION_ISSUER,
        "aud": API_AUDIENCE,
        "iat": now,
        "exp": now + settings.dev_session_ttl_seconds,
        "scope": "session",
    }
    version = password_version(password_hash)
    if version is not None:
        payload["pv"] = version
    return jwt.encode(payload, settings.dev_session_secret, algorithm="HS256")


def verify_session_token(
    token: str, settings: Settings
) -> tuple[uuid.UUID, int, str | None]:
    try:
        payload = jwt.decode(
            token,
            settings.dev_session_secret,
            algorithms=["HS256"],
            audience=API_AUDIENCE,
            issuer=SESSION_ISSUER,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise ProblemException(
            401,
            "unauthorized",
            "Invalid or expired session token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if payload.get("scope") != "session":
        raise ProblemException(
            401,
            "unauthorized",
            "Invalid session token scope",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = uuid.UUID(payload["sub"])
        issued_at = int(payload["iat"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProblemException(
            401,
            "unauthorized",
            "Invalid session token subject",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    version = payload.get("pv")
    return user_id, issued_at, str(version) if isinstance(version, str) else None
