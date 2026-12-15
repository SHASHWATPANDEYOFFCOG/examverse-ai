"""Unit tests for security primitives: no database needed."""

from __future__ import annotations

import time
import uuid
from datetime import date

import jwt
import pyotp
import pytest
from cryptography.exceptions import InvalidTag
from hypothesis import given
from hypothesis import settings as hsettings
from hypothesis import strategies as st

from examverse_api.core.config import Settings, get_settings
from examverse_api.core.crypto import SecretBox, b64url_decode
from examverse_api.core.errors import Problem
from examverse_api.core.logging import REDACTED, redact
from examverse_api.identity import passwords, signed, totp
from examverse_api.identity.service import age_band_for
from examverse_api.identity.tokens import (
    AccessClaims,
    decode_access_token,
    generate_private_key_pem,
    issue_access_token,
)


@pytest.fixture
def s() -> Settings:
    get_settings.cache_clear()
    return get_settings()


def _claims() -> AccessClaims:
    return AccessClaims(uuid.uuid4(), uuid.uuid4(), ("STUDENT",), "ADULT", ("pwd",))


# ---- access tokens ---------------------------------------------------------------------------------------------
def test_access_token_round_trip(s: Settings) -> None:
    c = _claims()
    assert decode_access_token(s, issue_access_token(s, c)) == c


def test_access_token_rejects_other_key(s: Settings) -> None:
    other = s.model_copy(update={"jwt_private_key_pem": type(s.jwt_private_key_pem)(generate_private_key_pem())})
    assert decode_access_token(s, issue_access_token(other, _claims())) is None


def test_access_token_rejects_alg_none_and_hs256(s: Settings) -> None:
    payload = {
        "sub": str(uuid.uuid4()),
        "sid": str(uuid.uuid4()),
        "typ": "access",
        "aud": s.jwt_audience,
        "iss": s.jwt_issuer,
        "iat": int(time.time()),
        "nbf": int(time.time()),
        "exp": int(time.time()) + 60,
    }
    unsigned = jwt.encode(payload, key="", algorithm="none", headers={"kid": s.jwt_key_id})
    assert decode_access_token(s, unsigned) is None
    hs = jwt.encode(payload, "x" * 32, algorithm="HS256", headers={"kid": s.jwt_key_id})
    assert decode_access_token(s, hs) is None


