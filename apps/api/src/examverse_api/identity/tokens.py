"""Access tokens: ES256 JWT, 10 minutes, algorithm allow-list, iss/aud/typ checks (V9.1, V9.2)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from examverse_api.core.config import Settings
from examverse_api.core.ids import utcnow

ALGORITHM = "ES256"


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID
    roles: tuple[str, ...]
    age_band: str
    amr: tuple[str, ...]


@lru_cache(maxsize=4)
def _keys(pem: str) -> tuple[ec.EllipticCurvePrivateKey, ec.EllipticCurvePublicKey]:
    key = serialization.load_pem_private_key(pem.encode("ascii"), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != "secp256r1":
        raise ValueError("JWT signing key must be an EC P-256 private key")
    return key, key.public_key()


def generate_private_key_pem() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode("ascii")


def issue_access_token(settings: Settings, claims: AccessClaims) -> str:
    private, _ = _keys(settings.jwt_private_key_pem.get_secret_value())
    now = utcnow()
    payload: dict[str, Any] = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": str(claims.user_id),
        "sid": str(claims.session_id),
        "roles": list(claims.roles),
        "age_band": claims.age_band,
        "amr": list(claims.amr),
        "typ": "access",
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.access_token_ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, private, algorithm=ALGORITHM, headers={"kid": settings.jwt_key_id})


def decode_access_token(settings: Settings, token: str) -> AccessClaims | None:
    _, public = _keys(settings.jwt_private_key_pem.get_secret_value())
    try:
        header = jwt.get_unverified_header(token)
        if header.get("kid") != settings.jwt_key_id or header.get("alg") != ALGORITHM:
            return None
        data = jwt.decode(
            token,
            public,
            algorithms=[ALGORITHM],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            leeway=10,
            options={"require": ["exp", "iat", "nbf", "sub", "aud", "iss"]},
        )
    except jwt.PyJWTError:
        return None
    if data.get("typ") != "access":
        return None
    try:
        return AccessClaims(
            user_id=uuid.UUID(data["sub"]),
            session_id=uuid.UUID(data["sid"]),
            roles=tuple(str(r) for r in data.get("roles", [])),
            age_band=str(data.get("age_band", "UNKNOWN")),
            amr=tuple(str(a) for a in data.get("amr", [])),
        )
    except (KeyError, ValueError):
        return None
