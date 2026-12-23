"""Integration tests run against a real PostgreSQL database that is created,
migrated and seeded once per session, then dropped.

Set EXAMVERSE_TEST_ADMIN_URL to a role that may create databases, e.g.
postgresql://examverse:examverse_dev_only@localhost:5432/postgres
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient

ADMIN_URL = os.environ.get(
    "EXAMVERSE_TEST_ADMIN_URL", "postgresql://examverse:examverse_dev_only@localhost:5432/postgres"
)
TEST_DB = f"examverse_test_{uuid.uuid4().hex[:8]}"
_base = ADMIN_URL.rsplit("/", 1)[0]
os.environ["DATABASE_URL"] = f"{_base.replace('postgresql://', 'postgresql+asyncpg://')}/{TEST_DB}"
os.environ["EXPOSE_DEV_OUTBOX"] = "true"
os.environ["AI_PROVIDER"] = "local"


@pytest.fixture(scope="session")
async def database() -> AsyncIterator[None]:
    conn = await asyncpg.connect(ADMIN_URL)
    await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    await conn.close()

    from alembic import command
    from alembic.config import Config

    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "migrations"))
    await asyncio.to_thread(command.upgrade, cfg, "head")

    from examverse import db
    from examverse.seed import seed

    async with db.sessions()() as s:
        assert await seed(s)
    yield
    await db.dispose()
    conn = await asyncpg.connect(ADMIN_URL)
    await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
    await conn.close()


@pytest.fixture(scope="session")
async def app(database: None) -> Any:
    from examverse.main import create_app

    return create_app()


@pytest.fixture
async def client(app: Any) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def login(client: AsyncClient, email: str, password: str = "examverse-demo") -> dict[str, str]:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def new_student(client: AsyncClient) -> dict[str, str]:
    email = f"s{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct-horse-battery",
            "full_name": "Test Student",
            "date_of_birth": "2001-05-04",
            "accept_notice": True,
        },
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def gate(client: AsyncClient) -> dict[str, Any]:
    r = await client.get("/api/v1/exams/gate-cse")
    assert r.status_code == 200
    return r.json()  # type: ignore[no-any-return]