def test_access_token_rejects_expired(s: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime, timedelta

    from examverse_api.identity import tokens

    past = datetime.now(UTC) - timedelta(minutes=20)
    monkeypatch.setattr(tokens, "utcnow", lambda: past)
    tok = issue_access_token(s, _claims())  # 10-minute token issued 20 minutes ago
    monkeypatch.undo()
    assert decode_access_token(s, tok) is None


def test_access_token_rejects_wrong_audience_kid_and_tamper(s: Settings) -> None:
    expired = s.model_copy(update={"access_token_ttl_seconds": 60})
    tok = issue_access_token(expired, _claims())
    payload = jwt.decode(tok, options={"verify_signature": False})
    assert payload["exp"] - payload["iat"] == 60
    assert decode_access_token(s.model_copy(update={"jwt_audience": "other"}), tok) is None
    assert decode_access_token(s.model_copy(update={"jwt_key_id": "other"}), tok) is None
    assert decode_access_token(s, tok[:-4] + "AAAA") is None


# ---- passwords -------------------------------------------------------------------------------------------------
async def test_password_hash_is_argon2id_and_verifies(s: Settings) -> None:
    h = await passwords.hash_password(s, "a decent passphrase")
    assert h.startswith("$argon2id$")
    assert (await passwords.verify_password(s, h, "a decent passphrase"))[0] is True
    assert (await passwords.verify_password(s, h, "a decent passphrase "))[0] is False  # no trimming
    assert (await passwords.verify_password(s, None, "anything"))[0] is False


async def test_password_hashing_does_not_block_the_event_loop(s: Settings) -> None:
    """While hashes run, other coroutines keep getting scheduled (the hash runs in a worker thread)."""
    import asyncio
    import itertools
    import time

    slow = s.model_copy(update={"argon2_time_cost": 3, "argon2_memory_kib": 65536})
    # A hash run on the loop would stall it for at least one whole hash. Measure that, so the
    # limit separates "blocking" from ordinary OS scheduling noise on a busy machine.
    t0 = time.perf_counter()
    passwords.hasher(slow).hash("calibration passphrase")
    one_hash = time.perf_counter() - t0
    ticks: list[float] = []

    async def ticker() -> None:
        while True:
            ticks.append(time.perf_counter())
            await asyncio.sleep(0.005)

    t = asyncio.create_task(ticker())
    start = time.perf_counter()
    await asyncio.gather(*(passwords.hash_password(slow, f"passphrase number {i}") for i in range(6)))
    elapsed = time.perf_counter() - start
    t.cancel()
    gaps = [b - a for a, b in itertools.pairwise(ticks)]
    assert one_hash > 0.05, "hashing was unexpectedly fast; test would prove nothing"
    assert elapsed > one_hash
    assert max(gaps) < one_hash / 2, f"event loop stalled for {max(gaps):.3f}s (one hash: {one_hash:.3f}s)"


@pytest.mark.parametrize("pw", ["short", "password", "12345678", "examverse1", "aditya1234"])
def test_password_policy_rejects(pw: str) -> None:
    with pytest.raises(Problem) as e:
        passwords.check_policy(pw, email="aditya@example.test", display_name=None)
    assert e.value.code == "weak_password"


@pytest.mark.parametrize("pw", ["correct horse battery", "Tr0ub4dor&3 but longer", "अभ्यास करते रहो 2026", "x" * 128])
def test_password_policy_accepts_long_and_unicode(pw: str) -> None:
    passwords.check_policy(pw, email="someone@example.test", display_name="Someone")


def test_password_policy_max_length() -> None:
    with pytest.raises(Problem):
        passwords.check_policy("x" * 129, email=None, display_name=None)


def test_common_password_list_loaded() -> None:
    assert len(passwords._common()) > 1000


# ---- TOTP ------------------------------------------------------------------------------------------------------
def test_totp_accepts_adjacent_steps_and_blocks_replay() -> None:
    secret = totp.new_secret()
    now = time.time()
    code = pyotp.TOTP(secret).at(now)
    step = totp.verify(secret, code, None, now)
    assert step == int(now // 30)
    assert totp.verify(secret, code, step, now) is None  # replay
    assert totp.verify(secret, pyotp.TOTP(secret).at(now - 30), None, now) is not None
    assert totp.verify(secret, pyotp.TOTP(secret).at(now - 90), None, now) is None
    assert totp.verify(secret, "12345", None, now) is None and totp.verify(secret, "abcdef", None, now) is None


def test_totp_secret_encryption_bound_to_user(s: Settings) -> None:
    secret = totp.new_secret()
    u1, u2 = uuid.uuid4(), uuid.uuid4()
    blob = totp.encrypt_secret(s, u1, secret)
    assert secret.encode() not in blob
    assert totp.decrypt_secret(s, u1, blob) == secret
    with pytest.raises(InvalidTag):  # swapping blobs between users fails authentication
        totp.decrypt_secret(s, u2, blob)


def test_secretbox_rejects_tampering(s: Settings) -> None:
    box = SecretBox(b64url_decode(s.data_encryption_key.get_secret_value()))
    blob = bytearray(box.encrypt(b"hello", b"aad"))
    blob[-1] ^= 1
    with pytest.raises(InvalidTag):
        box.decrypt(bytes(blob), b"aad")
    with pytest.raises(InvalidTag):
        box.decrypt(box.encrypt(b"hello", b"aad"), b"other aad")
    with pytest.raises(ValueError, match="32 bytes"):
        SecretBox(b"short")


# ---- signed tokens ---------------------------------------------------------------------------------------------
def test_signed_token_purpose_binding_expiry_and_tamper(s: Settings) -> None:
    uid = uuid.uuid4()
    tok = signed.make(s, purpose="verify_email", user_id=uid, binding=signed.binding_of("a@b.test"), ttl_seconds=60)
    claims = signed.read(s, tok, purpose="verify_email")
    assert claims is not None and claims.user_id == uid and claims.binding == signed.binding_of("a@b.test")
    assert signed.read(s, tok, purpose="reset_password") is None
    assert signed.read(s, tok[:-2] + "xx", purpose="verify_email") is None
    expired = signed.make(s, purpose="verify_email", user_id=uid, binding="b", ttl_seconds=-1)
    assert signed.read(s, expired, purpose="verify_email") is None
    assert signed.read(s, "garbage", purpose="verify_email") is None


@hsettings(max_examples=200, deadline=None)
@given(st.text(max_size=300))
def test_signed_read_never_raises(junk: str) -> None:
    get_settings.cache_clear()
    assert signed.read(get_settings(), junk, purpose="verify_email") is None


# ---- age bands -------------------------------------------------------------------------------------------------
def test_age_band_boundaries() -> None:
    today = date(2026, 12, 14)
    assert age_band_for(date(2008, 12, 14), today).value == "ADULT"  # 18th birthday today
    assert age_band_for(date(2008, 12, 15), today).value == "MINOR"  # turns 18 tomorrow
    with pytest.raises(Problem):
        age_band_for(date(2027, 1, 1), today)
    with pytest.raises(Problem):
        age_band_for(date(1890, 1, 1), today)


# ---- logging ---------------------------------------------------------------------------------------------------
def test_log_redaction() -> None:
    event = {
        "event": "x",
        "password": "p",
        "refresh_token": "t",
        "user_email": "e",
        "code": "123456",
        "status_code": 200,
        "Authorization": "Bearer y",
        "date_of_birth": "2000-01-01",
        "path": "/api",
    }
    out = redact(None, "info", dict(event))
    for k in ("password", "refresh_token", "user_email", "code", "Authorization", "date_of_birth"):
        assert out[k] == REDACTED, k
    assert out["status_code"] == 200 and out["path"] == "/api" and out["event"] == "x"


@pytest.mark.parametrize("env", ["staging", "production"])
def test_deployed_settings_guards(env: str) -> None:
    from tests.conftest import deployed_settings

    assert deployed_settings(env).environment == env  # the baseline passes
    cases: list[tuple[dict[str, object], str]] = [
        ({"debug": True}, "debug"),
        ({"cookie_secure": False}, "cookie_secure"),
        ({"allowed_origins": ["http://x.example"]}, "allowed_origins"),
        ({"public_base_url": "http://x.example"}, "public_base_url"),
        ({"jwt_key_id": "dev-1"}, "signing key"),
        ({"valkey_url": None}, "valkey_url"),
        ({"breached_password_check": "off"}, "breached_password_check"),
        ({"hmac_key": "c2hvcnQ"}, "hmac_key"),
        ({"data_encryption_key": "not base64!"}, "data_encryption_key"),
        ({"rate_limit_multiplier": 50}, "rate_limit_multiplier"),
        ({"enable_dev_routes": True}, "enable_dev_routes"),
        ({"database_public_url": None}, "database_public_url"),
    ]
    for overrides, message in cases:
        with pytest.raises(ValueError, match=message):
            deployed_settings(env, **overrides)
    assert Settings(environment="test", rate_limit_multiplier=50).rate_limit_multiplier == 50


def test_environment_has_no_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """A deploy that forgets EXAMVERSE_ENVIRONMENT must not start as "development" (security review H1)."""
    monkeypatch.delenv("EXAMVERSE_ENVIRONMENT")
    with pytest.raises(ValueError, match="environment"):
        Settings(_env_file=None)


def test_exception_logs_have_no_frame_locals_and_scrub_quoted_values(capsys: pytest.CaptureFixture[str]) -> None:
    import structlog

    from examverse_api.core.logging import configure_logging

    configure_logging("test")

    def failing_signup() -> None:
        password = "hunter2-very-secret"  # a local that must never reach the log
        raise RuntimeError(
            f"duplicate key: Key (email)=(private.person@example.test) already exists; phone 9876543210 {len(password)}"
        )

    try:
        failing_signup()
    except RuntimeError:
        structlog.get_logger("test").exception("boom")
    out = capsys.readouterr().out
    assert "boom" in out and "RuntimeError" in out and "failing_signup" in out
    for forbidden in ("hunter2-very-secret", "private.person", "example.test", "9876543210", '"locals"'):
        assert forbidden not in out, forbidden
    assert "Key (email)=([redacted])" in out
