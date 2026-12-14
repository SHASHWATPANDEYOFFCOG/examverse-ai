"""Unit tests: CSRF tokens, rate limiter (incl. degraded mode), audit hashing/scrubbing, cursors, envelope."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from examverse_api.core.config import get_settings
from examverse_api.core.csrf import is_valid_csrf_token, issue_csrf_token
from examverse_api.core.errors import Problem
from examverse_api.core.pagination import decode_cursor, encode_cursor
from examverse_api.core.ratelimit import InProcessCounter, Limiter
from examverse_api.platform.audit import Actor, _canonical, _scrub, compute_row_hash


def test_csrf_token_signed() -> None:
    s = get_settings()
    t = issue_csrf_token(s)
    assert is_valid_csrf_token(t, s)
    nonce, _, sig = t.partition(".")
    assert not is_valid_csrf_token(f"{nonce}.{sig[:-1]}A" if not sig.endswith("A") else f"{nonce}.{sig[:-1]}B", s)
    assert not is_valid_csrf_token("nodot", s)
    assert not is_valid_csrf_token("a" * 300 + "." + sig, s)
    assert issue_csrf_token(s) != t


class _Down:
    async def hit(self, key: str, window_seconds: int) -> int:
        raise ConnectionError("valkey down")


async def test_limiter_blocks_after_limit() -> None:
    lim = Limiter(primary=None, fallback=InProcessCounter())
    for _ in range(3):
        await lim.check("b", "1.2.3.4", 3, 60)
    with pytest.raises(Problem) as e:
        await lim.check("b", "1.2.3.4", 3, 60)
    assert e.value.status == 429 and e.value.headers == {"Retry-After": "60"}
    await lim.check("b", "5.6.7.8", 3, 60)  # other identity unaffected
    await lim.check("other", "1.2.3.4", 3, 60)  # other bucket unaffected


async def test_limiter_degrades_to_stricter_local_limits() -> None:
    lim = Limiter(primary=_Down(), fallback=InProcessCounter())
    for _ in range(5):
        await lim.check("b", "ip", 10, 60)
    with pytest.raises(Problem):
        await lim.check("b", "ip", 10, 60)  # 10 * 0.5 = 5 while degraded


async def test_limiter_keys_do_not_contain_identifiers() -> None:
    counter = InProcessCounter()
    lim = Limiter(primary=None, fallback=counter)
    await lim.check("login-account", "person@example.test", 10, 60)
    assert all("person" not in k and "example" not in k for k in counter._data)


def test_audit_scrub_removes_secrets_recursively() -> None:
    out = _scrub({"password": "x", "nested": {"totp_code": "1", "ok": 1}, "reset_token": "t", "after": 2})
    assert out == {
        "password": "[redacted]",
        "nested": {"totp_code": "[redacted]", "ok": 1},
        "reset_token": "[redacted]",
        "after": 2,
    }


def test_audit_hash_chain_links_rows() -> None:
    a = Actor(uuid.uuid4(), "ADMIN")
    t = datetime(2026, 12, 14, tzinfo=UTC)
    c1 = _canonical(
        row_id=uuid.uuid4(),
        occurred_at=t,
        actor=a,
        action="x",
        entity_type="user",
        entity_id=None,
        request_id="r",
        before=None,
        after={"k": 1},
    )
    h1 = compute_row_hash(None, c1)
    h2 = compute_row_hash(h1, c1)
    assert h1 != h2 and len(h1) == 32
    c1b = _canonical(
        row_id=uuid.uuid4(),
        occurred_at=t,
        actor=a,
        action="y",
        entity_type="user",
        entity_id=None,
        request_id="r",
        before=None,
        after={"k": 1},
    )
    assert compute_row_hash(None, c1b) != h1


def test_cursor_round_trip_and_scope() -> None:
    c = encode_cursor("audit", {"seq": 42})
    assert decode_cursor("audit", c) == {"seq": 42}
    assert decode_cursor("audit", None) is None
    with pytest.raises(Problem):
        decode_cursor("admin-users", c)  # cursor from another list
    with pytest.raises(Problem):
        decode_cursor("audit", "bm90LWpzb24.sig")


def test_envelope_shape() -> None:
    from examverse_api.core.envelope import ok

    assert ok({"a": 1}).model_dump() == {"data": {"a": 1}, "meta": {}}
