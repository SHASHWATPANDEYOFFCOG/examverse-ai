"""Authorisation: every route declares a policy (V8.2.1), anonymous callers are refused, roles are enforced
server-side, staff MFA is mandatory, and object-level checks hide other users' data."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api, adult, api_routes, problem_code, staff

pytestmark = pytest.mark.integration

PUBLIC_ROUTES = {
    ("GET", "/api/v1/health/live"),
    ("GET", "/api/v1/health/ready"),
    ("GET", "/api/v1/auth/csrf"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/verify-email"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/password/forgot"),
    ("POST", "/api/v1/auth/password/reset"),
    ("GET", "/api/v1/consent/notices/current"),
    ("GET", "/api/v1/dev/mailbox"),  # mounted only in development/test (see test_dev_routes_absent_in_production)
}


def _policies(route: APIRoute) -> set[str]:
    found: set[str] = set()

    def walk(dep: Any) -> None:
        policy = getattr(dep.call, "__access_policy__", None)
        if policy:
            found.add(policy)
        for sub in dep.dependencies:
            walk(sub)

    walk(route.dependant)
    return found


def _routes(app: Any) -> list[tuple[str, str, APIRoute]]:
    return api_routes(app)


async def test_every_route_declares_exactly_one_policy(app: Any) -> None:
    problems = []
    routes = _routes(app)
    assert len(routes) >= 30, f"route walk found only {len(routes)} routes"
    for method, path, route in routes:
        p = _policies(route)
        if len(p) != 1:
            problems.append(f"{method} {path}: {sorted(p) or 'no policy'}")
        elif ("public" in p) != ((method, path) in PUBLIC_ROUTES):
            problems.append(f"{method} {path}: policy {p} does not match the public allow-list")
    assert not problems, "\n".join(problems)


async def test_anonymous_refused_on_every_protected_route(app: Any, client: Api) -> None:
    checked = 0
    for method, path, _ in _routes(app):
        if (method, path) in PUBLIC_ROUTES:
            continue
        url = (
            path.replace("{token}", "x" * 20)
            .replace("{user_id}", str(uuid.uuid4()))
            .replace("{session_id}", str(uuid.uuid4()))
            .replace("{key}", "some.flag")
        )
        r = await client.send(method, url, {})
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
        checked += 1
    assert checked >= 20


ADMIN_ONLY = [
    ("GET", "/api/v1/admin/users"),
    ("GET", "/api/v1/audit"),
    ("GET", "/api/v1/audit/verify"),
    ("GET", "/api/v1/admin/feature-flags"),
    ("GET", "/api/v1/admin/privacy-requests"),
    ("GET", "/api/v1/health/deps"),
]


@pytest.mark.parametrize("role", ["STUDENT", "GUARDIAN", "CONTENT_MANAGER", "QUESTION_REVIEWER"])
async def test_non_admin_roles_refused_on_admin_routes(role: str, make_client: Any, owner_engine: AsyncEngine) -> None:
    if role in ("STUDENT", "GUARDIAN"):
        acc = await adult(make_client, account_type=role)
    else:
        acc = await staff(make_client, owner_engine, role, with_totp=False)
    for method, path in ADMIN_ONLY:
        r = await acc.api.send(method, path)
        assert r.status_code == 403 and problem_code(r) == "forbidden", f"{role} {method} {path}"
    r = await acc.api.post(f"/api/v1/admin/users/{acc.user_id}/suspend", {"reason": "self test"})
    assert r.status_code == 403


async def test_admin_without_totp_is_refused(make_client: Any, owner_engine: AsyncEngine) -> None:
    acc = await staff(make_client, owner_engine, "ADMIN", with_totp=False)
    r = await acc.api.get("/api/v1/admin/users")
    assert r.status_code == 403 and problem_code(r) == "mfa_required"
    me = (await acc.api.get("/api/v1/auth/me")).json()["data"]
    assert me["requires_totp_setup"] is True and me["mfa_satisfied"] is False


async def test_admin_with_totp_is_allowed(make_client: Any, owner_engine: AsyncEngine) -> None:
    acc = await staff(make_client, owner_engine, "ADMIN")
    for method, path in ADMIN_ONLY:
        r = await acc.api.send(method, path)
        assert r.status_code == 200, f"{method} {path}: {r.text}"


async def test_role_revocation_applies_on_next_request(make_client: Any, owner_engine: AsyncEngine) -> None:
    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    ad = await staff(make_client, owner_engine, "ADMIN")
    assert (await ad.api.get("/api/v1/admin/users")).status_code == 200
    r = await sa.api.post(f"/api/v1/admin/users/{ad.user_id}/roles", {"role": "ADMIN", "action": "REVOKE"})
    assert r.status_code == 200, r.text
    assert "ADMIN" not in r.json()["data"]["roles"]
    # Role change revokes the target's sessions; the old access token is useless immediately.
    assert (await ad.api.get("/api/v1/admin/users")).status_code == 401


async def test_session_revoke_is_object_scoped(make_client: Any) -> None:
    a = await adult(make_client)
    b = await adult(make_client)
    b_sessions = (await b.api.get("/api/v1/users/me/sessions")).json()["data"]
    target = b_sessions[0]["id"]
    r = await a.api.post(f"/api/v1/users/me/sessions/{target}/revoke", {"password": a.password})
    assert r.status_code == 404  # not 403: no oracle for other users' ids
    assert (await b.api.get("/api/v1/users/me")).status_code == 200


async def test_session_revoke_needs_reauthentication(make_client: Any) -> None:
    a = await adult(make_client)
    sid = (await a.api.get("/api/v1/users/me/sessions")).json()["data"][0]["id"]
    r = await a.api.post(f"/api/v1/users/me/sessions/{sid}/revoke", {"password": "not my password"})
    assert r.status_code == 403 and problem_code(r) == "reauth_failed"


async def test_dev_routes_absent_in_production() -> None:
    from examverse_api.core.config import Settings
    from examverse_api.main import create_app

    prod = Settings(
        environment="production",
        jwt_key_id="prod-1",
        allowed_origins=["https://examverse.example"],
        public_base_url="https://examverse.example",
    )
    paths = {path for _, path, _ in api_routes(create_app(prod))}
    assert "/api/v1/auth/login" in paths  # the walk works
    assert not any(p.startswith("/api/v1/dev") for p in paths)
    assert "/api/openapi.json" not in {getattr(r, "path", "") for r in create_app(prod).routes}


async def test_exam_role_serves_no_identity_writes() -> None:
    from examverse_api.core.config import Settings
    from examverse_api.main import create_app

    exam = Settings(api_role="exam")
    paths = {path for _, path, _ in api_routes(create_app(exam))}
    assert paths == {"/api/v1/health/live", "/api/v1/health/ready", "/api/v1/health/deps"}
