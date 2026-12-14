"""Stateless signed tokens for email verification and password reset.

A token is `b64url(json payload).b64url(hmac)`. It is bound to the state it acts on (the email being verified or the
current password hash), so it becomes unusable once that state changes — a reset token works once (V6.4.3)."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass

from examverse_api.core.config import Settings
from examverse_api.core.crypto import b64url_decode, b64url_encode, constant_time_equals, hmac_sha256, sha256


@dataclass(frozen=True)
class SignedClaims:
    purpose: str
    user_id: uuid.UUID
    binding: str


def binding_of(value: str | None) -> str:
    return b64url_encode(sha256(value or "")[:16])


def _key(settings: Settings) -> bytes:
    return b64url_decode(settings.hmac_key.get_secret_value()) + b"|signed-token"


def make(settings: Settings, *, purpose: str, user_id: uuid.UUID, binding: str, ttl_seconds: int) -> str:
    payload = {"p": purpose, "u": str(user_id), "b": binding, "e": int(time.time()) + ttl_seconds}
    body = b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{b64url_encode(hmac_sha256(_key(settings), body))}"


def read(settings: Settings, token: str, *, purpose: str) -> SignedClaims | None:
    body, _, sig = token.partition(".")
    if not body or not sig:
        return None
    if not constant_time_equals(b64url_encode(hmac_sha256(_key(settings), body)), sig):
        return None
    try:
        data = json.loads(b64url_decode(body))
        if data["p"] != purpose or int(data["e"]) < int(time.time()):
            return None
        return SignedClaims(purpose=data["p"], user_id=uuid.UUID(data["u"]), binding=str(data["b"]))
    except (ValueError, KeyError, TypeError):
        return None
