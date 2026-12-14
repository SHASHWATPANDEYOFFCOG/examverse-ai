"""Shared FastAPI construction for both pool roles: logging, lifespan (database), global CSRF dependency, error
handlers, security-header middleware and tracing (off unless configured). Feature routers are added by `main`
(api role) or `app_exam` (exam role)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from examverse_api.core.config import Settings
from examverse_api.core.csrf import csrf_protect
from examverse_api.core.db import Database
from examverse_api.core.errors import install_error_handlers
from examverse_api.core.logging import configure_logging
from examverse_api.core.middleware import RequestContextMiddleware
from examverse_api.core.telemetry import configure_tracing
from examverse_api.platform.notifications import DevMailer, Mailer, UnconfiguredMailer

API_PREFIX = "/api/v1"


def _mailer(settings: Settings) -> Mailer:
    # No email provider until one is chosen (DEPENDENCY_REGISTER). Production refuses rather than pretending to send.
    return DevMailer() if settings.is_dev_like else UnconfiguredMailer()


def base_app(settings: Settings) -> FastAPI:
    configure_logging(settings.service_name, "DEBUG" if settings.debug else "INFO")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(settings)
        app.state.db = db
        try:
            yield
        finally:
            await db.dispose()
            if app.state.tracer_provider is not None:
                app.state.tracer_provider.shutdown()

    show_docs = settings.is_dev_like and settings.api_role == "api"
    app = FastAPI(
        title="ExamVerse AI API",
        version="0.1.0",
        lifespan=lifespan,
        # Global CSRF check for every unsafe method (V3.5.1); safe methods pass straight through.
        dependencies=[Depends(csrf_protect)],
        docs_url="/api/docs" if show_docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if show_docs else None,
    )
    app.state.settings = settings
    app.state.mailer = _mailer(settings)
    install_error_handlers(app)
    app.add_middleware(RequestContextMiddleware, hsts=settings.cookie_secure and not settings.is_dev_like)
    app.state.tracer_provider = configure_tracing(app, settings)
    return app
