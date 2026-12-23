from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.accounts.audit import record_audit
from app.accounts.security import hash_password, hash_token, new_token, verify_password
from app.auth.dependencies import get_engine, get_principal, get_settings
from app.auth.principal import Principal
from app.auth.seed import unique_tenant_slug
from app.auth.tokens import create_session_token
from app.billing.plans import ensure_user_billing
from app.email.sender import send_email_safely
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import email_tokens, memberships, tenants, users

router = APIRouter(prefix="/v1/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)
    display_name: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=500)
    password: str = Field(min_length=1, max_length=200)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=500)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class UserPayload(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    email_verified: bool = False
    is_operator: bool = False


class SessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    created: bool = False
    user: UserPayload


class StatusResponse(BaseModel):
    status: str


def _require_local(settings) -> None:  # noqa: ANN001
    if settings.auth_mode != "local":
        raise ProblemException(404, "not-found", "Local auth is not enabled")


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > 320 or not EMAIL_RE.match(email):
        raise ProblemException(422, "validation-error", "A valid email is required")
    return email


def validate_password(password: str, settings) -> None:  # noqa: ANN001
    if len(password) < settings.password_min_length:
        raise ProblemException(
            422,
            "weak-password",
            f"Password must be at least {settings.password_min_length} characters",
        )


def _session(
    *, user_id: uuid.UUID, email: str, display_name: str, verified: bool, operator: bool,
    settings, created: bool, password_hash: str | None = None,
) -> SessionResponse:  # noqa: ANN001
    return SessionResponse(
        access_token=create_session_token(user_id, settings, password_hash),
        expires_in=settings.dev_session_ttl_seconds,
        created=created,
        user=UserPayload(
            id=user_id,
            email=email,
            display_name=display_name,
            email_verified=verified,
            is_operator=operator,
        ),
    )


async def issue_email_token(
    conn: AsyncConnection, *, user_id: uuid.UUID, purpose: str, ttl_seconds: int
) -> str:
    raw = new_token()
    await conn.execute(
        update(email_tokens)
        .where(
            email_tokens.c.user_id == user_id,
            email_tokens.c.purpose == purpose,
            email_tokens.c.used_at.is_(None),
        )
        .values(used_at=func.now())
    )
    await conn.execute(
        insert(email_tokens).values(
            id=new_uuid7(),
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
        )
    )
    return raw


async def _send_verify_email(request: Request, *, email: str, token: str) -> None:
    settings = get_settings(request)
    link = f"{settings.app_base_url.rstrip('/')}/verify-email?token={token}"
    await send_email_safely(
        request.app.state.email_sender,
        to=email,
        subject="Verify your Second Brain email",
        text=(
            "Welcome to Second Brain.\n\n"
            "Confirm your email address by opening this link:\n"
            f"{link}\n\n"
            "If you did not create an account, you can ignore this message."
        ),
    )


async def _send_reset_email(request: Request, *, email: str, token: str) -> None:
    settings = get_settings(request)
    link = f"{settings.app_base_url.rstrip('/')}/reset-password?token={token}"
    await send_email_safely(
        request.app.state.email_sender,
        to=email,
        subject="Reset your Second Brain password",
        text=(
            "Someone asked to reset the password for this Second Brain account.\n\n"
            "Open this link to choose a new password:\n"
            f"{link}\n\n"
            "The link expires in one hour. If it was not you, ignore this message."
        ),
    )


@router.get("/options")
async def auth_options(request: Request) -> dict:
    settings = get_settings(request)
    return {
        "enabled": settings.auth_mode == "local",
        "allow_signup": settings.local_allow_signup if settings.auth_mode == "local" else False,
        "min_password_length": settings.password_min_length,
    }


@router.post("/register", response_model=SessionResponse, status_code=201)
async def register(payload: RegisterRequest, request: Request) -> SessionResponse:
    settings = get_settings(request)
    _require_local(settings)
    if not settings.local_allow_signup:
        raise ProblemException(403, "signup-disabled", "Sign-up is disabled")
    email = normalize_email(payload.email)
    validate_password(payload.password, settings)
    display_name = (payload.display_name or email.split("@", 1)[0]).strip()[:200] or email
    engine = get_engine(request)
    now = datetime.now(UTC)
    user_id = new_uuid7()
    verify_token: str | None = None
    try:
        async with engine.begin() as conn:
            existing = (
                await conn.execute(
                    select(users.c.id).where(func.lower(users.c.email) == email)
                )
            ).first()
            if existing is not None:
                raise ProblemException(
                    409, "email-in-use", "An account with this email already exists"
                )
            new_password_hash = hash_password(payload.password)
            await conn.execute(
                insert(users).values(
                    id=user_id,
                    email=email,
                    display_name=display_name,
                    password_hash=new_password_hash,
                )
            )
            await ensure_user_billing(conn, user_id)
            tenant_id = new_uuid7()
            slug = await unique_tenant_slug(conn, "personal", f"{email}-{tenant_id}")
            await conn.execute(
                insert(tenants).values(id=tenant_id, slug=slug, name="Personal", settings={})
            )
            await conn.execute(
                select(func.set_config("app.tenant_id", str(tenant_id), True))
            )
            await conn.execute(select(func.set_config("app.user_id", str(user_id), True)))
            await conn.execute(
                insert(memberships).values(
                    tenant_id=tenant_id, user_id=user_id, role="owner", status="active"
                )
            )
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=user_id,
                action="user.registered",
                target_type="user",
                target_id=str(user_id),
            )
            verify_token = await issue_email_token(
                conn,
                user_id=user_id,
                purpose="verify_email",
                ttl_seconds=settings.email_token_verify_ttl_seconds,
            )
    except IntegrityError as exc:
        raise ProblemException(
            409, "email-in-use", "An account with this email already exists"
        ) from exc
    assert verify_token is not None
    await _send_verify_email(request, email=email, token=verify_token)
    _ = now
    return _session(
        user_id=user_id,
        email=email,
        display_name=display_name,
        verified=False,
        operator=False,
        settings=settings,
        created=True,
        password_hash=new_password_hash,
    )


