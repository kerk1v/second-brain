from __future__ import annotations

import hashlib
import time
import uuid

import jwt

from app.auth.principal import Principal
from app.config import Settings
from app.errors import ProblemException

REALTIME_ISSUER = "second-brain-api"
REALTIME_AUDIENCE = "second-brain-realtime"

USER_COLORS = [
    "#1d4ed8",
    "#b91c1c",
    "#047857",
    "#7c3aed",
    "#b45309",
    "#0e7490",
    "#be185d",
    "#4d7c0f",
]


def room_name(tenant_id: uuid.UUID, document_id: uuid.UUID) -> str:
    return f"tenant:{tenant_id}:doc:{document_id}"


def user_color(user_id: uuid.UUID | str) -> str:
    digest = hashlib.sha256(str(user_id).encode()).hexdigest()
    return USER_COLORS[int(digest[:8], 16) % len(USER_COLORS)]


def realtime_configured(settings: Settings) -> bool:
    return bool(settings.realtime_url and settings.realtime_secret)


def create_realtime_token(
    settings: Settings,
    *,
    principal: Principal,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    readonly: bool,
) -> tuple[str, int]:
    if not realtime_configured(settings):
        raise ProblemException(
            503,
            "realtime-not-configured",
            "Realtime collaboration is not configured",
        )
    now = int(time.time())
    ttl = settings.realtime_ttl_seconds
    claims = {
        "iss": REALTIME_ISSUER,
        "aud": REALTIME_AUDIENCE,
        "sub": str(principal.user_id),
        "tenant_id": str(tenant_id),
        "document_id": str(document_id),
        "room": room_name(tenant_id, document_id),
        "readonly": readonly,
        "name": principal.display_name or principal.email,
        "color": user_color(principal.user_id),
        "iat": now,
        "exp": now + ttl,
    }
    token = jwt.encode(claims, settings.realtime_secret, algorithm="HS256")
    return token, ttl
