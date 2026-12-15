"""Async SQLAlchemy engines and sessions.

The main engine logs in as app_rw (api role) or app_exam (exam role). The api role also has a public engine that
logs in as app_public_ro, read-only at the session level, so row-level security filters every public content read
(DATABASE_DESIGN §11). There is no fallback from the public engine to the main one.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from sqlalchemy import MetaData
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import DateTime

from examverse_api.core.config import Settings

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map: dict[Any, Any] = {  # noqa: RUF012 - SQLAlchemy reads this class attribute
        datetime: DateTime(timezone=True),
        "uuid": UUID(as_uuid=True),
    }


def _engine(url: str, pool_size: int, settings: Settings, name: str, *, read_only: bool = False) -> AsyncEngine:
    server_settings = {
        "statement_timeout": str(settings.db_statement_timeout_ms),
        "application_name": f"examverse-{name}",
    }
    if read_only:
        server_settings["default_transaction_read_only"] = "on"
    return create_async_engine(
        url,
        pool_size=pool_size,
        max_overflow=0,
        pool_pre_ping=True,
        # PgBouncer transaction pooling: no server-side prepared statement cache (ADR-008)
        connect_args={"server_settings": server_settings, "statement_cache_size": 0},
    )


class Database:
    def __init__(self, settings: Settings) -> None:
        self.engine: AsyncEngine = _engine(
            settings.database_url.get_secret_value(), settings.db_pool_size, settings, settings.api_role
        )
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)
        self.public_engine: AsyncEngine | None = None
        self.public_sessionmaker: async_sessionmaker[AsyncSession] | None = None
        if settings.api_role == "api" and settings.database_public_url is not None:
            self.public_engine = _engine(
                settings.database_public_url.get_secret_value(),
                settings.db_public_pool_size,
                settings,
                "api-public",
                read_only=True,
            )
            self.public_sessionmaker = async_sessionmaker(self.public_engine, expire_on_commit=False)

    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessionmaker() as session:
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()
        if self.public_engine is not None:
            await self.public_engine.dispose()
