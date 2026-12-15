"""Rights reads for public pages. `public_sources` reads `rights.v_public_sources`, the only rights relation the
public pool can see: names, attribution and licence of cleared sources, never contact details or evidence keys."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class PublicSource:
    id: uuid.UUID
    kind: str
    name: str
    attribution_text: str | None
    licence_name: str | None
    licence_url: str | None
    is_demo: bool


async def public_sources(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, PublicSource]:
    if not ids:
        return {}
    rows = await db.execute(
        text(
            "SELECT id, source_kind, name, attribution_text, licence_name, licence_url, is_demo "
            "FROM rights.v_public_sources WHERE id = ANY(:ids)"
        ),
        {"ids": list(ids)},
    )
    return {r[0]: PublicSource(*r) for r in rows.all()}
