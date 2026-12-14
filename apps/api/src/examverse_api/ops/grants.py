"""Grant database group roles to login users after migrations.

Migrations create the NOLOGIN group roles (app_rw, app_public_ro, app_exam, app_readonly_analytics); login users and
their passwords are created by operations (Compose init script, managed-database console). This command connects as
the migration owner and grants the groups, so it runs after `alembic upgrade head` in the deploy/migrate job.

    EXAMVERSE_MIGRATION_DATABASE_URL=postgresql+asyncpg://owner:...@host/db \
    EXAMVERSE_DB_LOGIN_GRANTS="examverse_app:app_rw,examverse_exam:app_exam" \
    python -m examverse_api.ops.grants
"""

from __future__ import annotations

import asyncio
import os
import re
import sys

import asyncpg

GROUPS = frozenset({"app_rw", "app_public_ro", "app_exam", "app_readonly_analytics"})
_IDENT = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def parse(spec: str) -> list[tuple[str, str]]:
    """'user:group,user:group' -> pairs. Names are identifiers only, groups from the fixed set (no SQL injection)."""
    pairs: list[tuple[str, str]] = []
    for item in filter(None, (p.strip() for p in spec.split(","))):
        user, sep, group = item.partition(":")
        if not sep or not _IDENT.fullmatch(user) or group not in GROUPS:
            raise ValueError(f"invalid grant {item!r}: expected login_user:group with group in {sorted(GROUPS)}")
        pairs.append((user, group))
    if not pairs:
        raise ValueError("no grants given")
    return pairs


def _asyncpg_url(url: str) -> str:
    return re.sub(r"^postgresql\+asyncpg://", "postgresql://", url)


async def apply(url: str, pairs: list[tuple[str, str]]) -> list[str]:
    conn = await asyncpg.connect(_asyncpg_url(url))
    done: list[str] = []
    try:
        for user, group in pairs:
            if not await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1 AND rolcanlogin", user):
                raise RuntimeError(f"login role {user!r} does not exist; create it before granting")
            # Identifiers are validated above and quoted here; GRANT cannot take bind parameters.
            await conn.execute(f'GRANT "{group}" TO "{user}"')
            done.append(f"{group} -> {user}")
    finally:
        await conn.close()
    return done


def main() -> int:
    url = os.environ.get("EXAMVERSE_MIGRATION_DATABASE_URL")
    if not url:
        print("EXAMVERSE_MIGRATION_DATABASE_URL is not set", file=sys.stderr)
        return 2
    pairs = parse(os.environ.get("EXAMVERSE_DB_LOGIN_GRANTS", ""))
    for line in asyncio.run(apply(url, pairs)):
        print(f"granted {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
