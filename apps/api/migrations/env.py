"""Alembic environment (async, asyncpg). Runs as the owner role from EXAMVERSE_MIGRATION_DATABASE_URL."""

from __future__ import annotations

import asyncio
import os

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from examverse_api.catalogue import models as _catalogue  # noqa: F401
from examverse_api.core.db import Base
from examverse_api.identity import models as _identity  # noqa: F401 - register tables
from examverse_api.platform import models as _platform  # noqa: F401
from examverse_api.questions import models as _questions  # noqa: F401
from examverse_api.rights import models as _rights  # noqa: F401
from examverse_api.syllabus import models as _syllabus  # noqa: F401

target_metadata = Base.metadata


def _url() -> str:
    url = os.environ.get("EXAMVERSE_MIGRATION_DATABASE_URL")
    if not url:
        raise RuntimeError("EXAMVERSE_MIGRATION_DATABASE_URL is not set")
    return url


def _run(connection) -> None:  # type: ignore[no-untyped-def]
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_schemas=True,
        version_table_schema="public",
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def _main() -> None:
    engine = create_async_engine(_url(), connect_args={"statement_cache_size": 0})
    async with engine.connect() as conn:
        await conn.run_sync(_run)
        await conn.commit()
    await engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("offline mode is not supported")
asyncio.run(_main())
