"""Rate limiting against a real Valkey (testing rules: real services, not fakes).

Runs when EXAMVERSE_TEST_VALKEY_URL is set (CI service container). There is no Valkey build for Windows, so on the
development machine these tests are skipped and reported as skipped (M1_PLAN deviations).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest

from examverse_api.core.errors import Problem
from examverse_api.core.ratelimit import InProcessCounter, Limiter, ValkeyCounter

VALKEY_URL = os.environ.get("EXAMVERSE_TEST_VALKEY_URL")
pytestmark = pytest.mark.skipif(not VALKEY_URL, reason="EXAMVERSE_TEST_VALKEY_URL not set (no local Valkey)")


@pytest.fixture
async def client() -> AsyncIterator[Any]:
    import valkey.asyncio as valkey_asyncio

    c = valkey_asyncio.from_url(VALKEY_URL)  # type: ignore[no-untyped-call]
    yield c
    await c.aclose()


async def test_counter_increments_and_keeps_first_expiry(client: Any) -> None:
    counter = ValkeyCounter(client)
    key = f"rl:test:{uuid.uuid4().hex}"
    assert await counter.hit(key, 60) == 1
    ttl_first = await client.ttl(key)
    assert 0 < ttl_first <= 60
    assert await counter.hit(key, 60) == 2
    assert await client.ttl(key) <= ttl_first  # NX: a later hit never extends the window


async def test_limiter_blocks_after_limit_with_real_valkey(client: Any) -> None:
    limiter = Limiter(primary=ValkeyCounter(client), fallback=InProcessCounter())
    ident = f"203.0.113.{uuid.uuid4().int % 250}"
    bucket = f"t{uuid.uuid4().hex[:8]}"
    for _ in range(3):
        await limiter.check(bucket, ident, 3, 60)
    with pytest.raises(Problem) as exc:
        await limiter.check(bucket, ident, 3, 60)
    assert exc.value.status == 429
    # Keys hold an HMAC of the identifier, never the raw IP.
    keys = [k.decode() async for k in client.scan_iter(f"rl:{bucket}:*")]
    assert keys and all(ident not in k for k in keys)
