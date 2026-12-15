"""Authorisation: every route declares a policy (V8.2.1), anonymous callers are refused, roles are enforced
server-side, staff MFA is mandatory, and object-level checks hide other users' data."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api, admin_post, adult, api_routes, problem_code, staff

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
    # Public content (M2): rights-filtered, served through the app_public_ro pool (test_public_content_uses_public_pool)
    ("GET", "/api/v1/exams"),
    ("GET", "/api/v1/exams/{slug}"),
    ("GET", "/api/v1/exams/{slug}/papers"),
    ("GET", "/api/v1/syllabi/{syllabus_id}"),
    ("GET", "/api/v1/questions"),
    ("GET", "/api/v1/questions/{question_id}"),
}
# Public routes that read no rights-bearing content and may use the read-write pool (identity flows, health).
PUBLIC_RW_ROUTES = {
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
    ("GET", "/api/v1/dev/mailbox"),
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


def _pools(route: APIRoute) -> set[str]:
    """Pools the route reads data through. The authentication dependency is skipped: it loads the caller's own
    session and roles from identity tables (read-write pool), which is not content."""
    found: set[str] = set()

    def walk(dep: Any) -> None:
        if getattr(dep.call, "__access_policy__", None) == "authenticated":
            return
        pool = getattr(dep.call, "__db_pool__", None)
        if pool:
            found.add(pool)
        for sub in dep.dependencies:
            walk(sub)

    walk(route.dependant)
    return found


def _allowed_roles(route: APIRoute) -> frozenset[str] | None:
    """The roles the route's require_user accepts; None means any signed-in user."""
    found: list[frozenset[str] | None] = []

    def walk(dep: Any) -> None:
        if getattr(dep.call, "__access_policy__", None) == "authenticated":
            found.append(getattr(dep.call, "__allowed_roles__", None))
        for sub in dep.dependencies:
            walk(sub)

    walk(route.dependant)
    assert len(found) == 1, route.path
    return found[0]


def _concrete(path: str) -> str:
    return (
        path.replace("{token}", "x" * 20)
        .replace("{user_id}", str(uuid.uuid4()))
        .replace("{session_id}", str(uuid.uuid4()))
        .replace("{key}", "some.flag")
        .replace("{slug}", "no-such-exam")
        .replace("{question_id}", str(uuid.uuid4()))
        .replace("{syllabus_id}", str(uuid.uuid4()))
        .replace("{exam_id}", str(uuid.uuid4()))
        .replace("{pattern_id}", str(uuid.uuid4()))
        .replace("{paper_id}", str(uuid.uuid4()))
        .replace("{source_id}", str(uuid.uuid4()))
        .replace("{node_type}", "TOPIC")
        .replace("{node_id}", str(uuid.uuid4()))
        .replace("{asset_id}", str(uuid.uuid4()))
    )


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


async def test_public_content_uses_public_pool(app: Any) -> None:
    """Every public route outside the reviewed identity/health list reads through the app_public_ro pool, and no
    route reads data through both pools (a mixed route could join cleared and uncleared rows in one response).
    Signed-in content routes such as the practice check authenticate on the read-write pool and read content on
    the public one."""
    assert PUBLIC_RW_ROUTES <= PUBLIC_ROUTES
    problems = []
    for method, path, route in _routes(app):
        pools = _pools(route)
        if len(pools) > 1:
            problems.append(f"{method} {path}: uses both pools")
        if (method, path) in PUBLIC_ROUTES and (method, path) not in PUBLIC_RW_ROUTES and pools != {"public"}:
            problems.append(f"{method} {path}: public content must use only the public pool, uses {sorted(pools)}")
        if path.startswith(("/api/v1/exams", "/api/v1/questions", "/api/v1/syllabi")) and "rw" in pools:
            problems.append(f"{method} {path}: content route on the read-write pool")
    assert not problems, "\n".join(problems)


async def test_anonymous_refused_on_every_protected_route(app: Any, client: Api) -> None:
    checked = 0
    for method, path, _ in _routes(app):
        if (method, path) in PUBLIC_ROUTES:
            continue
        url = _concrete(path)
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
    r = await admin_post(acc, acc.user_id, "suspend", {"reason": "self test"})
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
    r = await admin_post(sa, ad.user_id, "roles", {"role": "ADMIN", "action": "REVOKE"})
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
    from examverse_api.main import create_app
    from tests.conftest import deployed_settings

    prod = deployed_settings("production")
    paths = {path for _, path, _ in api_routes(create_app(prod))}
    assert "/api/v1/auth/login" in paths  # the walk works
    assert not any(p.startswith("/api/v1/dev") for p in paths)
    assert "/api/openapi.json" not in {getattr(r, "path", "") for r in create_app(prod).routes}


