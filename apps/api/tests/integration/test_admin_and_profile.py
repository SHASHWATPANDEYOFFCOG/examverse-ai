"""Admin rules (role management limits, suspension, protected flags), TOTP sign-in, profile concurrency, sessions."""

from __future__ import annotations

import time
from typing import Any

import pyotp
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import admin_post, adult, login, problem_code, staff

pytestmark = pytest.mark.integration


async def test_admin_cannot_grant_admin_or_super_admin(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad = await staff(make_client, owner_engine, "ADMIN")
    target = await adult(make_client)
    for role in ("ADMIN", "SUPER_ADMIN"):
        r = await admin_post(ad, target.user_id, "roles", {"role": role, "action": "GRANT"})
        assert r.status_code == 403 and problem_code(r) == "forbidden", role
    r = await admin_post(ad, target.user_id, "roles", {"role": "CONTENT_MANAGER", "action": "GRANT"})
    assert r.status_code == 200 and "CONTENT_MANAGER" in r.json()["data"]["roles"]


async def test_nobody_changes_own_roles(make_client: Any, owner_engine: AsyncEngine) -> None:
    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    r = await admin_post(sa, sa.user_id, "roles", {"role": "SUPER_ADMIN", "action": "REVOKE"})
    assert r.status_code == 403 and problem_code(r) == "cannot_change_own_roles"


async def test_admin_cannot_suspend_admin_but_super_admin_can(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad1 = await staff(make_client, owner_engine, "ADMIN")
    ad2 = await staff(make_client, owner_engine, "ADMIN")
    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    r = await admin_post(ad1, ad2.user_id, "suspend", {"reason": "testing rules"})
    assert r.status_code == 403
    r = await admin_post(sa, ad2.user_id, "suspend", {"reason": "testing rules"})
    assert r.status_code == 200 and r.json()["data"]["account_state"] == "SUSPENDED"
    assert (await ad2.api.get("/api/v1/admin/users")).status_code == 401
    r = await login(make_client(), ad2.email)
    assert r.status_code == 403 and problem_code(r) == "account_unavailable"


async def test_student_suspension_by_admin(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad = await staff(make_client, owner_engine, "ADMIN")
    st = await adult(make_client)
    r = await admin_post(ad, st.user_id, "suspend", {"reason": "abuse report"})
    assert r.status_code == 200
    assert (await st.api.get("/api/v1/users/me")).status_code == 401
    r = await ad.api.get("/api/v1/audit", params={"entity_id": st.user_id})
    assert "admin.user_suspended" in [row["action"] for row in r.json()["data"]]


async def test_minor_cannot_receive_staff_role(make_client: Any, owner_engine: AsyncEngine) -> None:
    from datetime import date

    from sqlalchemy import text

    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    target = await adult(make_client)
    async with owner_engine.begin() as conn:  # simulate a minor record without enabling minor registration
        await conn.execute(
            text(
                "UPDATE identity.users SET age_band='MINOR', account_state='ACTIVE_MINOR', date_of_birth=:d WHERE id=:i"
            ),
            {"d": date(date.today().year - 15, 1, 1), "i": target.user_id},
        )
    r = await admin_post(sa, target.user_id, "roles", {"role": "QUESTION_REVIEWER", "action": "GRANT"})
    assert r.status_code == 422 and problem_code(r) == "staff_must_be_adult"


async def test_gemini_flag_needs_super_admin_and_legal_reference(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad = await staff(make_client, owner_engine, "ADMIN")
    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    url = "/api/v1/admin/feature-flags/ai.provider.gemini.enabled"
    r = await ad.api.patch(url, {"version": 1, "enabled": True, "reason": "try", "legal_review_ref": "LR-1"})
    assert r.status_code == 403
    r = await sa.api.patch(url, {"version": 1, "enabled": True, "reason": "try"})
    assert r.status_code == 422 and problem_code(r) == "legal_review_required"
    flags = (await sa.api.get("/api/v1/admin/feature-flags")).json()["data"]
    gemini = next(f for f in flags if f["key"] == "ai.provider.gemini.enabled")
    assert gemini["enabled"] is False and gemini["protected"] is True


async def test_flag_change_based_on_a_stale_version_is_refused(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad = await staff(make_client, owner_engine, "ADMIN")
    key = "analytics.public_exam.enabled"
    url = f"/api/v1/admin/feature-flags/{key}"
    flag = next(f for f in (await ad.api.get("/api/v1/admin/feature-flags")).json()["data"] if f["key"] == key)
    version = flag["version"]
    r = await ad.api.patch(url, {"version": version, "enabled": True, "reason": "first change"})
    assert r.status_code == 200 and r.json()["data"]["version"] == version + 1
    # A second admin who loaded the flag before that change must not silently overwrite it.
    r = await ad.api.patch(url, {"version": version, "enabled": False, "reason": "stale change"})
    assert r.status_code == 409 and problem_code(r) == "version_conflict"
    flag = next(f for f in (await ad.api.get("/api/v1/admin/feature-flags")).json()["data"] if f["key"] == key)
    assert flag["enabled"] is True
    r = await ad.api.patch(url, {"version": version + 1, "enabled": False, "reason": "restore default"})
    assert r.status_code == 200


async def test_admin_user_listing_has_minimal_fields(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad = await staff(make_client, owner_engine, "ADMIN")
    st = await adult(make_client)
    r = await ad.api.get("/api/v1/admin/users", params={"email": st.email})
    data = r.json()["data"]
    assert len(data) == 1 and data[0]["id"] == st.user_id
    # Account metadata only: no date of birth, phone or consent detail.
    assert set(data[0]) == {
        "id",
        "email",
        "display_name",
        "account_state",
        "age_band",
        "roles",
        "created_at",
        "version",
        "totp_enabled",
    }


async def test_totp_login_requires_code_and_blocks_replay(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad = await staff(make_client, owner_engine, "ADMIN")
    assert ad.totp_secret
    api = make_client()
    r = await login(api, ad.email)
    assert r.status_code == 200 and r.json()["data"] == {"user": None, "roles": [], "requires_totp": True}
    assert api.http.cookies.get("__Host-ev_at") is None  # no session without the second factor

    r = await login(api, ad.email, totp_code="000000" if pyotp.TOTP(ad.totp_secret).now() != "000000" else "111111")
    assert r.status_code == 401 and problem_code(r) == "invalid_totp"

    # Enrolment used the current step; the next step is accepted once, then replay is refused.
    code = pyotp.TOTP(ad.totp_secret).at(time.time() + 30)
    r = await login(api, ad.email, totp_code=code)
    assert r.status_code == 200, r.text
    assert (await api.get("/api/v1/admin/users")).status_code == 200
    r = await login(make_client(), ad.email, totp_code=code)
    assert r.status_code == 401 and problem_code(r) == "invalid_totp"


async def test_profile_update_uses_version(make_client: Any) -> None:
    acc = await adult(make_client)
    me = (await acc.api.get("/api/v1/users/me")).json()["data"]
    v = me["version"]
    r = await acc.api.patch("/api/v1/users/me", {"version": v, "display_name": "New Name", "preferred_language": "hi"})
    assert r.status_code == 200 and r.json()["data"]["version"] == v + 1
    assert r.json()["data"]["user"]["preferred_language"] == "hi"
    r = await acc.api.patch("/api/v1/users/me", {"version": v, "display_name": "Stale"})
    assert r.status_code == 409 and problem_code(r) == "version_conflict"
    r = await acc.api.patch("/api/v1/users/me", {"version": v + 1, "account_state": "ACTIVE"})
    assert r.status_code == 422  # mass assignment refused


async def test_sessions_list_and_revoke_others(make_client: Any) -> None:
    acc = await adult(make_client)
    second = make_client()
    assert (await login(second, acc.email)).status_code == 200
    sessions = (await acc.api.get("/api/v1/users/me/sessions")).json()["data"]
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    r = await acc.api.post("/api/v1/users/me/sessions/revoke-others", {"password": acc.password})
    assert r.status_code == 200 and r.json()["data"] == {"revoked": 1}
    assert (await second.get("/api/v1/users/me")).status_code == 401
    assert (await acc.api.get("/api/v1/users/me")).status_code == 200


async def test_student_session_limit(make_client: Any) -> None:
    acc = await adult(make_client)
    clients = [make_client() for _ in range(5)]
    for c in clients:
        assert (await login(c, acc.email)).status_code == 200
    # 6 sign-ins in total with a limit of 5: the oldest (the original) was revoked.
    assert (await acc.api.get("/api/v1/users/me")).status_code == 401
    assert (await clients[-1].get("/api/v1/users/me")).status_code == 200


async def test_password_change_ends_other_sessions(make_client: Any) -> None:
    acc = await adult(make_client)
    other = make_client()
    await login(other, acc.email)
    r = await acc.api.post(
        "/api/v1/users/me/password", {"current_password": acc.password, "new_password": "brand new passphrase 99"}
    )
    assert r.status_code == 204
    assert (await other.get("/api/v1/users/me")).status_code == 401
    assert (await acc.api.get("/api/v1/users/me")).status_code == 200


async def test_privacy_request_due_dates(make_client: Any) -> None:
    acc = await adult(make_client)
    r = await acc.api.post("/api/v1/users/me/privacy-requests", {"request_type": "ERASURE", "details": "please delete"})
    assert r.status_code == 201
    d = r.json()["data"]
    from datetime import datetime

    days = (datetime.fromisoformat(d["due_at"]) - datetime.fromisoformat(d["created_at"])).days
    assert 29 <= days <= 30 and d["status"] == "RECEIVED"
    r = await acc.api.post("/api/v1/consent/withdraw", {"purpose": "EMAIL_UPDATES"})
    assert r.status_code == 200 and r.json()["data"]["purpose"] == "EMAIL_UPDATES"


async def test_admin_cannot_touch_a_super_admin_account(make_client: Any, owner_engine: AsyncEngine) -> None:
    """Security review M5: changing any role of a SUPER_ADMIN (and so signing them out) needs a SUPER_ADMIN."""
    ad = await staff(make_client, owner_engine, "ADMIN")
    sa = await staff(make_client, owner_engine, "SUPER_ADMIN")
    for action in ("GRANT", "REVOKE"):
        r = await admin_post(ad, sa.user_id, "roles", {"role": "QUESTION_REVIEWER", "action": action})
        assert r.status_code == 403 and problem_code(r) == "forbidden", action
    r = await admin_post(ad, sa.user_id, "totp-reset", {"reason": "lost phone"})
    assert r.status_code == 403 and problem_code(r) == "forbidden"
    assert (await sa.api.get("/api/v1/admin/users")).status_code == 200  # still signed in


async def test_admin_changes_need_password_and_current_version(make_client: Any, owner_engine: AsyncEngine) -> None:
    ad = await staff(make_client, owner_engine, "ADMIN")
    st = await adult(make_client)
    version = (await ad.api.get("/api/v1/admin/users", params={"id": st.user_id})).json()["data"][0]["version"]
    url = f"/api/v1/admin/users/{st.user_id}/roles"
    body = {"role": "QUESTION_REVIEWER", "action": "GRANT", "version": version}
    r = await ad.api.post(url, {**body, "password": "not my password"})
    assert r.status_code == 403 and problem_code(r) == "reauth_failed"
    r = await ad.api.post(url, {**body, "password": ad.password})
    assert r.status_code == 200 and r.json()["data"]["version"] == version + 1
    r = await ad.api.post(url, {**body, "password": ad.password, "action": "REVOKE"})  # based on the old version
    assert r.status_code == 409 and problem_code(r) == "version_conflict"
    r = await ad.api.post(
        f"/api/v1/admin/users/{st.user_id}/suspend", {"reason": "x" * 5, "version": version, "password": ad.password}
    )
    assert r.status_code == 409 and problem_code(r) == "version_conflict"


async def test_totp_setup_needs_the_password(make_client: Any) -> None:
    """Security review M4: a borrowed signed-in session cannot enrol an attacker's authenticator."""
    acc = await adult(make_client)
    r = await acc.api.post("/api/v1/auth/totp/setup", {"password": "not my password"})
    assert r.status_code == 403 and problem_code(r) == "reauth_failed"
    r = await acc.api.post("/api/v1/auth/totp/setup", {})
    assert r.status_code == 422


async def test_admin_resets_a_lost_authenticator(make_client: Any, owner_engine: AsyncEngine) -> None:
    from tests.conftest import enrol_totp

    ad = await staff(make_client, owner_engine, "ADMIN")
    st = await adult(make_client)
    await enrol_totp(st)
    r = await admin_post(ad, st.user_id, "totp-reset", {"reason": "lost phone, identity checked"})
    assert r.status_code == 200 and r.json()["data"]["totp_enabled"] is False
    assert (await st.api.get("/api/v1/users/me")).status_code == 401  # signed out everywhere
    r = await login(make_client(), st.email)
    assert r.status_code == 200 and r.json()["data"]["requires_totp"] is False
    r = await admin_post(ad, st.user_id, "totp-reset", {"reason": "again"})
    assert r.status_code == 409 and problem_code(r) == "totp_not_enabled"
    audit_rows = (await ad.api.get("/api/v1/audit", params={"entity_id": st.user_id})).json()["data"]
    assert "admin.totp_reset" in [row["action"] for row in audit_rows]
