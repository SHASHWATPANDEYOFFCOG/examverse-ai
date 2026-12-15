"""Fixtures shared by integration tests: the real public login role and a rights world built as the owner."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tests.content import World, rights_world
from tests.pgcluster import TestDatabase


@pytest.fixture
async def public_engine(pg: TestDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(pg.public_url, connect_args={"statement_cache_size": 0})
    yield engine
    await engine.dispose()


@pytest.fixture
async def app_engine(pg: TestDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(pg.app_url, connect_args={"statement_cache_size": 0})
    yield engine
    await engine.dispose()


@pytest.fixture
async def world(owner_engine: AsyncEngine) -> World:
    return await rights_world(owner_engine)
