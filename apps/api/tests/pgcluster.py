"""Throwaway PostgreSQL for tests.

Two modes:
- `EXAMVERSE_TEST_PG_ADMIN_URL` set (CI service container): use that superuser connection.
- Otherwise start a temporary cluster from local binaries (`EXAMVERSE_PG_BIN`, default
  `~/.examverse-tools/pgsql/bin`) on a free port, in a temp directory, and remove it afterwards.

Either way a fresh database is created with: owner role (runs migrations), `examverse_app` login in `app_rw`
(what the API uses), `examverse_exam` login in `app_exam` and
`examverse_public` login in `app_public_ro`. Tests therefore run with production privileges.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg

API_DIR = Path(__file__).resolve().parents[1]
DEFAULT_BIN = Path.home() / ".examverse-tools" / "pgsql" / "bin"


@dataclass
class TestDatabase:
    __test__ = False  # not a test class
    host: str
    port: int
    name: str
    admin_url: str  # superuser, for setup/teardown only

    def url(self, user: str, password: str, driver: str = "postgresql+asyncpg") -> str:
        return f"{driver}://{user}:{password}@{self.host}:{self.port}/{self.name}"

    @property
    def owner_url(self) -> str:
        return self.url("examverse_owner", "owner")

    @property
    def app_url(self) -> str:
        return self.url("examverse_app", "app")

    @property
    def exam_url(self) -> str:
        return self.url("examverse_exam", "exam")

    @property
    def public_url(self) -> str:
        return self.url("examverse_public", "public")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LocalCluster:
    def __init__(self, bin_dir: Path) -> None:
        self.bin = bin_dir
        self.dir = Path(tempfile.mkdtemp(prefix="ev-pgtest-"))
        self.data = self.dir / "data"
        self.port = 0

    def _run(self, *args: str) -> None:
        # Output goes to a file, never a pipe: `pg_ctl start` hands its handles to the server process, so a pipe would
        # never reach EOF and subprocess.run would wait forever (seen on Windows).
        with open(self.dir / "ctl.txt", "a", encoding="utf-8") as out:
            subprocess.run(args, check=True, stdin=subprocess.DEVNULL, stdout=out, stderr=out, timeout=120)  # noqa: S603

    def start(self) -> None:
        self._run(
            str(self.bin / "initdb"), "-D", str(self.data), "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-locale"
        )
        for attempt in range(5):
            self.port = _free_port()
            try:
                self._run(
                    str(self.bin / "pg_ctl"),
                    "-D",
                    str(self.data),
                    "-l",
                    str(self.dir / "log.txt"),
                    "-w",
                    "-t",
                    "60",
                    "-o",
                    f"-p {self.port} -c listen_addresses=127.0.0.1 -c fsync=off -c full_page_writes=off",
                    "start",
                )
                return
            except subprocess.CalledProcessError:
                if attempt == 4:
                    log = (self.dir / "log.txt").read_text(encoding="utf-8", errors="replace")
                    raise RuntimeError(f"could not start test PostgreSQL:\n{log[-2000:]}") from None

    def stop(self) -> None:
        try:
            self._run(str(self.bin / "pg_ctl"), "-D", str(self.data), "-m", "immediate", "-w", "stop")
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)


async def _setup(admin_url: str, db_name: str) -> None:
    conn = await asyncpg.connect(admin_url)
    try:
        await conn.execute(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='examverse_owner') THEN "
            "CREATE ROLE examverse_owner LOGIN CREATEROLE PASSWORD 'owner'; END IF; END $$;"
        )
        await conn.execute(f'CREATE DATABASE "{db_name}" OWNER examverse_owner')
    finally:
        await conn.close()


async def _create_login_roles(admin_url_db: str) -> None:
    conn = await asyncpg.connect(admin_url_db)
    try:
        for user, pw, group in (
            ("examverse_app", "app", "app_rw"),
            ("examverse_exam", "exam", "app_exam"),
            ("examverse_public", "public", "app_public_ro"),
        ):
            await conn.execute(
                f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='{user}') THEN "  # noqa: S608 - constant names above
                f"CREATE ROLE {user} LOGIN PASSWORD '{pw}'; END IF; END $$;"
            )
            await conn.execute(f"GRANT {group} TO {user}")
    finally:
        await conn.close()


def run_alembic(db: TestDatabase, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "EXAMVERSE_MIGRATION_DATABASE_URL": db.owner_url}
    return subprocess.run(  # noqa: S603 - our own interpreter and alembic
        [sys.executable, "-m", "alembic", *args], cwd=API_DIR, env=env, check=True, capture_output=True, text=True
    )


class Harness:
    def __init__(self) -> None:
        self.cluster: LocalCluster | None = None
        self.db: TestDatabase | None = None

    def start(self) -> TestDatabase:
        admin = os.environ.get("EXAMVERSE_TEST_PG_ADMIN_URL")
        if admin is None:
            bin_dir = Path(os.environ.get("EXAMVERSE_PG_BIN", str(DEFAULT_BIN)))
            if not (bin_dir / "initdb").exists() and not (bin_dir / "initdb.exe").exists():
                raise RuntimeError(
                    "No PostgreSQL for tests: set EXAMVERSE_TEST_PG_ADMIN_URL or EXAMVERSE_PG_BIN "
                    f"(looked in {bin_dir})"
                )
            self.cluster = LocalCluster(bin_dir)
            self.cluster.start()
            admin = f"postgresql://postgres@127.0.0.1:{self.cluster.port}/postgres"
        parts = urlsplit(admin)
        name = f"examverse_test_{uuid.uuid4().hex[:8]}"
        asyncio.run(_setup(admin, name))
        self.db = TestDatabase(parts.hostname or "127.0.0.1", parts.port or 5432, name, admin)
        run_alembic(self.db, "upgrade", "head")
        asyncio.run(_create_login_roles(admin.rsplit("/", 1)[0] + "/" + name))
        return self.db

    def stop(self) -> None:
        if self.cluster is not None:
            self.cluster.stop()
        elif self.db is not None:

            async def _drop() -> None:
                conn = await asyncpg.connect(self.db.admin_url)  # type: ignore[union-attr]
                try:
                    await conn.execute(f'DROP DATABASE IF EXISTS "{self.db.name}" WITH (FORCE)')  # type: ignore[union-attr]
                finally:
                    await conn.close()

            asyncio.run(_drop())
