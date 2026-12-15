"""Local end-to-end stack. Development and test only: the environment is forced to "test".

Starts a temporary PostgreSQL cluster (tests/pgcluster.py), migrates it, serves the API on 127.0.0.1:8000 with
keys generated for this run only, seeds ADMIN-role accounts (one plain, one per narrow viewport with two-step sign-in
on) and enables under-18 registration. Then it either
runs the command given after `--` (normally Playwright) and shuts everything down, or serves until Ctrl+C.

The stack owns the lifecycle so the temporary cluster is always stopped, even on Windows where a parent process
cannot signal a child gracefully. The child process gets no EXAMVERSE_* secrets, only the seeded admin's
throwaway credentials.

Usage: python scripts/e2e_stack.py [-- <command> ...]
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any

API_DIR = Path(__file__).resolve().parents[1]
for _p in (API_DIR, API_DIR / "src"):
    sys.path.insert(0, str(_p))

HOST = "127.0.0.1"
PORT = int(os.environ.get("E2E_API_PORT", "8000"))
WEB_ORIGIN = os.environ.get("E2E_WEB_ORIGIN", "http://localhost:3000")
ADMIN_EMAIL = "e2e-admin@example.test"
ADMIN_PASSWORD = f"e2e {secrets.token_urlsafe(18)}"  # per run, never written to disk
# Admins with two-step sign-in already on, one per narrow viewport project, so the admin pages are checked at every
# width (the main admin test enrols TOTP itself at 1280). One account per width: a TOTP step is accepted only once.
WIDTH_ADMINS = {w: f"e2e-admin-{w}@example.test" for w in ("w360", "w768")}


def _key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def _configure(app_url: str, public_url: str) -> None:
    from examverse_api.identity.tokens import generate_private_key_pem

    os.environ.update(
        {
            "EXAMVERSE_ENVIRONMENT": "test",
            "EXAMVERSE_DATABASE_URL": app_url,
            "EXAMVERSE_DATABASE_PUBLIC_URL": public_url,
            "EXAMVERSE_JWT_PRIVATE_KEY_PEM": generate_private_key_pem(),
            "EXAMVERSE_JWT_KEY_ID": "e2e-1",
            "EXAMVERSE_DATA_ENCRYPTION_KEY": _key(),
            "EXAMVERSE_HMAC_KEY": _key(),
            "EXAMVERSE_ARGON2_TIME_COST": "1",
            "EXAMVERSE_ARGON2_MEMORY_KIB": "8192",
            "EXAMVERSE_PUBLIC_BASE_URL": WEB_ORIGIN,
            "EXAMVERSE_ALLOWED_ORIGINS": f'["{WEB_ORIGIN}"]',
            "EXAMVERSE_COOKIE_SECURE": "true",  # Chromium accepts Secure / __Host- cookies on http://localhost
            "EXAMVERSE_RATE_LIMIT_MULTIPLIER": "100",  # many accounts from one IP across three viewports
            "EXAMVERSE_ENABLE_DEV_ROUTES": "true",  # the tests read emailed links from the dev mailbox
        }
    )
    os.environ.pop("EXAMVERSE_VALKEY_URL", None)


async def _seed(app: Any, owner_url: str) -> None:
    import httpx
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from examverse_api.platform import flags

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="https://api.e2e.test", headers={"Origin": WEB_ORIGIN}
    ) as http:
        (await http.get("/api/v1/auth/csrf")).raise_for_status()
        csrf = {"X-CSRF-Token": http.cookies.get("__Host-ev_csrf") or ""}
        r = await http.get("/api/v1/consent/notices/current", params={"type": "GENERAL", "lang": "en"})
        r.raise_for_status()
        notice_id = r.json()["data"]["id"]
        body = {
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "display_name": "E2E Admin",
            "date_of_birth": "1990-01-01",
            "account_type": "STUDENT",
            "consents": [{"purpose": "ACCOUNT", "notice_id": notice_id}],
        }
        user_id = await _register_and_sign_in(http, csrf, body)
        width_ids: dict[str, tuple[str, str]] = {}
        for width, email in WIDTH_ADMINS.items():
            async with httpx.AsyncClient(
                transport=transport, base_url="https://api.e2e.test", headers={"Origin": WEB_ORIGIN}
            ) as other:
                (await other.get("/api/v1/auth/csrf")).raise_for_status()
                other_csrf = {"X-CSRF-Token": other.cookies.get("__Host-ev_csrf") or ""}
                uid = await _register_and_sign_in(
                    other, other_csrf, {**body, "email": email, "display_name": f"E2E Admin {width}"}
                )
                width_ids[width] = (uid, await _enrol_totp(other, other_csrf))

    engine = create_async_engine(owner_url)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO identity.user_roles (user_id, role_id) "
                    "SELECT CAST(:u AS uuid), id FROM identity.roles WHERE code = 'ADMIN'"
                ),
                {"u": user_id},
            )
            for uid, _secret in width_ids.values():
                await conn.execute(
                    text(
                        "INSERT INTO identity.user_roles (user_id, role_id) "
                        "SELECT CAST(:u AS uuid), id FROM identity.roles WHERE code = 'ADMIN'"
                    ),
                    {"u": uid},
                )
            await conn.execute(
                text("UPDATE platform.feature_flags SET enabled = true WHERE key = :k"),
                {"k": flags.MINOR_REGISTRATION},
            )
    finally:
        await engine.dispose()
    flags.clear_cache()
    global WIDTH_ADMIN_ENV
    WIDTH_ADMIN_ENV = json.dumps(
        {w: {"email": WIDTH_ADMINS[w], "totp_secret": secret} for w, (_uid, secret) in width_ids.items()}
    )


async def _register_and_sign_in(http: Any, csrf: dict[str, str], body: dict[str, Any]) -> str:
    email = body["email"]
    r = await http.post("/api/v1/auth/register", json=body, headers=csrf)
    if r.status_code != 202:
        problem = r.json()
        fields = [e.get("pointer") or e.get("field") for e in problem.get("errors", [])]
        raise RuntimeError(f"seed register failed: {r.status_code} {problem.get('code')} {fields}")
    mails = (await http.get("/api/v1/dev/mailbox", params={"to": email})).json()["data"]
    link = next(m["payload"]["link"] for m in mails if m["template_key"] == "verify_email")
    token = link.split("token=", 1)[1]
    r = await http.post("/api/v1/auth/verify-email", json={"token": token}, headers=csrf)
    if r.status_code != 204:
        raise RuntimeError(f"seed verify failed: {r.status_code}")
    r = await http.post("/api/v1/auth/login", json={"email": email, "password": body["password"]}, headers=csrf)
    if r.status_code != 200:
        raise RuntimeError(f"seed login failed: {r.status_code}")
    return str(r.json()["data"]["user"]["id"])


async def _enrol_totp(http: Any, csrf: dict[str, str]) -> str:
    """Turn on two-step sign-in for the signed-in seed account; returns the secret (test-only, this run only)."""
    import pyotp

    csrf = {"X-CSRF-Token": http.cookies.get("__Host-ev_csrf") or ""}  # login issued a fresh CSRF cookie
    r = await http.post("/api/v1/auth/totp/setup", json={"password": ADMIN_PASSWORD}, headers=csrf)
    if r.status_code != 200:
        raise RuntimeError(f"seed totp setup failed: {r.status_code}")
    secret = pyotp.parse_uri(r.json()["data"]["otpauth_uri"]).secret
    r = await http.post("/api/v1/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()}, headers=csrf)
    if r.status_code != 204:
        raise RuntimeError(f"seed totp confirm failed: {r.status_code}")
    return str(secret)


WIDTH_ADMIN_ENV = "{}"


def _child_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("EXAMVERSE_")}
    env.update(
        {
            "E2E_ADMIN_EMAIL": ADMIN_EMAIL,
            "E2E_ADMIN_PASSWORD": ADMIN_PASSWORD,
            "E2E_WIDTH_ADMINS": WIDTH_ADMIN_ENV,
            "E2E_WEB_ORIGIN": WEB_ORIGIN,
            "EXAMVERSE_API_ORIGIN": f"http://{HOST}:{PORT}",
        }
    )
    return env


async def _serve(owner_url: str, command: list[str]) -> int:
    import uvicorn

    from examverse_api.core.config import get_settings
    from examverse_api.main import create_app

    get_settings.cache_clear()
    app = create_app(get_settings())
    server = uvicorn.Server(
        uvicorn.Config(app, host=HOST, port=PORT, log_level="warning", lifespan="on", timeout_keep_alive=75)
    )
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            task.result()
            raise RuntimeError("API server stopped during start-up")
        await asyncio.sleep(0.05)
    await _seed(app, owner_url)
    print(f"E2E stack ready: API http://{HOST}:{PORT}, web origin {WEB_ORIGIN}", flush=True)
    if not command:
        await task
        return 0
    try:
        return await asyncio.to_thread(
            subprocess.call,  # runs the developer's own command line
            command,
            env=_child_env(),
            shell=os.name == "nt",  # pnpm/npx are .cmd shims on Windows
        )
    finally:
        print("E2E stack: stopping API", file=sys.stderr, flush=True)
        server.should_exit = True
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=20)
        except TimeoutError:
            server.force_exit = True
            await asyncio.wait_for(task, timeout=10)


def main() -> int:
    from tests.pgcluster import Harness

    command = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    harness = Harness()
    db = harness.start()
    try:
        _configure(db.app_url, db.public_url)
        return asyncio.run(_serve(db.owner_url, command))
    finally:
        print("E2E stack: stopping PostgreSQL", file=sys.stderr, flush=True)
        harness.stop()


if __name__ == "__main__":
    raise SystemExit(main())
