"""Entry point for the exam pool (API_ROLE=exam): `uvicorn examverse_api.app_exam:app`.

Imports only the base app and the routers the live exam path needs (M1: health; M5 adds delivery/autosave/submit).
The import-linter contract forbids this module tree from importing AI SDKs or HTTP clients, and must never import
`examverse_api.main` (which pulls in every feature router)."""

from __future__ import annotations

from fastapi import FastAPI

from examverse_api.app_base import API_PREFIX, base_app
from examverse_api.core.config import Settings, get_settings
from examverse_api.health.router import router as health_router


def create_exam_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.api_role != "exam":
        raise RuntimeError("the exam app requires EXAMVERSE_API_ROLE=exam")
    app = base_app(settings)
    app.include_router(health_router, prefix=API_PREFIX)
    return app


def __getattr__(name: str) -> FastAPI:
    if name == "app":
        return create_exam_app()
    raise AttributeError(name)
