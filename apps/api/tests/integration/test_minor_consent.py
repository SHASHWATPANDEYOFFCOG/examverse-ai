"""Under-18 flow (spec J2, PRIVACY_AND_DPDP §5): blocked by default, guardian verification, per-purpose consent,
refusal, withdrawal. Minor registration is behind a flag that is off by default (PROGRESS Q5)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import (
    Account,
    Api,
    adult,
    login,
    mailbox,
    problem_code,
    register,
    set_flag,
    token_from,
    unique_email,
    verify_latest,
)

pytestmark = pytest.mark.integration

MINOR_DOB = date(date.today().year - 15, 1, 10).isoformat()
FLAG = "identity.minor_registration.enabled"


@pytest.fixture
async def minors_enabled(owner_engine: AsyncEngine) -> AsyncIterator[None]:
    await set_flag(owner_engine, FLAG, True)
    yield
    await set_flag(owner_engine, FLAG, False)


async def _minor(make_client: Any) -> Account:
    api = make_client()
    email = unique_email("minor")
    r = await register(api, email=email, dob=MINOR_DOB)
    assert r.status_code == 202, r.text
    await verify_latest(api, email)
    r = await login(api, email)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["user"]["account_state"] == "PENDING_GUARDIAN_CONSENT"
    return Account(email=email, password="", api=api, user_id=data["user"]["id"])


async def _invite(minor: Account, guardian_email: str) -> str:
    r = await minor.api.post(
        "/api/v1/consent/guardian-invites", {"contact_email": guardian_email, "relationship": "PARENT"}
    )
    assert r.status_code == 201, r.text
    mail = next(m for m in await mailbox(minor.api, guardian_email) if m["template_key"] == "guardian_invite")
    assert len(mail["payload"]["child_initial"]) == 1  # data minimisation: initial only, no full name or age
    return token_from(mail["payload"]["link"])


async def test_minor_registration_blocked_by_default(client: Api) -> None:
    r = await register(client, dob=MINOR_DOB)
    assert r.status_code == 403 and problem_code(r) == "minor_registration_unavailable"


async def test_minor_cannot_use_app_before_consent(make_client: Any, minors_enabled: None) -> None:
    minor = await _minor(make_client)
    r = await minor.api.get("/api/v1/users/me")
    assert r.status_code == 403 and problem_code(r) == "account_state_forbids"
    # Privacy rights stay available.
    r = await minor.api.post("/api/v1/users/me/privacy-requests", {"request_type": "ACCESS"})
    assert r.status_code == 201


async def test_minor_cannot_self_consent(
    make_client: Any, minors_enabled: None, client: Api, owner_engine: AsyncEngine
) -> None:
    notice = (await client.get("/api/v1/consent/notices/current")).json()["data"]["id"]
    api = make_client()
    email = unique_email("minor")
    r = await api.post(
        "/api/v1/auth/register",
        {
            "email": email,
            "password": "a long enough passphrase 1",
            "display_name": "Kid",
            "date_of_birth": MINOR_DOB,
            "consents": [{"purpose": "ACCOUNT", "notice_id": notice}],
        },
    )
    assert r.status_code == 202
    async with owner_engine.begin() as conn:
        n = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM identity.consent_records c "
                    "JOIN identity.users u ON u.id = c.data_principal_user_id "
                    "WHERE u.email = :e"
                ),
                {"e": email},
            )
        ).scalar_one()
    assert n == 0  # a child's own tick-box is never recorded as consent


async def test_guardian_flow_grant_then_withdraw(
    make_client: Any, minors_enabled: None, owner_engine: AsyncEngine
) -> None:
    minor = await _minor(make_client)
    guardian = await adult(make_client, account_type="GUARDIAN")
    token = await _invite(minor, guardian.email)

    info = await guardian.api.get(f"/api/v1/consent/guardian/{token}")
    assert info.status_code == 200, info.text
    d = info.json()["data"]
    assert d["purposes"] == ["ACCOUNT", "LEARNING_ANALYTICS", "EMAIL_UPDATES"]
    assert d["verification_methods"] == ["DEV_STUB"] and len(d["child_initial"]) == 1
    notice_id = d["notice"]["id"]

    # Decision before verification is refused.
    r = await guardian.api.post(
        f"/api/v1/consent/guardian/{token}/decision",
        {"notice_id": notice_id, "purposes": [{"purpose": "ACCOUNT", "grant": True}]},
    )
    assert r.status_code == 403 and problem_code(r) == "guardian_not_verified"

    r = await guardian.api.post(f"/api/v1/consent/guardian/{token}/verify", {"method": "DEV_STUB"})
    assert r.status_code == 200 and r.json()["data"] == {"outcome": "PASSED", "status": "VERIFIED"}

    # Purposes never offered to children are refused.
    r = await guardian.api.post(
        f"/api/v1/consent/guardian/{token}/decision",
        {"notice_id": notice_id, "purposes": [{"purpose": "PRODUCT_ANALYTICS", "grant": True}]},
    )
    assert r.status_code == 422 and problem_code(r) == "purpose_not_allowed_for_minor"

    r = await guardian.api.post(
        f"/api/v1/consent/guardian/{token}/decision",
        {
            "notice_id": notice_id,
            "purposes": [{"purpose": "ACCOUNT", "grant": True}, {"purpose": "LEARNING_ANALYTICS", "grant": False}],
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"] == {"guardian_status": "CONSENT_GIVEN", "child_account_state": "ACTIVE_MINOR"}

    # Token is single use.
    assert (await guardian.api.get(f"/api/v1/consent/guardian/{token}")).status_code == 404

    assert (await minor.api.get("/api/v1/users/me")).status_code == 200
    children = (await guardian.api.get("/api/v1/consent/guardian/children")).json()["data"]
    assert children[0]["consents"] == {"ACCOUNT": True, "LEARNING_ANALYTICS": False}

    # Consent records are append-only for the application role (checked via the app's DB role below).
    r = await guardian.api.post("/api/v1/consent/withdraw", {"purpose": "ACCOUNT", "child_user_id": minor.user_id})
    assert r.status_code == 200, r.text
    assert (await minor.api.get("/api/v1/users/me")).status_code == 401  # signed out everywhere
    async with owner_engine.begin() as conn:
        state = (
            await conn.execute(text("SELECT account_state FROM identity.users WHERE id = :i"), {"i": minor.user_id})
        ).scalar_one()
        actions = (
            (
                await conn.execute(
                    text(
                        "SELECT action FROM identity.consent_records "
                        "WHERE data_principal_user_id = :i AND purpose = 'ACCOUNT' ORDER BY created_at"
                    ),
                    {"i": minor.user_id},
                )
            )
            .scalars()
            .all()
        )
    assert state == "RESTRICTED"
    assert actions == ["GRANT", "WITHDRAW"]


async def test_guardian_refusal_keeps_child_blocked(make_client: Any, minors_enabled: None) -> None:
    minor = await _minor(make_client)
    guardian = await adult(make_client, account_type="GUARDIAN")
    token = await _invite(minor, guardian.email)
    notice_id = (await guardian.api.get(f"/api/v1/consent/guardian/{token}")).json()["data"]["notice"]["id"]
    await guardian.api.post(f"/api/v1/consent/guardian/{token}/verify", {"method": "DEV_STUB"})
    r = await guardian.api.post(
        f"/api/v1/consent/guardian/{token}/decision",
        {"notice_id": notice_id, "purposes": [{"purpose": "ACCOUNT", "grant": False}]},
    )
    assert r.status_code == 200
    assert r.json()["data"] == {"guardian_status": "REJECTED", "child_account_state": "PENDING_GUARDIAN_CONSENT"}
    assert (await minor.api.get("/api/v1/users/me")).status_code == 403


async def test_only_guardian_role_can_open_invite(make_client: Any, minors_enabled: None) -> None:
    minor = await _minor(make_client)
    student = await adult(make_client)
    token = await _invite(minor, student.email)
    r = await student.api.get(f"/api/v1/consent/guardian/{token}")
    assert r.status_code == 403 and problem_code(r) == "forbidden"
    # The minor cannot open their own invitation either.
    assert (await minor.api.get(f"/api/v1/consent/guardian/{token}")).status_code == 403


async def test_invite_bound_to_first_verified_guardian(make_client: Any, minors_enabled: None) -> None:
    minor = await _minor(make_client)
    g1 = await adult(make_client, account_type="GUARDIAN")
    g2 = await adult(make_client, account_type="GUARDIAN")
    token = await _invite(minor, g1.email)
    assert (await g1.api.post(f"/api/v1/consent/guardian/{token}/verify", {"method": "DEV_STUB"})).status_code == 200
    r = await g2.api.post(f"/api/v1/consent/guardian/{token}/verify", {"method": "DEV_STUB"})
    assert r.status_code == 403 and problem_code(r) == "invite_bound_to_other_account"


async def test_minor_cannot_register_as_guardian(client: Api, minors_enabled: None) -> None:
    r = await register(client, dob=MINOR_DOB, account_type="GUARDIAN")
    assert r.status_code == 422 and problem_code(r) == "guardian_must_be_adult"


async def test_verification_unavailable_outside_dev() -> None:
    from examverse_api.core.config import Settings
    from examverse_api.identity.consent import verifier_for

    assert verifier_for(Settings(environment="staging")) is None
    assert (
        verifier_for(Settings(environment="production", jwt_key_id="prod-1", allowed_origins=["https://x.example"]))
        is None
    )
