import re
import uuid

from httpx import AsyncClient

from tests.conftest import login, new_student

CSRF = {"X-ExamVerse-CSRF": "1"}


def body(email: str, dob: str = "2000-01-01", **extra: object) -> dict[str, object]:
    return {
        "email": email,
        "password": "correct-horse-battery",
        "full_name": "Test User",
        "date_of_birth": dob,
        "accept_notice": True,
        **extra,
    }


async def test_adult_registers_and_signs_in(client: AsyncClient) -> None:
    email = f"a{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/v1/auth/register", json=body(email))
    assert r.status_code == 201 and r.json()["status"] == "ACTIVE" and r.json()["access_token"]
    assert (await client.post("/api/v1/auth/register", json=body(email))).status_code == 409
    me = await client.get("/api/v1/auth/me", headers=await login(client, email, "correct-horse-battery"))
    assert me.json()["email"] == email


async def test_wrong_password_and_missing_consent(client: AsyncClient) -> None:
    r = await client.post("/api/v1/auth/login", json={"email": "student@examverse.dev", "password": "nope-nope-nope"})
    assert r.status_code == 401 and r.headers["content-type"].startswith("application/problem+json")
    r = await client.post("/api/v1/auth/register", json=body("x@example.com") | {"accept_notice": False})
    assert r.status_code == 422


async def test_minor_needs_guardian_approval(client: AsyncClient) -> None:
    email = f"m{uuid.uuid4().hex[:8]}@example.com"
    assert (await client.post("/api/v1/auth/register", json=body(email, dob="2012-03-01"))).status_code == 422
    r = await client.post(
        "/api/v1/auth/register", json=body(email, dob="2012-03-01", guardian_name="Parent", guardian_email=f"p-{email}")
    )
    assert (
        r.status_code == 201 and r.json()["status"] == "PENDING_GUARDIAN_CONSENT" and r.json()["access_token"] is None
    )
    blocked = await client.post("/api/v1/auth/login", json={"email": email, "password": "correct-horse-battery"})
    assert blocked.status_code == 403

    mail = next(m for m in (await client.get("/api/v1/dev/outbox")).json() if m["to"] == f"p-{email}")
    token = re.search(r"/guardian/consent/(\S+)", mail["body"]).group(1)  # type: ignore[union-attr]
    info = (await client.get(f"/api/v1/guardian/consent/{token}")).json()
    assert info["status"] == "PENDING" and info["child_name"] == "Test User"
    assert (await client.post(f"/api/v1/guardian/consent/{token}", json={"approve": True})).json()[
        "status"
    ] == "GRANTED"
    assert (await client.post(f"/api/v1/guardian/consent/{token}", json={"approve": True})).status_code == 409
    await login(client, email, "correct-horse-battery")


async def test_refresh_rotates_and_detects_reuse(client: AsyncClient) -> None:
    email = f"r{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/v1/auth/register", json=body(email))
    first = r.cookies.get("ev_refresh") or client.cookies.get("ev_refresh")
    assert first
    assert (await client.post("/api/v1/auth/refresh")).status_code == 403  # CSRF header required
    r2 = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert r2.status_code == 200
    second = client.cookies.get("ev_refresh")
    assert second and second != first
    # Replaying the rotated token ends the whole session family.
    client.cookies.set("ev_refresh", first, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 401
    client.cookies.set("ev_refresh", second, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 401


async def test_export_and_erase(client: AsyncClient) -> None:
    h = await new_student(client)
    data = (await client.get("/api/v1/me/data", headers=h)).json()
    assert data["consents"][0]["purpose"] == "account_and_practice"
    assert (await client.delete("/api/v1/me", headers=h)).status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=h)).status_code == 401


async def test_roles_are_enforced(client: AsyncClient) -> None:
    student = await new_student(client)
    for path in ("/api/v1/admin/review", "/api/v1/admin/sources", "/api/v1/admin/audit"):
        assert (await client.get(path, headers=student)).status_code == 403
    reviewer = await login(client, "reviewer@examverse.dev")
    assert (await client.get("/api/v1/admin/review", headers=reviewer)).status_code == 200
    assert (await client.get("/api/v1/admin/audit", headers=reviewer)).status_code == 403
    assert (await client.get("/api/v1/admin/review")).status_code == 401
