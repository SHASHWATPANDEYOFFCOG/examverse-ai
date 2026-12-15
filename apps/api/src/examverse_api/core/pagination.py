"""Opaque, signed keyset cursors (API_DOCUMENTATION §0: `?limit=` default 20, max 100; `?cursor=`).

A cursor is `base64url(json(position)).base64url(hmac)`. The HMAC stops clients from forging positions; the server
re-validates the decoded values against the query's sort keys, so a tampered or foreign cursor is a 400.
"""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Any

from fastapi import Query

from examverse_api.core.config import get_settings
from examverse_api.core.crypto import b64url_decode, b64url_encode, constant_time_equals, hmac_sha256
from examverse_api.core.errors import Problem

Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=400)]


def _key(scope: str) -> bytes:
    return b64url_decode(get_settings().hmac_key.get_secret_value()) + b"|cursor|" + scope.encode()


def encode_cursor(scope: str, position: dict[str, Any]) -> str:
    body = b64url_encode(json.dumps(position, separators=(",", ":"), sort_keys=True, default=str).encode())
    return f"{body}.{b64url_encode(hmac_sha256(_key(scope), body))}"


def decode_cursor(scope: str, cursor: str | None) -> dict[str, Any] | None:
    if cursor is None:
        return None
    body, _, sig = cursor.partition(".")
    if not body or not sig or not constant_time_equals(b64url_encode(hmac_sha256(_key(scope), body)), sig):
        raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.")
    try:
        value = json.loads(b64url_decode(body))
    except (ValueError, UnicodeDecodeError):
        raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.") from None
    if not isinstance(value, dict):
        raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.")
    return value


def cursor_id(position: dict[str, Any], field: str = "id") -> uuid.UUID:
    """A UUID position value from a decoded cursor; anything else is the same 400 as a forged cursor."""
    try:
        return uuid.UUID(str(position[field]))
    except (KeyError, ValueError):
        raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.") from None