@router.post("/login", response_model=SessionResponse)
async def login(payload: LoginRequest, request: Request) -> SessionResponse:
    settings = get_settings(request)
    _require_local(settings)
    try:
        email = normalize_email(payload.email)
    except ProblemException as exc:
        raise ProblemException(401, "invalid-credentials", "Wrong email or password") from exc
    engine = get_engine(request)
    now = datetime.now(UTC)
    outcome: str = "invalid"
    row: dict | None = None
    async with engine.begin() as conn:
        found = (
            (
                await conn.execute(
                    select(users).where(
                        func.lower(users.c.email) == email,
                        users.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if found is None:
            outcome = "invalid"
        elif found.get("locked_until") is not None and found["locked_until"] > now:
            outcome = "locked"
            row = dict(found)
        elif not verify_password(payload.password, found.get("password_hash")):
            attempts = int(found.get("failed_login_attempts") or 0) + 1
            values: dict = {"failed_login_attempts": attempts, "updated_at": func.now()}
            if attempts >= settings.login_max_failed_attempts:
                values["locked_until"] = now + timedelta(
                    seconds=settings.login_lockout_seconds
                )
                values["failed_login_attempts"] = 0
            await conn.execute(
                update(users).where(users.c.id == found["id"]).values(**values)
            )
            outcome = "invalid"
        else:
            if found.get("failed_login_attempts") or found.get("locked_until"):
                await conn.execute(
                    update(users)
                    .where(users.c.id == found["id"])
                    .values(
                        failed_login_attempts=0, locked_until=None, updated_at=func.now()
                    )
                )
            row = dict(found)
            outcome = "ok"
    if outcome == "locked" and row is not None:
        retry = max(1, int((row["locked_until"] - now).total_seconds()))
        raise ProblemException(
            429,
            "account-locked",
            "Too many sign-in attempts. Try again later.",
            headers={"Retry-After": str(retry)},
        )
    if outcome != "ok" or row is None:
        raise ProblemException(401, "invalid-credentials", "Wrong email or password")
    return _session(
        user_id=row["id"],
        email=row["email"],
        display_name=row["display_name"],
        verified=row.get("email_verified_at") is not None,
        operator=bool(row.get("is_operator")),
        settings=settings,
        created=False,
        password_hash=row.get("password_hash"),
    )


@router.post("/forgot-password", response_model=StatusResponse)
async def forgot_password(
    payload: ForgotPasswordRequest, request: Request
) -> StatusResponse:
    settings = get_settings(request)
    _require_local(settings)
    try:
        email = normalize_email(payload.email)
    except ProblemException:
        return StatusResponse(status="sent")
    engine = get_engine(request)
    raw: str | None = None
    async with engine.begin() as conn:
        found = (
            (
                await conn.execute(
                    select(users.c.id, users.c.email, users.c.password_hash).where(
                        func.lower(users.c.email) == email,
                        users.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if found is not None and found.get("password_hash"):
            raw = await issue_email_token(
                conn,
                user_id=found["id"],
                purpose="reset_password",
                ttl_seconds=settings.email_token_reset_ttl_seconds,
            )
            email = found["email"]
    if raw is not None:
        await _send_reset_email(request, email=email, token=raw)
    return StatusResponse(status="sent")


@router.post("/reset-password", response_model=StatusResponse)
async def reset_password(
    payload: ResetPasswordRequest, request: Request
) -> StatusResponse:
    settings = get_settings(request)
    _require_local(settings)
    validate_password(payload.password, settings)
    engine = get_engine(request)
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        token = (
            (
                await conn.execute(
                    select(email_tokens).where(
                        email_tokens.c.token_hash == hash_token(payload.token),
                        email_tokens.c.purpose == "reset_password",
                        email_tokens.c.used_at.is_(None),
                        email_tokens.c.expires_at > now,
                    )
                )
            )
            .mappings()
            .first()
        )
        if token is None:
            raise ProblemException(400, "invalid-token", "This reset link is invalid or expired")
        user = (
            (
                await conn.execute(
                    select(users.c.id, users.c.email).where(
                        users.c.id == token["user_id"],
                        users.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if user is None:
            raise ProblemException(400, "invalid-token", "This reset link is invalid or expired")
        await conn.execute(
            update(users)
            .where(users.c.id == user["id"])
            .values(
                password_hash=hash_password(payload.password),
                failed_login_attempts=0,
                locked_until=None,
                password_changed_at=now,
                updated_at=func.now(),
            )
        )
        await conn.execute(
            update(email_tokens)
            .where(
                email_tokens.c.user_id == user["id"],
                email_tokens.c.purpose == "reset_password",
                email_tokens.c.used_at.is_(None),
            )
            .values(used_at=func.now())
        )
        await record_audit(
            conn,
            actor_user_id=user["id"],
            action="user.password_reset",
            target_type="user",
            target_id=str(user["id"]),
        )
    return StatusResponse(status="reset")


@router.post("/change-password", response_model=SessionResponse)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SessionResponse:
    settings = get_settings(request)
    _require_local(settings)
    validate_password(payload.new_password, settings)
    if payload.new_password == payload.current_password:
        raise ProblemException(
            422,
            "password-unchanged",
            "Choose a password different from your current one",
        )
    engine = get_engine(request)
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        row = (
            (
                await conn.execute(
                    select(
                        users.c.id,
                        users.c.email,
                        users.c.display_name,
                        users.c.password_hash,
                        users.c.email_verified_at,
                        users.c.is_operator,
                        users.c.deleted_at,
                    ).where(users.c.id == principal.user_id)
                )
            )
            .mappings()
            .first()
        )
        if row is None or row["deleted_at"] is not None:
            raise ProblemException(401, "unauthorized", "Unknown or disabled user")
        if not verify_password(payload.current_password, row.get("password_hash")):
            raise ProblemException(
                400,
                "invalid-current-password",
                "Current password is incorrect",
            )
        new_password_hash = hash_password(payload.new_password)
        await conn.execute(
            update(users)
            .where(users.c.id == row["id"])
            .values(
                password_hash=new_password_hash,
                failed_login_attempts=0,
                locked_until=None,
                password_changed_at=now,
                updated_at=func.now(),
            )
        )
        await conn.execute(
            update(email_tokens)
            .where(
                email_tokens.c.user_id == row["id"],
                email_tokens.c.purpose == "reset_password",
                email_tokens.c.used_at.is_(None),
            )
            .values(used_at=func.now())
        )
        await record_audit(
            conn,
            actor_user_id=row["id"],
            action="user.password_changed",
            target_type="user",
            target_id=str(row["id"]),
        )
    return _session(
        user_id=row["id"],
        email=row["email"],
        display_name=row["display_name"],
        verified=row["email_verified_at"] is not None,
        operator=bool(row["is_operator"]),
        settings=settings,
        created=False,
        password_hash=new_password_hash,
    )


@router.post("/verify-email", response_model=StatusResponse)
async def verify_email(payload: VerifyEmailRequest, request: Request) -> StatusResponse:
    settings = get_settings(request)
    _require_local(settings)
    engine = get_engine(request)
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        token = (
            (
                await conn.execute(
                    select(email_tokens).where(
                        email_tokens.c.token_hash == hash_token(payload.token),
                        email_tokens.c.purpose == "verify_email",
                        email_tokens.c.used_at.is_(None),
                        email_tokens.c.expires_at > now,
                    )
                )
            )
            .mappings()
            .first()
        )
        if token is None:
            raise ProblemException(
                400, "invalid-token", "This verification link is invalid or expired"
            )
        await conn.execute(
            update(users)
            .where(users.c.id == token["user_id"])
            .values(email_verified_at=func.now(), updated_at=func.now())
        )
        await conn.execute(
            update(email_tokens)
            .where(email_tokens.c.id == token["id"])
            .values(used_at=func.now())
        )
        await record_audit(
            conn,
            actor_user_id=token["user_id"],
            action="user.email_verified",
            target_type="user",
            target_id=str(token["user_id"]),
        )
    return StatusResponse(status="verified")


@router.post("/verify-email/resend", response_model=StatusResponse)
async def resend_verification(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> StatusResponse:
    settings = get_settings(request)
    _require_local(settings)
    engine = get_engine(request)
    raw: str | None = None
    async with engine.begin() as conn:
        found = (
            (
                await conn.execute(
                    select(users.c.id, users.c.email, users.c.email_verified_at).where(
                        users.c.id == principal.user_id,
                        users.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if found is None:
            raise ProblemException(404, "not-found", "User not found")
        if found.get("email_verified_at") is not None:
            return StatusResponse(status="already-verified")
        raw = await issue_email_token(
            conn,
            user_id=found["id"],
            purpose="verify_email",
            ttl_seconds=settings.email_token_verify_ttl_seconds,
        )
        email = found["email"]
    if raw:
        await _send_verify_email(request, email=email, token=raw)
    return StatusResponse(status="sent")
