from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.accounts.admin import router as admin_router
from app.accounts.bootstrap import ensure_bootstrap_admin
from app.accounts.break_glass import router as break_glass_router
from app.accounts.members import invitations_router, members_router
from app.accounts.router import router as accounts_router
from app.ai.assistant_router import internal_router as ai_internal_router
from app.ai.assistant_router import router as ai_assistant_router
from app.ai.local_models import default_local_runtime
from app.ai.router import router as ai_router
from app.attachments.router import router as attachments_router
from app.attachments.scanner import ClamAVScanner
from app.attachments.storage import S3Storage
from app.attachments.summary_router import internal_router as attachment_summary_internal_router
from app.attachments.summary_router import router as attachment_summary_router
from app.auth.router import router as dev_auth_router
from app.auth.seed import seed_dev_data
from app.billing.router import router as billing_router
from app.config import Settings, get_settings
from app.db import create_db_engine
from app.documents.router import router as documents_router
from app.documents.share import public_router as share_public_router
from app.documents.share import router as share_router
from app.documents.smart_lists import router as smart_lists_router
from app.email.sender import build_email_sender
from app.errors import RequestIdMiddleware, install_exception_handlers
from app.exports.router import me_router as exports_me_router
from app.exports.router import router as exports_router
from app.graph.router import router as graph_router
from app.health import router as health_router
from app.notifications.router import router as notifications_router
from app.now.router import router as now_router
from app.observability import configure_observability, shutdown_observability
from app.preferences.router import router as preferences_router
from app.realtime.router import service_router as realtime_service_router
from app.realtime.router import user_router as realtime_user_router
from app.reminders.router import router as reminders_router
from app.reminders.scheduler import NullScheduler, TemporalScheduler
from app.search.meili import MeiliClient
from app.search.router import router as search_router
from app.spaces.router import router as spaces_router
from app.support.router import admin_router as support_admin_router
from app.support.router import router as support_router
from app.tags.router import router as tags_router
from app.tags.suggestions import router as tag_suggestions_router
from app.workspaces.onboarding import router as onboarding_router
from app.workspaces.router import router as workspaces_router

logger = logging.getLogger("second_brain.main")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_db_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.auth_mode == "dev" and settings.dev_seed:
            await seed_dev_data(engine, settings)
        if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
            await ensure_bootstrap_admin(engine, settings)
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
    app.state.email_sender = build_email_sender(settings)
    app.state.local_runtime = default_local_runtime(settings)
    if settings.temporal_target:
        app.state.scheduler = TemporalScheduler(
            settings.temporal_target,
            namespace=settings.temporal_namespace,
            task_queue=settings.temporal_task_queue,
        )
    else:
        app.state.scheduler = NullScheduler()
    if (
        settings.s3_endpoint
        and settings.s3_bucket
        and settings.s3_access_key_id
        and settings.s3_secret_access_key
    ):
        app.state.s3_storage = S3Storage(settings)
    else:
        app.state.s3_storage = None
    if settings.clamav_host:
        app.state.malware_scanner = ClamAVScanner(
            settings.clamav_host,
            settings.clamav_port,
            timeout_seconds=settings.clamav_timeout_seconds,
            max_attempts=settings.clamav_max_attempts,
        )
    else:
        app.state.malware_scanner = None
    if settings.meilisearch_enabled and settings.meilisearch_url and settings.meilisearch_api_key:
        app.state.meili_client = MeiliClient(settings)
    else:
        app.state.meili_client = None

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
    app.include_router(accounts_router)
    app.include_router(admin_router)
    app.include_router(break_glass_router)
    app.include_router(support_admin_router)
    app.include_router(support_router)
    app.include_router(onboarding_router)
    app.include_router(invitations_router)
    app.include_router(members_router)
    app.include_router(workspaces_router)
    app.include_router(documents_router)
    app.include_router(share_router)
    app.include_router(share_public_router)
    app.include_router(smart_lists_router)
    app.include_router(realtime_user_router)
    app.include_router(realtime_service_router)
    app.include_router(spaces_router)
    app.include_router(tags_router)
    app.include_router(tag_suggestions_router)
    app.include_router(now_router)
    app.include_router(ai_router)
    app.include_router(ai_assistant_router)
    app.include_router(ai_internal_router)
    app.include_router(attachment_summary_internal_router)
    app.include_router(graph_router)
    app.include_router(search_router)
    app.include_router(attachments_router)
    app.include_router(attachment_summary_router)
    app.include_router(preferences_router)
    app.include_router(reminders_router)
    app.include_router(notifications_router)
    app.include_router(exports_router)
    app.include_router(exports_me_router)
    app.include_router(billing_router)
    return app


app = create_app()
