"""Shared fixtures. Integration tests run against a real PostgreSQL 18 (see pgcluster.py) with the production
privilege model: migrations as the owner, the API as an `app_rw` member."""

from __future__ import annotations

import base64
import os
import re
import secrets
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pyotp
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tests.pgcluster import Harness, TestDatabase


def _key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


ORIGIN = "https://app.examverse.test"
BASE = "https://api.examverse.test"


def _base_env() -> None:
    from examverse_api.identity.tokens import generate_private_key_pem

    os.environ.update(
        {
            "EXAMVERSE_ENVIRONMENT": "test",
            "EXAMVERSE_JWT_PRIVATE_KEY_PEM": generate_private_key_pem(),
            "EXAMVERSE_JWT_KEY_ID": "test-1",
            "EXAMVERSE_DATA_ENCRYPTION_KEY": _key(),
            "EXAMVERSE_HMAC_KEY": _key(),
            # Fast hashing for tests only; production parameters are set in config defaults.
            "EXAMVERSE_ARGON2_TIME_COST": "1",
            "EXAMVERSE_ARGON2_MEMORY_KIB": "1024",
            "EXAMVERSE_PUBLIC_BASE_URL": ORIGIN,
            "EXAMVERSE_ALLOWED_ORIGINS": f'["{ORIGIN}"]',
            "EXAMVERSE_COOKIE_SECURE": "true",
            "EXAMVERSE_BREACHED_PASSWORD_CHECK": "off",
            "EXAMVERSE_ENABLE_DEV_ROUTES": "true",
        }
    )
    os.environ.pop("EXAMVERSE_VALKEY_URL", None)


_base_env()


def deployed_settings(environment: str = "production", **overrides: object) -> Any:
    """Settings that pass every staging/production guard; tests override one value to see a guard fire."""
    from examverse_api.core.config import Settings

    values: dict[str, object] = {
        "environment": environment,
        "jwt_key_id": "prod-1",
        "allowed_origins": ["https://examverse.example"],
        "public_base_url": "https://examverse.example",
        "valkey_url": "redis://valkey.invalid:6379/0",
        "breached_password_check": "hibp_range",
        "enable_dev_routes": False,
        "database_public_url": "postgresql+asyncpg://public:unused@db.invalid:5432/examverse",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


# A placeholder so pure unit tests can build Settings without a database.
os.environ.setdefault("EXAMVERSE_DATABASE_URL", "postgresql+asyncpg://unused:unused@127.0.0.1:1/unused")


@pytest.fixture(scope="session")
def pg() -> Iterator[TestDatabase]:
    harness = Harness()
    db = harness.start()
    os.environ["EXAMVERSE_DATABASE_URL"] = db.app_url
    os.environ["EXAMVERSE_DATABASE_PUBLIC_URL"] = db.public_url
    from examverse_api.core.config import get_settings

    get_settings.cache_clear()
    try:
        yield db
    finally:
        harness.stop()


@pytest.fixture(scope="session")
async def owner_engine(pg: TestDatabase) -> AsyncIterator[AsyncEngine]:
    """Owner connection for test setup only (e.g. granting a staff role). Never used by the code under test."""
    engine = create_async_engine(pg.owner_url, connect_args={"statement_cache_size": 0})
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
async def app(pg: TestDatabase) -> AsyncIterator[Any]:
    from examverse_api.core.config import get_settings
    from examverse_api.core.db import Database
    from examverse_api.main import create_app

    settings = get_settings()
    application = create_app(settings)
    application.state.db = Database(settings)
    yield application
    await application.state.db.dispose()


@pytest.fixture(autouse=True)
def _reset_process_state() -> None:
    from examverse_api.core.ratelimit import reset_limiter
    from examverse_api.platform.flags import clear_cache

    reset_limiter()
    clear_cache()


class Api:
    """httpx client that behaves like the web app: same-origin header and double-submit CSRF token."""

    def __init__(self, app: Any) -> None:
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE, headers={"Origin": ORIGIN})

    async def _csrf(self) -> str:
        token = self.http.cookies.get("__Host-ev_csrf")
        if token is None:
            r = await self.http.get("/api/v1/auth/csrf")
            assert r.status_code == 204, r.text
            token = self.http.cookies.get("__Host-ev_csrf")
        assert token
        return token

    async def get(self, url: str, **kw: Any) -> httpx.Response:
        return await self.http.get(url, **kw)

    async def send(self, method: str, url: str, json: Any = None, *, csrf: bool = True, **kw: Any) -> httpx.Response:
        headers = dict(kw.pop("headers", {}) or {})
        if csrf:
            headers["X-CSRF-Token"] = await self._csrf()
        return await self.http.request(method, url, json=json, headers=headers, **kw)

    async def post(self, url: str, json: Any = None, **kw: Any) -> httpx.Response:
        return await self.send("POST", url, json, **kw)

    async def patch(self, url: str, json: Any = None, **kw: Any) -> httpx.Response:
        return await self.send("PATCH", url, json, **kw)

    async def put(self, url: str, json: Any = None, **kw: Any) -> httpx.Response:
        return await self.send("PUT", url, json, **kw)

    async def aclose(self) -> None:
        await self.http.aclose()


@pytest.fixture
async def client(app: Any) -> AsyncIterator[Api]:
    api = Api(app)
    yield api
    await api.aclose()


@pytest.fixture
def make_client(app: Any) -> Iterator[Any]:
    made: list[Api] = []

    def _make() -> Api:
        api = Api(app)
        made.append(api)
        return api

    yield _make
    # Closing is best-effort; ASGITransport holds no sockets.
    for a in made:
        a.http.cookies.clear()


# ---- helpers ---------------------------------------------------------------------------------------------------------
PASSWORD = "correct horse battery staple 42"


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.test"


