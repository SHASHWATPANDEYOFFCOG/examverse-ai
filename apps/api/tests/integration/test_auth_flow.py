"""Registration, verification, login, refresh rotation and reuse detection, logout, password reset, lockout."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import (
    PASSWORD,
    Api,
    adult,
    login,
    mailbox,
    problem_code,
    register,
    token_from,
    unique_email,
    verify_latest,
)

pytestmark = pytest.mark.integration


async def test_health_live_and_ready(client: Api) -> None:
    assert (await client.get("/api/v1/health/live")).json() == {"status": "ok"}
    r = await client.get("/api/v1/health/ready")
    assert r.status_code == 200 and r.json() == {"status": "ready"}


async def test_register_verify_login_me(client: Api) -> None:
    email = unique_email()
    r = await register(client, email=email)
    assert r.status_code == 202
    assert r.json() == {"data": {"status": "check_email"}, "meta": {}}

    # Not verified yet: login works but the account is PENDING_EMAIL, so active-only routes are refused.
    r = await login(client, email)
    assert r.status_code == 200
    assert r.json()["data"]["user"]["account_state"] == "PENDING_EMAIL"
    r = await client.get("/api/v1/users/me")
    assert r.status_code == 403 and problem_code(r) == "account_state_forbids"

    await verify_latest(client, email)
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 200
    me = r.json()["data"]
    assert me["user"]["account_state"] == "ACTIVE" and me["user"]["email_verified"] is True
    assert me["roles"] == ["STUDENT"] and me["requires_totp_setup"] is False
    assert "date_of_birth" not in me["user"]


async def test_register_is_not_an_enumeration_oracle(client: Api) -> None:
    email = unique_email()
    first = await register(client, email=email)
    second = await register(client, email=email)
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    templates = [m["template_key"] for m in await mailbox(client, email)]
    assert "account_exists" in templates and templates.count("verify_email") == 1


async def test_cookies_are_host_prefixed_httponly(client: Api) -> None:
    email = unique_email()
    await register(client, email=email)
    await verify_latest(client, email)
    r = await login(client, email)
    cookies = r.headers.get_list("set-cookie")
    at = next(c for c in cookies if c.startswith("__Host-ev_at="))
    rt = next(c for c in cookies if c.startswith("__Host-ev_rt="))
    for c in (at, rt):
        low = c.lower()
        assert "httponly" in low and "secure" in low and "path=/" in low and "domain=" not in low
    assert "samesite=strict" in rt.lower() and "samesite=lax" in at.lower()


async def test_wrong_password_same_error_as_unknown_email(client: Api) -> None:
    acc_email = unique_email()
    await register(client, email=acc_email)
    a = await login(client, acc_email, "wrong password here")
    b = await login(client, unique_email(), "wrong password here")
    assert a.status_code == b.status_code == 401
    assert problem_code(a) == problem_code(b) == "invalid_credentials"
    assert a.json()["detail"] == b.json()["detail"]


async def test_refresh_rotates_and_reuse_revokes_family(make_client: Any) -> None:
    acc = await adult(make_client)
    old_rt = acc.api.http.cookies.get("__Host-ev_rt")
    r = await acc.api.post("/api/v1/auth/refresh")
    assert r.status_code == 204
    new_rt = acc.api.http.cookies.get("__Host-ev_rt")
    assert new_rt and new_rt != old_rt
    assert (await acc.api.get("/api/v1/users/me")).status_code == 200

    # An attacker replays the old refresh token: the whole session is revoked.
    thief = make_client()
    thief.http.cookies.set("__Host-ev_rt", old_rt, domain="api.examverse.test", path="/")
    r = await thief.post("/api/v1/auth/refresh")
    assert r.status_code == 401 and problem_code(r) == "session_revoked"
    assert any(c.startswith("__Host-ev_rt=") and "max-age=0" in c.lower() for c in r.headers.get_list("set-cookie"))

    # The legitimate user's session is now dead too, immediately (session checked on every request).
    r = await acc.api.get("/api/v1/users/me")
    assert r.status_code == 401
    r = await acc.api.post("/api/v1/auth/refresh")
    assert r.status_code == 401


async def test_failed_refresh_keeps_the_csrf_cookie(make_client: Any) -> None:
    # A signed-out page probes /auth/me, gets 401 and tries a refresh, while the same page may be sending a write (the
    # email-verification link does this). The failed refresh must not delete the CSRF cookie under that write.
    anon = make_client()
    r = await anon.post("/api/v1/auth/refresh")
    assert r.status_code == 401 and problem_code(r) == "unauthenticated"
    cleared = [c.split("=", 1)[0] for c in r.headers.get_list("set-cookie") if "max-age=0" in c.lower()]
    assert "__Host-ev_at" in cleared and "__Host-ev_rt" in cleared
    assert "__Host-ev_csrf" not in cleared
    assert anon.http.cookies.get("__Host-ev_csrf")
    r = await anon.post("/api/v1/auth/password/forgot", {"email": unique_email()})
    assert r.status_code == 202


async def test_logout_revokes_session(make_client: Any) -> None:
    acc = await adult(make_client)
    at = acc.api.http.cookies.get("__Host-ev_at")
    r = await acc.api.post("/api/v1/auth/logout")
    assert r.status_code == 204
    assert r.headers.get("clear-site-data") == '"cache", "storage"'
    # Even a stolen copy of the access token stops working: the session row is revoked.
    other = make_client()
    other.http.cookies.set("__Host-ev_at", at, domain="api.examverse.test", path="/")
    assert (await other.get("/api/v1/users/me")).status_code == 401


async def test_password_reset_single_use_and_revokes_sessions(make_client: Any) -> None:
    acc = await adult(make_client)
    anon = make_client()
    r = await anon.post("/api/v1/auth/password/forgot", {"email": acc.email})
    assert r.status_code == 202
    unknown = await anon.post("/api/v1/auth/password/forgot", {"email": unique_email()})
    assert unknown.status_code == 202 and unknown.json() == r.json()

    link = next(m for m in await mailbox(anon, acc.email) if m["template_key"] == "reset_password")["payload"]["link"]
    token = token_from(link)
    new_pw = "a completely new passphrase 77"
    r = await anon.post("/api/v1/auth/password/reset", {"token": token, "new_password": new_pw})
    assert r.status_code == 204
    r = await anon.post("/api/v1/auth/password/reset", {"token": token, "new_password": "yet another passphrase 88"})
    assert r.status_code == 400 and problem_code(r) == "invalid_token"

    assert (await acc.api.get("/api/v1/users/me")).status_code == 401  # old session revoked
    assert (await login(anon, acc.email, PASSWORD)).status_code == 401
    assert (await login(anon, acc.email, new_pw)).status_code == 200


async def test_weak_and_common_passwords_rejected(client: Api) -> None:
    for pw in ("short", "password123", "qwertyuiop"):
        r = await register(client, password=pw)
        assert r.status_code == 422 and problem_code(r) == "weak_password", pw


async def test_lockout_after_repeated_failures(client: Api, owner_engine: AsyncEngine) -> None:
    email = unique_email()
    await register(client, email=email)
    for _ in range(5):
        assert (await login(client, email, "not the password")).status_code == 401
    r = await login(client, email)  # correct password, but locked
    assert r.status_code == 429 and problem_code(r) == "too_many_attempts"
    assert int(r.headers["retry-after"]) >= 1
    async with owner_engine.begin() as conn:
        actions = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM platform.audit_logs a JOIN identity.users u ON u.id = a.entity_id "
                    "WHERE u.email = :e AND a.action = 'auth.login_failed'"
                ),
                {"e": email},
            )
        ).scalar_one()
    assert actions == 5


async def test_csrf_required_for_writes(make_client: Any) -> None:
    acc = await adult(make_client)
    r = await acc.api.post("/api/v1/auth/logout", csrf=False)
    assert r.status_code == 403 and problem_code(r) == "csrf_failed"
    r = await acc.api.http.post(
        "/api/v1/auth/logout", headers={"Origin": "https://evil.example", "X-CSRF-Token": await acc.api._csrf()}
    )
    assert r.status_code == 403 and problem_code(r) == "csrf_failed"
    r = await acc.api.post("/api/v1/auth/logout", csrf=False, headers={"X-CSRF-Token": "forged.value"})
    assert r.status_code == 403 and problem_code(r) == "csrf_failed"
    # Header and cookie both forged to the same value: the HMAC check still rejects it.
    acc.api.http.cookies.set("__Host-ev_csrf", "forged.value", domain="api.examverse.test", path="/")
    r = await acc.api.post("/api/v1/auth/logout", csrf=False, headers={"X-CSRF-Token": "forged.value"})
    assert r.status_code == 403 and problem_code(r) == "csrf_failed"
    assert (await acc.api.get("/api/v1/users/me")).status_code == 200  # still signed in


async def test_security_headers_and_problem_format(client: Api) -> None:
    r = await client.get("/api/v1/users/me")
    assert r.status_code == 401
    body = r.json()
    assert body["type"] == "/problems/unauthenticated" and body["status"] == 401 and body["request_id"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-request-id"] == body["request_id"]


async def test_unknown_fields_rejected(client: Api) -> None:
    r = await client.post("/api/v1/auth/login", {"email": unique_email(), "password": "x" * 10, "is_admin": True})
    assert r.status_code == 422 and problem_code(r) == "validation_failed"