async def test_dev_routes_need_the_explicit_opt_in() -> None:
    from examverse_api.core.config import Settings
    from examverse_api.main import create_app

    for enabled, present in ((False, False), (True, True)):
        app = create_app(Settings(environment="development", enable_dev_routes=enabled))
        paths = {path for _, path, _ in api_routes(app)}
        assert any(p.startswith("/api/v1/dev") for p in paths) is present


async def test_exam_role_serves_no_identity_writes() -> None:
    from examverse_api.core.config import Settings
    from examverse_api.main import create_app

    exam = Settings(api_role="exam")
    paths = {path for _, path, _ in api_routes(create_app(exam))}
    # /health/deps reads the caller's session from identity tables the exam role cannot read: api pool only.
    assert paths == {"/api/v1/health/live", "/api/v1/health/ready"}


async def test_signed_in_requests_are_limited_per_user(make_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Spec J1: a per-user budget across endpoints, independent of IP (a scraper rotating IPs on one account)."""
    from examverse_api.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "user_rate_limit", 12)
    monkeypatch.setattr(settings, "rate_limit_multiplier", 1)
    acc = await adult(make_client)
    other = await adult(make_client)
    codes = [(await acc.api.get(p)).status_code for p in ["/api/v1/users/me", "/api/v1/users/me/sessions"] * 8]
    assert codes[:10] == [200] * 10 and codes[-1] == 429
    assert (await other.api.get("/api/v1/users/me")).status_code == 200  # another user's budget is separate


ALL_ROLES = ["STUDENT", "GUARDIAN", "CONTENT_MANAGER", "QUESTION_REVIEWER", "ADMIN", "SUPER_ADMIN"]
STAFF_ADMIN = frozenset({"ADMIN", "SUPER_ADMIN"})
GUARDIAN_ONLY = frozenset({"GUARDIAN"})
CONTENT_AUTHORS = frozenset({"CONTENT_MANAGER", "ADMIN", "SUPER_ADMIN"})
TAGGERS = frozenset({"CONTENT_MANAGER", "QUESTION_REVIEWER", "ADMIN", "SUPER_ADMIN"})
REVIEWERS = frozenset({"QUESTION_REVIEWER", "ADMIN", "SUPER_ADMIN"})
ALL_STAFF = TAGGERS

# The reviewed policy of every protected route. Changing who may call a route must change this table in the same
# commit, so a widened role set cannot slip through unnoticed (None: any signed-in user in an allowed state).
EXPECTED_ROLES: dict[tuple[str, str], frozenset[str] | None] = {
    ("POST", "/api/v1/questions/{question_id}/check"): None,  # any signed-in user may practise
    **dict.fromkeys(
        [
            ("GET", "/api/v1/health/deps"),
            ("GET", "/api/v1/admin/users"),
            ("POST", "/api/v1/admin/users/{user_id}/roles"),
            ("POST", "/api/v1/admin/users/{user_id}/suspend"),
            ("POST", "/api/v1/admin/users/{user_id}/totp-reset"),
            ("GET", "/api/v1/audit"),
            ("GET", "/api/v1/audit/verify"),
            ("GET", "/api/v1/admin/feature-flags"),
            ("PATCH", "/api/v1/admin/feature-flags/{key}"),
            ("GET", "/api/v1/admin/privacy-requests"),
            ("POST", "/api/v1/admin/questions/{question_id}/publish"),
            ("POST", "/api/v1/admin/questions/{question_id}/withdraw"),
        ],
        STAFF_ADMIN,
    ),
    # Content staff (M2). Rights decisions that make content public are further limited to ADMIN/SUPER_ADMIN inside
    # POST /admin/sources/{source_id}/status (test_admin_content_api.py).
    **dict.fromkeys(
        [
            ("POST", "/api/v1/admin/exam-categories"),
            ("POST", "/api/v1/admin/exams"),
            ("PATCH", "/api/v1/admin/exams/{exam_id}"),
            ("POST", "/api/v1/admin/exams/{exam_id}/delete"),
            ("GET", "/api/v1/admin/exams/{exam_id}/papers"),
            ("POST", "/api/v1/admin/exam-patterns"),
            ("PATCH", "/api/v1/admin/exam-patterns/{pattern_id}"),
            ("POST", "/api/v1/admin/papers"),
            ("PATCH", "/api/v1/admin/papers/{paper_id}"),
            ("POST", "/api/v1/admin/coverage/recompute"),
            ("POST", "/api/v1/admin/syllabi"),
            ("PATCH", "/api/v1/admin/syllabi/{syllabus_id}"),
            ("POST", "/api/v1/admin/syllabi/{syllabus_id}/status"),
            ("POST", "/api/v1/admin/syllabi/{syllabus_id}/nodes"),
            ("PATCH", "/api/v1/admin/syllabus-nodes/{node_type}/{node_id}"),
            ("PUT", "/api/v1/admin/exams/{exam_id}/syllabus"),
            ("POST", "/api/v1/admin/syllabus-node-mappings"),
            ("POST", "/api/v1/admin/sources"),
            ("PATCH", "/api/v1/admin/sources/{source_id}"),
            ("POST", "/api/v1/admin/sources/{source_id}/status"),
            ("GET", "/api/v1/admin/sources"),
            ("GET", "/api/v1/admin/sources/{source_id}"),
            ("POST", "/api/v1/admin/questions"),
            ("PATCH", "/api/v1/admin/questions/{question_id}"),
            ("PUT", "/api/v1/admin/questions/{question_id}/sources"),
            ("POST", "/api/v1/admin/questions/{question_id}/tables"),
            ("POST", "/api/v1/admin/questions/{question_id}/assets/{asset_id}/delete"),
            ("POST", "/api/v1/admin/questions/{question_id}/submit"),
        ],
        CONTENT_AUTHORS,
    ),
    ("PUT", "/api/v1/admin/questions/{question_id}/topics"): TAGGERS,
    ("POST", "/api/v1/admin/questions/{question_id}/approve"): REVIEWERS,
    ("POST", "/api/v1/admin/questions/{question_id}/reject"): REVIEWERS,
    ("GET", "/api/v1/admin/questions"): ALL_STAFF,
    ("GET", "/api/v1/admin/questions/{question_id}"): ALL_STAFF,
    **dict.fromkeys(
        [
            ("GET", "/api/v1/consent/guardian/children"),
            ("GET", "/api/v1/consent/guardian/{token}"),
            ("POST", "/api/v1/consent/guardian/{token}/verify"),
            ("POST", "/api/v1/consent/guardian/{token}/decision"),
        ],
        GUARDIAN_ONLY,
    ),
    **dict.fromkeys(
        [
            ("GET", "/api/v1/auth/me"),
            ("POST", "/api/v1/auth/totp/setup"),
            ("POST", "/api/v1/auth/totp/confirm"),
            ("GET", "/api/v1/users/me"),
            ("PATCH", "/api/v1/users/me"),
            ("POST", "/api/v1/users/me/password"),
            ("GET", "/api/v1/users/me/sessions"),
            ("POST", "/api/v1/users/me/sessions/{session_id}/revoke"),
            ("POST", "/api/v1/users/me/sessions/revoke-others"),
            ("POST", "/api/v1/users/me/privacy-requests"),
            ("GET", "/api/v1/users/me/privacy-requests"),
            ("POST", "/api/v1/consent/guardian-invites"),
            ("GET", "/api/v1/consent/records"),
            ("POST", "/api/v1/consent/withdraw"),
        ]
    ),
}


async def test_declared_route_roles_match_the_reviewed_table(app: Any) -> None:
    declared = {(m, p): _allowed_roles(r) for m, p, r in _routes(app) if (m, p) not in PUBLIC_ROUTES}
    assert declared == EXPECTED_ROLES


@pytest.mark.parametrize("role", ALL_ROLES)
async def test_role_by_route_matrix(role: str, app: Any, make_client: Any, owner_engine: AsyncEngine) -> None:
    """Exit criterion E2: every protected route, every role. A role outside the route's allowed set is refused with
    403 before the request body is even read; a role inside it is never refused as forbidden (reads only, so the
    matrix changes nothing)."""
    if role in ("STUDENT", "GUARDIAN"):
        acc = await adult(make_client, account_type=role)
    else:
        acc = await staff(make_client, owner_engine, role)
    refused = allowed = 0
    for method, path, _route in _routes(app):
        if (method, path) in PUBLIC_ROUTES:
            continue
        roles = EXPECTED_ROLES[(method, path)]
        if roles is not None and role not in roles:
            r = await acc.api.send(method, _concrete(path), {})
            assert r.status_code == 403 and problem_code(r) == "forbidden", f"{role} {method} {path} -> {r.status_code}"
            refused += 1
        elif method == "GET":
            r = await acc.api.send(method, _concrete(path), None)
            assert problem_code(r) != "forbidden" if r.status_code >= 400 else True, f"{role} {method} {path}"
            allowed += 1
    assert refused + allowed >= 10
