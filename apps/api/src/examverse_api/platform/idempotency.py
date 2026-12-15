"""Idempotency-Key handling for non-idempotent writes (backend rules; API_DOCUMENTATION §1).

Usage in a route, inside the route's single transaction:

    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim                      # the stored response of the first request with this key
    ...                                   # the write (flush, no commit)
    out = ok(...)
    await idempotency.complete(db, claim, 201, out)
    await db.commit()                     # the write and its stored response commit together

- No header: the request runs normally (the key is accepted, not required, on M1 endpoints).
- Same caller, route and key with the same body: the stored response is replayed with `Idempotency-Replayed: true`.
- Same key with a different body: 422 `idempotency_key_reuse`.
- Concurrent requests with one key are serialised by a transaction-scoped advisory lock, so the second one waits for
  the first to commit and then replays it. A failed request stores nothing (its transaction rolls back).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from fastapi import Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.crypto import sha256
from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.core.middleware import route_template
from examverse_api.platform.models import IdempotencyKey

HEADER = "Idempotency-Key"
REPLAYED_HEADER = "Idempotency-Replayed"
KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{16,64}")
TTL = timedelta(hours=48)


@dataclass(frozen=True)
class Claim:
    scope: str
    route: str
    key: str
    request_hash: bytes


def _hash(payload: Any) -> bytes:
    canonical = json.dumps(jsonable_encoder(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(canonical)


def _lock_key(scope: str, route: str, key: str) -> int:
    # Signed 64-bit advisory lock id derived from the triple.
    return int.from_bytes(sha256(f"idem|{scope}|{route}|{key}")[:8], "big", signed=True)


async def begin(db: AsyncSession, request: Request, *, scope: str, payload: Any) -> Claim | Response | None:
    key = request.headers.get(HEADER)
    if key is None:
        return None
    if not KEY_PATTERN.fullmatch(key):
        raise Problem(
            400,
            "invalid_idempotency_key",
            "Idempotency-Key must be 16 to 64 letters, digits, '-' or '_' (a UUID works).",
        )
    route = f"{request.method} {route_template(request.scope)}"
    request_hash = _hash(payload)
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _lock_key(scope, route, key)})
    row = (
        await db.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.scope == scope, IdempotencyKey.route == route, IdempotencyKey.key == key
            )
        )
    ).scalar_one_or_none()
    if row is not None and row.expires_at > utcnow():
        if row.request_hash != request_hash:
            raise Problem(
                422,
                "idempotency_key_reuse",
                "This Idempotency-Key was already used with a different request. Use a new key.",
            )
        return JSONResponse(row.response_body, status_code=row.status_code, headers={REPLAYED_HEADER: "true"})
    if row is not None:  # expired: the key may be used again
        await db.execute(
            delete(IdempotencyKey).where(
                IdempotencyKey.scope == scope, IdempotencyKey.route == route, IdempotencyKey.key == key
            )
        )
    return Claim(scope=scope, route=route, key=key, request_hash=request_hash)


async def complete(db: AsyncSession, claim: Claim | None, status_code: int, body: Any) -> None:
    """Store the response in the caller's transaction; commit it together with the write it describes."""
    if claim is None:
        return
    db.add(
        IdempotencyKey(
            scope=claim.scope,
            route=claim.route,
            key=claim.key,
            request_hash=claim.request_hash,
            status_code=status_code,
            response_body=jsonable_encoder(body),
            expires_at=utcnow() + TTL,
        )
    )
    await db.flush()
