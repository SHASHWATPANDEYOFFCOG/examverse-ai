"""Small, vetted crypto helpers (V11): HMAC tokens, SHA-256 hashing, AES-256-GCM for secrets at rest."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_CIPHER_VERSION = b"v1"


def b64url_decode(value: str) -> bytes:
    pad = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + pad)


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def random_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256(value: str | bytes) -> bytes:
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(data).digest()


def hmac_sha256(key: bytes, value: str | bytes) -> bytes:
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hmac.new(key, data, hashlib.sha256).digest()


def constant_time_equals(a: str | bytes, b: str | bytes) -> bool:
    ab = a.encode() if isinstance(a, str) else a
    bb = b.encode() if isinstance(b, str) else b
    return hmac.compare_digest(ab, bb)


class SecretBox:
    """AES-256-GCM with a random 96-bit nonce; ciphertext = version || nonce || ct+tag (V11.3.2, V11.3.3)."""

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("data encryption key must be 32 bytes")
        self._aead = AESGCM(key)

    def encrypt(self, plaintext: bytes, associated_data: bytes) -> bytes:
        nonce = os.urandom(12)
        return _CIPHER_VERSION + nonce + self._aead.encrypt(nonce, plaintext, associated_data)

    def decrypt(self, blob: bytes, associated_data: bytes) -> bytes:
        if not blob.startswith(_CIPHER_VERSION):
            raise ValueError("unknown ciphertext version")
        nonce, ct = blob[2:14], blob[14:]
        return self._aead.decrypt(nonce, ct, associated_data)
