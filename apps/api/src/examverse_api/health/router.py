"""Health endpoints (API_DOCUMENTATION: health). Public endpoints reveal no versions or internal details."""

from __future__ import annotations

import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from examverse_api.core.config import get_settings
from examverse_api.core.deps import public_route
from examverse_api.core.envelope import Envelope, ok
from examverse_api.identity.deps import Principal, require_user
from examverse_api.identity.models import RoleCode

router = APIRouter(prefix="/health", tags=["health"])
# Staff diagnostics read identity tables (the caller's session), which the exam pool's database role cannot,
# so only the general API pool mounts this router.
diagnostics_router = APIRouter(prefix="/health", tags=["health"])


async def _db_ok(request: Request) -> tuple[bool, float]:
    started = time.perf_counter()
    try:
        async with request.app.state.db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True, (time.perf_counter() - started) * 1000
    except Exception:  # noqa: BLE001 - any failure means not ready
        return False, (time.perf_counter() - started) * 1000


async def _valkey_ok() -> bool | None:
    settings = get_settings()
    if settings.valkey_url is None:
        return None  # not configured: the in-process limiter is in use
    try:
        import valkey.asyncio as valkey_asyncio

        client = valkey_asyncio.from_url(settings.valkey_url.get_secret_value(), socket_timeout=0.5)  # type: ignore[no-untyped-call]
        try:
            return bool(await client.ping())
        finally:
            await client.aclose()
    except Exception:  # noqa: BLE001
        return False


@router.get("/live", dependencies=[Depends(public_route)])
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", dependencies=[Depends(public_route)], response_model=None)
async def ready(request: Request) -> JSONResponse:
    db_ok, _ = await _db_ok(request)
    # Valkey is required for readiness only on the api pool and only when configured; the exam pool never needs it.
    valkey = await _valkey_ok() if get_settings().api_role == "api" else None
    ready_ = db_ok and valkey is not False
    return JSONResponse({"status": "ready" if ready_ else "not_ready"}, status_code=200 if ready_ else 503)


@diagnostics_router.get("/deps", response_model=Envelope[dict[str, Any]])
async def deps(
    request: Request,
    principal: Annotated[Principal, Depends(require_user(roles=[RoleCode.ADMIN, RoleCode.SUPER_ADMIN]))],
) -> Envelope[dict[str, Any]]:
    db_ok, db_ms = await _db_ok(request)
    valkey = await _valkey_ok()
    return ok(
        {
            "postgresql": {"ok": db_ok, "latency_ms": round(db_ms, 1)},
            "valkey": {"ok": valkey, "configured": valkey is not None},
            # AI providers, queues and object storage arrive with their modules (M3/M4).
        }
    )
