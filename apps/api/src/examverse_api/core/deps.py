"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.db import Database


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    db: Database = request.app.state.db
    async with db.sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def public_route() -> None:
    """Marker dependency: the route is intentionally public. The route-inventory test requires every route to
    declare either this marker or an authenticated policy (V8.2.1)."""


public_route.__access_policy__ = "public"  # type: ignore[attr-defined]
