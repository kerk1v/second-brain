from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth.clerk import ClerkVerifier
from app.auth.router import router as dev_auth_router
from app.auth.seed import seed_dev_data
from app.config import Settings, get_settings
from app.db import create_db_engine
from app.documents.router import router as documents_router
from app.errors import RequestIdMiddleware, install_exception_handlers
from app.health import router as health_router
from app.observability import configure_observability, shutdown_observability
from app.webhooks.clerk import router as webhooks_router
from app.workspaces.router import router as workspaces_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_db_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.auth_mode == "dev" and settings.dev_seed:
            await seed_dev_data(engine, settings)
        yield
        await engine.dispose()
        shutdown_observability(getattr(app.state, "otel_provider", None))

    app = FastAPI(
        title="Second Brain API",
        version="0.1.0",
        openapi_url="/openapi.json",
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    if settings.auth_mode == "clerk":
        app.state.clerk_verifier = ClerkVerifier(
            issuer=settings.clerk_issuer or "",
            audience=settings.clerk_audience or "",
            jwks_url=settings.resolved_clerk_jwks_url,
        )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    app.add_middleware(RequestIdMiddleware)
    install_exception_handlers(app)
    app.state.otel_provider = configure_observability(app, settings, engine)

    app.include_router(health_router)
    app.include_router(dev_auth_router)
    app.include_router(workspaces_router)
    app.include_router(documents_router)
    app.include_router(webhooks_router)
    return app


app = create_app()
