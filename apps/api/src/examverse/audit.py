"""Audit trail helper. Rows are append-only (enforced by a trigger)."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from examverse.models import AuditLog


def record(
    session: AsyncSession,
    actor: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: object | None = None,
    **detail: Any,
) -> None:
    session.add(
        AuditLog(
            actor_id=actor,
            action=action,
            entity=entity,
            entity_id=None if entity_id is None else str(entity_id),
            detail=detail,
        )
    )
