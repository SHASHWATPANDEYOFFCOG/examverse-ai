"""Idempotency-Key on non-idempotent writes: replay, conflict, scoping, expiry, concurrency."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from examverse_api.identity import consent
from tests.conftest import (
    Account,
    adult,
    login,
    problem_code,
    register,
    set_flag,
    unique_email,
    verify_latest,
)

DSR = "/api/v1/users/me/privacy-requests"


def _key() -> str:
    return str(uuid.uuid4())


async def _dsr_count(owner_engine: AsyncEngine, user_id: str) -> int:
    async with owner_engine.connect() as conn:
        n = await conn.scalar(
            text("SELECT count(*) FROM identity.data_subject_requests WHERE user_id = :u"), {"u": user_id}
        )
    return int(n or 0)


async def test_same_key_and_body_replays_the_first_response(make_client: Any, owner_engine: AsyncEngine) -> None:
    acc = await adult(make_client)
    key = _key()
    first = await acc.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key})
    assert first.status_code == 201, first.text
    again = await acc.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key})
    assert again.status_code == 201
    assert again.json() == first.json()
    assert again.headers.get("idempotency-replayed") == "true"
    assert "idempotency-replayed" not in first.headers
    assert await _dsr_count(owner_engine, acc.user_id) == 1


async def test_same_key_with_a_different_body_is_refused(make_client: Any, owner_engine: AsyncEngine) -> None:
    acc = await adult(make_client)
    key = _key()
    assert (await acc.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key})).status_code == 201
    r = await acc.api.post(DSR, {"request_type": "ERASURE"}, headers={"Idempotency-Key": key})
    assert r.status_code == 422 and problem_code(r) == "idempotency_key_reuse"
    assert await _dsr_count(owner_engine, acc.user_id) == 1


async def test_keys_are_scoped_to_the_caller(make_client: Any, owner_engine: AsyncEngine) -> None:
    a, b = await adult(make_client), await adult(make_client)
    key = _key()
    ra = await a.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key})
    rb = await b.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key})
    assert ra.status_code == rb.status_code == 201
    assert ra.json()["data"]["id"] != rb.json()["data"]["id"]
    assert "idempotency-replayed" not in rb.headers


async def test_without_a_key_each_request_is_new(make_client: Any, owner_engine: AsyncEngine) -> None:
    acc = await adult(make_client)
    for _ in range(2):
        assert (await acc.api.post(DSR, {"request_type": "ACCESS"})).status_code == 201
    assert await _dsr_count(owner_engine, acc.user_id) == 2


@pytest.mark.parametrize("bad", ["short", "x" * 65, "has space in it 123", "semi;colon-0123456789"])
async def test_malformed_keys_are_refused(make_client: Any, bad: str) -> None:
    acc = await adult(make_client)
    r = await acc.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": bad})
    assert r.status_code == 400 and problem_code(r) == "invalid_idempotency_key"


async def test_an_expired_key_starts_a_new_request(make_client: Any, owner_engine: AsyncEngine) -> None:
    acc = await adult(make_client)
    key = _key()
    assert (await acc.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key})).status_code == 201
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE platform.idempotency_keys SET expires_at = now() - interval '1 second' WHERE key = :k"),
            {"k": key},
        )
    r = await acc.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key})
    assert r.status_code == 201 and "idempotency-replayed" not in r.headers
    assert await _dsr_count(owner_engine, acc.user_id) == 2


async def test_concurrent_requests_with_one_key_write_once(
    make_client: Any, owner_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    acc = await adult(make_client)
    key = _key()
    # Hold the first request inside its (uncommitted) write so the others arrive while it is in flight.
    original = consent.create_privacy_request
    calls = 0

    async def slow_first(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(0.5)
        return await original(*args, **kwargs)

    monkeypatch.setattr(consent, "create_privacy_request", slow_first)
    results = await asyncio.gather(
        *(acc.api.post(DSR, {"request_type": "ACCESS"}, headers={"Idempotency-Key": key}) for _ in range(4))
    )
    assert [r.status_code for r in results] == [201] * 4
    assert len({r.json()["data"]["id"] for r in results}) == 1
    assert sum(r.headers.get("idempotency-replayed") == "true" for r in results) == 3
    assert calls == 1, "the waiting requests replayed instead of writing"
    assert await _dsr_count(owner_engine, acc.user_id) == 1


async def test_a_failed_request_stores_nothing(make_client: Any, owner_engine: AsyncEngine) -> None:
    # An adult does not need a guardian invitation: 409, and the key stays unused.
    acc = await adult(make_client)
    key = _key()
    body = {"contact_email": unique_email("guardian"), "relationship": "PARENT"}
    r = await acc.api.post("/api/v1/consent/guardian-invites", body, headers={"Idempotency-Key": key})
    assert r.status_code in (403, 409), r.text
    async with owner_engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM platform.idempotency_keys WHERE key = :k"), {"k": key}) == 0


@pytest.fixture
async def minors_enabled(owner_engine: AsyncEngine) -> AsyncIterator[None]:
    await set_flag(owner_engine, "identity.minor_registration.enabled", True)
    yield
    await set_flag(owner_engine, "identity.minor_registration.enabled", False)


async def test_guardian_invite_replay_sends_one_invitation(
    make_client: Any, owner_engine: AsyncEngine, minors_enabled: None
) -> None:
    api = make_client()
    email = unique_email("minor")
    assert (await register(api, email=email, dob=date(date.today().year - 15, 1, 10).isoformat())).status_code == 202
    await verify_latest(api, email)
    minor = Account(email=email, password="", api=api, user_id=(await login(api, email)).json()["data"]["user"]["id"])
    key, guardian_email = _key(), unique_email("guardian")
    body = {"contact_email": guardian_email, "relationship": "PARENT"}
    first = await minor.api.post("/api/v1/consent/guardian-invites", body, headers={"Idempotency-Key": key})
    again = await minor.api.post("/api/v1/consent/guardian-invites", body, headers={"Idempotency-Key": key})
    assert first.status_code == again.status_code == 201, first.text
    assert again.json() == first.json()
    async with owner_engine.connect() as conn:
        invites = await conn.scalar(
            text("SELECT count(*) FROM identity.guardians WHERE child_user_id = :u"), {"u": minor.user_id}
        )
        mails = await conn.scalar(
            text("SELECT count(*) FROM platform.notifications WHERE user_id = :u AND template_key = 'guardian_invite'"),
            {"u": minor.user_id},
        )
    assert invites == 1 and mails == 1


async def test_retried_consent_withdrawal_records_one_withdrawal(make_client: Any, owner_engine: AsyncEngine) -> None:
    acc = await adult(make_client)
    key = _key()
    body = {"purpose": "EMAIL_UPDATES"}
    first = await acc.api.post("/api/v1/consent/withdraw", body, headers={"Idempotency-Key": key})
    assert first.status_code == 200, first.text
    again = await acc.api.post("/api/v1/consent/withdraw", body, headers={"Idempotency-Key": key})
    assert again.status_code == 200 and again.json() == first.json()
    assert again.headers.get("idempotency-replayed") == "true"
    async with owner_engine.connect() as conn:
        n = await conn.scalar(
            text(
                "SELECT count(*) FROM identity.consent_records "
                "WHERE data_principal_user_id = :u AND purpose = 'EMAIL_UPDATES' AND action = 'WITHDRAW'"
            ),
            {"u": acc.user_id},
        )
    assert n == 1
