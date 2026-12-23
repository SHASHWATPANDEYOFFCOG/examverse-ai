"""FastAPI application."""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from examverse import db, errors
from examverse.ai.gateway import Gateway
from examverse.config import get_settings
from examverse.deps import Session
from examverse.errors import Problem
from examverse.models import OutboxEmail
from examverse.routers import admin, auth, catalogue, documents, mocks

log = logging.getLogger("examverse")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.engine()
    yield
    await db.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ExamVerse AI API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    errors.install(app)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-Id"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/v1"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    for r in (auth.router, catalogue.router, mocks.router, documents.router, admin.router, admin.public_router):
        app.include_router(r)

    @app.get("/api/v1/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/health/ready", tags=["health"])
    async def ready(session: Session) -> dict[str, str]:
        try:
            await session.execute(text("SELECT 1"))
        except Exception as e:
            raise Problem(503, "Database unavailable") from e
        return {"status": "ok"}

    @app.get("/api/v1/ai/status", tags=["ai"])
    async def ai_status(session: Session) -> dict[str, Any]:
        gw = Gateway(session)
        return {"enabled": gw.enabled, "provider": settings.ai_provider if gw.enabled else None}

    if settings.expose_dev_outbox:

        @app.get("/api/v1/dev/outbox", tags=["development"])
        async def outbox(session: Session) -> list[dict[str, str]]:
            """Local development only: e-mails that would have been sent."""
            rows = (await session.scalars(select(OutboxEmail).order_by(OutboxEmail.created_at.desc()).limit(20))).all()
            return [
                {"to": r.to_address, "subject": r.subject, "body": r.body, "created_at": r.created_at.isoformat()}
                for r in rows
            ]

    return app


app = create_app()
