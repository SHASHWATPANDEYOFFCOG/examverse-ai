"""Small helpers shared by staff write routes: optimistic concurrency, constraint violations as 409, and JSON-safe
snapshots for the audit log."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Protocol

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.errors import Problem


class Versioned(Protocol):
    version: int


def check_version(obj: Versioned, expected: int) -> None:
    """Every update names the version it was based on; a stale one changes nothing (backend rules)."""
    if obj.version != expected:
        raise Problem(409, "version_conflict", "Someone else changed this first. Reload and try again.")


def bump(obj: Versioned) -> None:
    obj.version += 1


async def flush_or_conflict(db: AsyncSession, detail: str) -> None:
    """Flush, turning a unique/check/foreign-key violation into 409 with a safe message (never the SQL)."""
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Problem(409, "conflict", detail) from None


def _plain(value: Any) -> Any:
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def snapshot(obj: Any, fields: list[str] | tuple[str, ...]) -> dict[str, Any]:
    return {f: _plain(getattr(obj, f)) for f in fields}


def apply(obj: Any, values: dict[str, Any]) -> dict[str, Any]:
    """Set the given attributes; returns the ones that actually changed (field -> new value)."""
    changed: dict[str, Any] = {}
    for field, value in values.items():
        if getattr(obj, field) != value:
            setattr(obj, field, value)
            changed[field] = _plain(value)
    return changed
