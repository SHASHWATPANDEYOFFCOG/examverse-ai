"""Audit log integrity and the database privilege model, exercised with the application's own login role."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tests.conftest import adult, staff
from tests.pgcluster import TestDatabase, run_alembic

pytestmark = pytest.mark.integration


@pytest.fixture
async def app_engine(pg: TestDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(pg.app_url, connect_args={"statement_cache_size": 0})
    yield engine
    await engine.dispose()


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE platform.audit_logs SET action = 'tampered'",
        "DELETE FROM platform.audit_logs",
        "TRUNCATE platform.audit_logs",
        "UPDATE identity.consent_records SET action = 'GRANT'",
        "DELETE FROM identity.consent_records",
    ],
)
async def test_app_role_cannot_rewrite_history(sql: str, app_engine: AsyncEngine, make_client: Any) -> None:
    await adult(make_client)  # guarantees rows exist
    with pytest.raises(DBAPIError) as exc:
        async with app_engine.begin() as conn:
            await conn.execute(text(sql))
    assert "permission denied" in str(exc.value).lower() or "append-only" in str(exc.value).lower()


async def test_even_owner_cannot_update_audit_rows(owner_engine: AsyncEngine, make_client: Any) -> None:
    await adult(make_client)
    with pytest.raises(DBAPIError, match="append-only"):
        async with owner_engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE platform.audit_logs SET action = 'x' WHERE seq = (SELECT max(seq) FROM platform.audit_logs)"
                )
            )


async def test_app_role_cannot_ddl(app_engine: AsyncEngine) -> None:
    with pytest.raises(DBAPIError):
        async with app_engine.begin() as conn:
            await conn.execute(text("CREATE TABLE identity.evil (id int)"))


async def test_hash_chain_verifies_and_detects_tampering(
    make_client: Any, owner_engine: AsyncEngine, pg: TestDatabase
) -> None:
    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    r = await sa.api.get("/api/v1/audit/verify")
    assert r.status_code == 200 and r.json()["data"]["ok"] is True and r.json()["data"]["rows_checked"] > 0

    # An attacker with superuser rights disables the trigger and edits a row: the chain still exposes it.
    # Done inside one transaction that is rolled back, so the shared database is untouched.
    from sqlalchemy.ext.asyncio import AsyncSession

    from examverse_api.platform.audit import verify_chain

    superuser = create_async_engine(
        pg.admin_url.rsplit("/", 1)[0].replace("postgresql://", "postgresql+asyncpg://") + "/" + pg.name,
        connect_args={"statement_cache_size": 0},
    )
    try:
        async with superuser.connect() as conn:
            trans = await conn.begin()
            await conn.execute(text("ALTER TABLE platform.audit_logs DISABLE TRIGGER USER"))
            await conn.execute(
                text(
                    "UPDATE platform.audit_logs SET action = 'forged' "
                    "WHERE seq = (SELECT min(seq) + 1 FROM platform.audit_logs)"
                )
            )
            ok, _, bad = await verify_chain(AsyncSession(bind=conn))
            await trans.rollback()
        assert ok is False and bad is not None
    finally:
        await superuser.dispose()
    assert (await sa.api.get("/api/v1/audit/verify")).json()["data"]["ok"] is True


async def test_audit_rows_contain_no_secrets(owner_engine: AsyncEngine, make_client: Any) -> None:
    await adult(make_client)
    async with owner_engine.begin() as conn:
        blobs = (
            (
                await conn.execute(
                    text("SELECT coalesce(before::text, '') || coalesce(after::text, '') FROM platform.audit_logs")
                )
            )
            .scalars()
            .all()
        )
    joined = "\n".join(blobs)
    for forbidden in ("argon2id", "correct horse", "date_of_birth", "BEGIN PRIVATE KEY"):
        assert forbidden not in joined


async def test_admin_audit_listing_paginates_with_signed_cursor(make_client: Any, owner_engine: AsyncEngine) -> None:
    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    r = await sa.api.get("/api/v1/audit", params={"limit": 2})
    assert r.status_code == 200
    body = r.json()
    assert len(body["data"]) == 2 and body["meta"]["has_more"] is True
    seqs = [row["seq"] for row in body["data"]]
    r2 = await sa.api.get("/api/v1/audit", params={"limit": 2, "cursor": body["meta"]["next_cursor"]})
    assert all(row["seq"] < min(seqs) for row in r2.json()["data"])
    forged = body["meta"]["next_cursor"][:-2] + "AA"
    r3 = await sa.api.get("/api/v1/audit", params={"cursor": forged})
    assert r3.status_code == 400


async def test_migration_down_and_up_again(pg: TestDatabase) -> None:
    """Runs against a second, fresh database so the shared one stays intact."""
    import asyncpg

    name = pg.name + "_mig"
    conn = await asyncpg.connect(pg.admin_url)
    try:
        await conn.execute(f'CREATE DATABASE "{name}" OWNER examverse_owner')
    finally:
        await conn.close()
    other = TestDatabase(pg.host, pg.port, name, pg.admin_url)
    try:
        head = run_alembic(other, "heads").stdout.split()[0]
        run_alembic(other, "upgrade", "head")
        run_alembic(other, "downgrade", "-1")  # the newest migration on its own
        run_alembic(other, "upgrade", "head")
        run_alembic(other, "downgrade", "base")  # then every migration
        run_alembic(other, "upgrade", "head")
        assert run_alembic(other, "current").stdout.split()[0] == head
    finally:
        conn = await asyncpg.connect(pg.admin_url)
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        finally:
            await conn.close()


async def test_ops_grants_group_roles_to_login_users(pg: TestDatabase) -> None:
    import asyncpg

    from examverse_api.ops.grants import apply

    admin = await asyncpg.connect(pg.admin_url.rsplit("/", 1)[0] + "/" + pg.name)
    try:
        await admin.execute(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='ev_analytics_login') THEN "
            "CREATE ROLE ev_analytics_login LOGIN PASSWORD 'x'; END IF; END $$;"
        )
        done = await apply(pg.owner_url, [("ev_analytics_login", "app_readonly_analytics")])
        assert done == ["app_readonly_analytics -> ev_analytics_login"]
        member = await admin.fetchval("SELECT pg_has_role('ev_analytics_login', 'app_readonly_analytics', 'MEMBER')")
        assert member is True
        with pytest.raises(RuntimeError, match="does not exist"):
            await apply(pg.owner_url, [("no_such_login", "app_rw")])
    finally:
        await admin.close()
