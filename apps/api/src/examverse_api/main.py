"""Application factory for the general API pool (ADR-005): `uvicorn examverse_api.main:app`.

The exam pool has its own entry point (`examverse_api.app_exam`) so it never imports the feature routers below.
`create_app` delegates to it when EXAMVERSE_API_ROLE=exam, so one image serves both roles.
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from examverse_api.app_base import API_PREFIX, base_app
from examverse_api.catalogue.router_admin import router as catalogue_admin_router
from examverse_api.catalogue.router_public import router as exams_router
from examverse_api.core.config import Settings, get_settings
from examverse_api.health.router import diagnostics_router
from examverse_api.health.router import router as health_router
from examverse_api.identity.router_admin import router as admin_router
from examverse_api.identity.router_auth import router as auth_router
from examverse_api.identity.router_consent import router as consent_router
from examverse_api.identity.router_users import router as users_router
from examverse_api.questions.router_admin import router as questions_admin_router
from examverse_api.questions.router_public import router as questions_router
from examverse_api.rights.router_admin import router as rights_admin_router
from examverse_api.syllabus.router_admin import router as syllabus_admin_router
from examverse_api.syllabus.router_public import router as syllabus_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.api_role == "exam":
        from examverse_api.app_exam import create_exam_app

        return create_exam_app(settings)

    app = base_app(settings)
    v1 = APIRouter(prefix=API_PREFIX)
    v1.include_router(health_router)
    v1.include_router(diagnostics_router)
    v1.include_router(auth_router)
    v1.include_router(users_router)
    v1.include_router(consent_router)
    v1.include_router(admin_router)
    # Public content (M2): every read goes through the app_public_ro pool (core.deps.get_public_session).
    v1.include_router(exams_router)
    v1.include_router(syllabus_router)
    v1.include_router(questions_router)
    # Staff content writes (M2): read-write pool, staff roles only, audited.
    v1.include_router(catalogue_admin_router)
    v1.include_router(syllabus_admin_router)
    v1.include_router(rights_admin_router)
    v1.include_router(questions_admin_router)
    if settings.is_dev_like and settings.enable_dev_routes:
        # Development/test only, and only when asked for: the mailbox route does not exist in staging or
        # production (settings refuse the flag there; tested).
        from examverse_api.dev.router import router as dev_router

        v1.include_router(dev_router)
    app.include_router(v1)
    return app


def __getattr__(name: str) -> FastAPI:
    # Lazy module-level `app` so importing this module (tests, OpenAPI export) does not need settings.
    if name == "app":
        return create_app()
    raise AttributeError(name)
