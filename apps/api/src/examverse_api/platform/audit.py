"""Append-only audit log with a SHA-256 hash chain (V16.4.2, SECURITY_MODEL T18).

Each row's hash covers its own fields and the previous row's hash. Inserts are serialised with a transaction-level
advisory lock so the chain stays linear. The database role cannot UPDATE/DELETE rows and a trigger blocks mutation.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.crypto import sha256
from examverse_api.core.ids import new_id, utcnow
from examverse_api.core.request_context import current_request_id
from examverse_api.platform.models import AuditLog

_AUDIT_LOCK_KEY = 0x45564155  # "EVAU": advisory lock id for the audit chain
_FORBIDDEN_KEYS = ("password", "token", "secret", "totp", "code", "evidence", "date_of_birth")


@dataclass(frozen=True)
class Actor:
    user_id: uuid.UUID | None
    role: str | None
    ip_hash: bytes | None = None


SYSTEM_ACTOR = Actor(user_id=None, role="SYSTEM")


def _scrub(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    clean: dict[str, Any] = {}
    for k, v in data.items():
        if any(f in k.lower() for f in _FORBIDDEN_KEYS):
            clean[k] = "[redacted]"
        elif isinstance(v, dict):
            clean[k] = _scrub(v)
        else:
            clean[k] = v
    return clean


def _canonical(
    *,
    row_id: uuid.UUID,
    occurred_at: datetime,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    request_id: str | None,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> bytes:
    doc = {
        "id": str(row_id),
        "occurred_at": occurred_at.isoformat(),
        "actor_user_id": str(actor.user_id) if actor.user_id else None,
        "actor_role": actor.role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id) if entity_id else None,
        "request_id": request_id,
        "before": before,
        "after": after,
    }
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def compute_row_hash(prev_hash: bytes | None, canonical: bytes) -> bytes:
    return sha256((prev_hash or b"") + canonical)


async def record(
    session: AsyncSession,
    *,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an audit row in the caller's transaction (commit together with the change it describes)."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _AUDIT_LOCK_KEY})
    prev = (
        await session.execute(select(AuditLog.row_hash).order_by(AuditLog.seq.desc()).limit(1))
    ).scalar_one_or_none()
    row_id = new_id()
    occurred_at = utcnow()
    request_id = current_request_id()
    before_s, after_s = _scrub(before), _scrub(after)
    canonical = _canonical(
        row_id=row_id,
        occurred_at=occurred_at,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        before=before_s,
        after=after_s,
    )
    row = AuditLog(
        id=row_id,
        occurred_at=occurred_at,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        before=before_s,
        after=after_s,
        ip_hash=actor.ip_hash,
        prev_hash=prev,
        row_hash=compute_row_hash(prev, canonical),
    )
    session.add(row)
    await session.flush()
    return row


async def verify_chain(session: AsyncSession, limit: int = 100_000) -> tuple[bool, int, uuid.UUID | None]:
    """Recompute the chain. Returns (ok, rows_checked, first_bad_row_id)."""
    rows = (await session.execute(select(AuditLog).order_by(AuditLog.seq.asc()).limit(limit))).scalars().all()
    prev: bytes | None = None
    for i, r in enumerate(rows):
        canonical = _canonical(
            row_id=r.id,
            occurred_at=r.occurred_at,
            actor=Actor(r.actor_user_id, r.actor_role),
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            request_id=r.request_id,
            before=r.before,
            after=r.after,
        )
        if r.prev_hash != prev or r.row_hash != compute_row_hash(prev, canonical):
            return False, i, r.id
        prev = r.row_hash
    return True, len(rows), None


async def list_entries(
    session: AsyncSession,
    *,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    before_seq: int | None = None,
    limit: int = 20,
) -> list[AuditLog]:
    """Newest first, filtered on indexed columns; `before_seq` continues a page."""
    stmt = select(AuditLog)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_user_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if occurred_from:
        stmt = stmt.where(AuditLog.occurred_at >= occurred_from)
    if occurred_to:
        stmt = stmt.where(AuditLog.occurred_at < occurred_to)
    if before_seq is not None:
        stmt = stmt.where(AuditLog.seq < before_seq)
    return list((await session.execute(stmt.order_by(AuditLog.seq.desc()).limit(limit))).scalars().all())
