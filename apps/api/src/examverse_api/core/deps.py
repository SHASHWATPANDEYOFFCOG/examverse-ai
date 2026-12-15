"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.db import Database
from examverse_api.core.errors import Problem


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Read-write pool (app_rw). Public content routes must not use it: see `get_public_session`."""
    db: Database = request.app.state.db
    async with db.sessionmaker() as session:
        yield session


async def get_public_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Public pool (app_public_ro, read-only, row-level security). Every public content read uses this, so a missed
    filter in a query still cannot return content whose rights are not cleared. Unconfigured means unavailable,
    never a quiet fallback to the read-write pool."""
    db: Database = request.app.state.db
    if db.public_sessionmaker is None:
        raise Problem(503, "public_content_unavailable", "Public content is temporarily unavailable.")
    async with db.public_sessionmaker() as session:
        yield session


get_session.__db_pool__ = "rw"  # type: ignore[attr-defined]
get_public_session.__db_pool__ = "public"  # type: ignore[attr-defined]

SessionDep = Annotated[AsyncSession, Depends(get_session)]
PublicSessionDep = Annotated[AsyncSession, Depends(get_public_session)]


async def public_route() -> None:
    """Marker dependency: the route is intentionally public. The route-inventory test requires every route to
    declare either this marker or an authenticated policy (V8.2.1)."""


public_route.__access_policy__ = "public"  # type: ignore[attr-defined]
