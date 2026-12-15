"""The ORM maps exactly the columns the migrations create, for every mapped table. Migrations are the source of
truth for constraints; this catches a model that reads or writes a column the database does not have (or misses one)."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from examverse_api.catalogue import models as _catalogue  # noqa: F401 - register tables
from examverse_api.core.db import Base
from examverse_api.identity import models as _identity  # noqa: F401
from examverse_api.platform import models as _platform  # noqa: F401
from examverse_api.questions import models as _questions  # noqa: F401
from examverse_api.rights import models as _rights  # noqa: F401
from examverse_api.syllabus import models as _syllabus  # noqa: F401

pytestmark = pytest.mark.integration

NEW_IN_M2 = {"catalogue", "syllabus", "questions", "rights"}


async def test_every_mapped_table_matches_the_database(owner_engine: AsyncEngine) -> None:
    tables = list(Base.metadata.tables.values())
    assert {t.schema for t in tables} >= NEW_IN_M2 | {"identity", "platform"}
    problems: list[str] = []
    async with owner_engine.connect() as conn:
        for table in tables:
            rows = await conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_schema = :s AND table_name = :t"),
                {"s": table.schema, "t": table.name},
            )
            in_db = {r[0] for r in rows}
            mapped = {c.name for c in table.columns}
            if not in_db:
                problems.append(f"{table.fullname}: no such table")
            elif mapped != in_db:
                extra, missing = sorted(mapped - in_db), sorted(in_db - mapped)
                problems.append(f"{table.fullname}: only in model {extra}, only in database {missing}")
    assert not problems, "\n".join(problems)


async def test_every_m2_table_is_mapped(owner_engine: AsyncEngine) -> None:
    async with owner_engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT table_schema || '.' || table_name FROM information_schema.tables "
                "WHERE table_schema = ANY(:s) AND table_type = 'BASE TABLE'"
            ),
            {"s": sorted(NEW_IN_M2)},
        )
        in_db = {r[0] for r in rows}
    assert in_db == {t.fullname for t in Base.metadata.tables.values() if t.schema in NEW_IN_M2}
