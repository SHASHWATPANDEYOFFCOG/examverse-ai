"""Rate limiting (V2.4.1, V6.3.1). Fixed-window counters in Valkey; if Valkey is unavailable an in-process
limiter with stricter limits takes over (SYSTEM_ARCHITECTURE §6). Keys contain HMAC-hashed identifiers only."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

import structlog
from fastapi import Request

from examverse_api.core.config import get_settings
from examverse_api.core.crypto import b64url_decode, b64url_encode, hmac_sha256
from examverse_api.core.errors import Problem

log = structlog.get_logger("examverse.ratelimit")


class CounterBackend(Protocol):
    async def hit(self, key: str, window_seconds: int) -> int: ...


class InProcessCounter:
    """Per-instance fixed window. Used in tests and as the fallback when Valkey is down."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()

    async def hit(self, key: str, window_seconds: int) -> int:
        now = time.monotonic()
        async with self._lock:
            count, reset_at = self._data.get(key, (0, now + window_seconds))
            if now >= reset_at:
                count, reset_at = 0, now + window_seconds
            count += 1
            self._data[key] = (count, reset_at)
            if len(self._data) > 100_000:  # bound memory
                self._data = {k: v for k, v in self._data.items() if v[1] > now}
            return count

    def clear(self) -> None:
        self._data.clear()


class ValkeyCounter:
    def __init__(self, client: object) -> None:
        self._client = client

    async def hit(self, key: str, window_seconds: int) -> int:
        pipe = self._client.pipeline()  # type: ignore[attr-defined]
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)
        count, _ = await pipe.execute()
        return int(count)


@dataclass
class Limiter:
    primary: CounterBackend | None
    fallback: InProcessCounter
    fallback_factor: float = 0.5  # stricter limits while degraded

    async def check(self, bucket: str, ident: str, limit: int, window_seconds: int) -> None:
        settings = get_settings()
        hashed = b64url_encode(hmac_sha256(b64url_decode(settings.hmac_key.get_secret_value()), ident))[:22]
        key = f"rl:{bucket}:{hashed}"
        effective = limit
        try:
            if self.primary is None:
                raise ConnectionError("no valkey configured")
            count = await self.primary.hit(key, window_seconds)
        except Exception:  # noqa: BLE001 - any backend failure degrades to the local limiter
            if self.primary is not None:
                log.warning("ratelimit_degraded", bucket=bucket)
            effective = max(1, int(limit * self.fallback_factor)) if self.primary is not None else limit
            count = await self.fallback.hit(key, window_seconds)
        if count > effective:
            raise Problem(
                429, "rate_limited", "Too many requests. Try again later.", headers={"Retry-After": str(window_seconds)}
            )


_limiter: Limiter | None = None


def get_limiter() -> Limiter:
    global _limiter
    if _limiter is None:
        settings = get_settings()
        primary: CounterBackend | None = None
        if settings.valkey_url is not None:
            import valkey.asyncio as valkey_asyncio  # local import: optional at runtime

            client = valkey_asyncio.from_url(settings.valkey_url.get_secret_value(), socket_timeout=0.2)  # type: ignore[no-untyped-call]
            primary = ValkeyCounter(client)
        _limiter = Limiter(primary=primary, fallback=InProcessCounter())
    return _limiter


def reset_limiter() -> None:
    global _limiter
    _limiter = None


def client_ip(request: Request) -> str:
    # Uvicorn runs with --proxy-headers and a trusted forwarded-allow-ips list, so client.host is the real client.
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, limit: int, window_seconds: int) -> Callable[[Request], Awaitable[None]]:
    """Dependency factory: limit per client IP for one bucket."""

    async def _dep(request: Request) -> None:
        await get_limiter().check(
            bucket, client_ip(request), limit * get_settings().rate_limit_multiplier, window_seconds
        )

    return _dep
