"""TOTP (RFC 6238) for staff (V6.5). Seeds are random, encrypted at rest with AES-256-GCM and bound to the user id;
each time step can be used once (replay prevention via `totp_last_step`)."""

from __future__ import annotations

import time
import uuid

import pyotp

from examverse_api.core.config import Settings
from examverse_api.core.crypto import SecretBox, b64url_decode

ISSUER = "ExamVerse AI"
STEP_SECONDS = 30


def _box(settings: Settings) -> SecretBox:
    return SecretBox(b64url_decode(settings.data_encryption_key.get_secret_value()))


def new_secret() -> str:
    return pyotp.random_base32(length=32)


def encrypt_secret(settings: Settings, user_id: uuid.UUID, secret: str) -> bytes:
    return _box(settings).encrypt(secret.encode("ascii"), user_id.bytes)


def decrypt_secret(settings: Settings, user_id: uuid.UUID, blob: bytes) -> str:
    return _box(settings).decrypt(blob, user_id.bytes).decode("ascii")


def provisioning_uri(secret: str, account_label: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account_label, issuer_name=ISSUER)


def verify(secret: str, code: str, last_step: int | None, now: float | None = None) -> int | None:
    """Return the matched time step if `code` is valid for the current step ±1 and newer than `last_step`."""
    if not code.isdigit() or len(code) != 6:
        return None
    t = time.time() if now is None else now
    totp = pyotp.TOTP(secret)
    current = int(t // STEP_SECONDS)
    for step in (current - 1, current, current + 1):
        if last_step is not None and step <= last_step:
            continue
        if pyotp.utils.strings_equal(totp.at(step * STEP_SECONDS), code):
            return step
    return None