async def general_notice_id(api: Api) -> str:
    r = await api.get("/api/v1/consent/notices/current", params={"type": "GENERAL", "lang": "en"})
    assert r.status_code == 200, r.text
    return str(r.json()["data"]["id"])


async def mailbox(api: Api, to: str) -> list[dict[str, Any]]:
    r = await api.get("/api/v1/dev/mailbox", params={"to": to})
    assert r.status_code == 200, r.text
    return list(r.json()["data"])


def token_from(link: str) -> str:
    q = parse_qs(urlsplit(link).query)
    if "token" in q:
        return q["token"][0]
    return link.rstrip("/").rsplit("/", 1)[-1]


@dataclass
class Account:
    email: str
    password: str
    api: Api
    user_id: str = ""
    roles: list[str] = field(default_factory=list)
    totp_secret: str | None = None


async def register(
    api: Api,
    *,
    email: str | None = None,
    dob: str = "1995-06-15",
    account_type: str = "STUDENT",
    password: str = PASSWORD,
) -> httpx.Response:
    email = email or unique_email()
    body: dict[str, Any] = {
        "email": email,
        "password": password,
        "display_name": "Test Person",
        "date_of_birth": dob,
        "account_type": account_type,
        "consents": [],
    }
    if dob < "2008-01-01":  # adults give their own consent; minors never do
        body["consents"] = [{"purpose": "ACCOUNT", "notice_id": await general_notice_id(api)}]
    return await api.post("/api/v1/auth/register", body)


async def verify_latest(api: Api, email: str) -> None:
    mails = [m for m in await mailbox(api, email) if m["template_key"] == "verify_email"]
    assert mails, f"no verification email for {email}"
    r = await api.post("/api/v1/auth/verify-email", {"token": token_from(mails[0]["payload"]["link"])})
    assert r.status_code == 204, r.text


async def login(api: Api, email: str, password: str = PASSWORD, totp_code: str | None = None) -> httpx.Response:
    body: dict[str, Any] = {"email": email, "password": password}
    if totp_code:
        body["totp_code"] = totp_code
    return await api.post("/api/v1/auth/login", body)


async def adult(make_client: Any, *, account_type: str = "STUDENT") -> Account:
    api = make_client()
    email = unique_email(account_type.lower())
    r = await register(api, email=email, account_type=account_type)
    assert r.status_code == 202, r.text
    await verify_latest(api, email)
    r = await login(api, email)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return Account(email=email, password=PASSWORD, api=api, user_id=data["user"]["id"], roles=data["roles"])


async def grant_role(owner_engine: AsyncEngine, user_id: str, role: str) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO identity.user_roles (user_id, role_id) SELECT :u, id FROM identity.roles WHERE code = :r "
                "ON CONFLICT (user_id, role_id) DO UPDATE SET revoked_at = NULL"
            ),
            {"u": uuid.UUID(user_id), "r": role},
        )


async def admin_post(actor: Account, target_id: str, action: str, body: dict[str, Any]) -> Any:
    """An admin change as the UI sends it: the actor's password (re-auth) and the target's current version."""
    r = await actor.api.get("/api/v1/admin/users", params={"id": target_id})
    rows = r.json().get("data") if r.status_code == 200 else None
    version = rows[0]["version"] if rows else 1
    return await actor.api.post(
        f"/api/v1/admin/users/{target_id}/{action}", {"password": actor.password, "version": version, **body}
    )


async def enrol_totp(acc: Account) -> None:
    r = await acc.api.post("/api/v1/auth/totp/setup", {"password": acc.password})
    assert r.status_code == 200, r.text
    uri = r.json()["data"]["otpauth_uri"]
    secret = parse_qs(urlsplit(uri).query)["secret"][0]
    r = await acc.api.post("/api/v1/auth/totp/confirm", {"code": pyotp.TOTP(secret).now()})
    assert r.status_code == 204, r.text
    acc.totp_secret = secret


async def staff(make_client: Any, owner_engine: AsyncEngine, role: str, *, with_totp: bool = True) -> Account:
    acc = await adult(make_client)
    await grant_role(owner_engine, acc.user_id, role)
    # New sign-in so the session carries staff lifetimes; then enrol TOTP, which upgrades the session to MFA.
    acc.api.http.cookies.clear()
    r = await login(acc.api, acc.email)
    assert r.status_code == 200, r.text
    if with_totp:
        await enrol_totp(acc)
    acc.roles = r.json()["data"]["roles"]
    return acc


async def set_flag(owner_engine: AsyncEngine, key: str, enabled: bool) -> None:
    from examverse_api.platform.flags import clear_cache

    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE platform.feature_flags SET enabled = :e WHERE key = :k"), {"e": enabled, "k": key}
        )
    clear_cache()


def problem_code(r: httpx.Response) -> str:
    assert r.headers.get("content-type", "").startswith("application/problem+json"), (r.status_code, r.text)
    return str(r.json()["code"])


def api_routes(app: Any) -> list[tuple[str, str, Any]]:
    """Every effective (method, full path, APIRoute). FastAPI 0.168 keeps included routers nested, so `app.routes`
    alone does not list them; `iter_route_contexts` is the public way to walk them."""
    from fastapi.routing import APIRoute, iter_route_contexts

    out: list[tuple[str, str, Any]] = []
    for ctx in iter_route_contexts(app.routes):
        route = ctx.original_route
        if isinstance(route, APIRoute):
            out.extend((m, str(ctx.path), route) for m in sorted(ctx.methods or route.methods or set()))
    return out


SECRET_PATTERNS = [re.compile(p) for p in (r"BEGIN (EC )?PRIVATE KEY", r"argon2id\$", r"postgresql\+asyncpg://")]
