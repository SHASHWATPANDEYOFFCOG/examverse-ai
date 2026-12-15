"""Identity use cases: registration, email verification, login, refresh rotation, logout, password reset/change,
TOTP, sessions. Each public function runs inside the caller's DB session and commits once at the end."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import structlog
from fastapi import Request
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.config import Settings
from examverse_api.core.crypto import b64url_decode, hmac_sha256, random_token, sha256
from examverse_api.core.errors import Problem
from examverse_api.core.ids import new_id, utcnow
from examverse_api.core.ratelimit import client_ip, get_limiter
from examverse_api.identity import passwords, signed, totp
from examverse_api.identity.guardian_verifier import guardian_verification_available
from examverse_api.identity.models import (
    STAFF_ROLES,
    TOTP_REQUIRED_ROLES,
    AccountState,
    AgeBand,
    ConsentRecord,
    PrivacyNotice,
    Role,
    RoleCode,
    User,
    UserRole,
    UserSession,
)
from examverse_api.identity.schemas import LoginIn, RegisterIn
from examverse_api.identity.tokens import AccessClaims, issue_access_token
from examverse_api.platform import audit, flags
from examverse_api.platform.audit import Actor
from examverse_api.platform.notifications import Mailer

log = structlog.get_logger("examverse.identity")

VERIFY_TTL = 24 * 3600
RESET_TTL = 30 * 60
MAX_AGE_YEARS = 120


# ---- helpers ---------------------------------------------------------------------------------------------------
def ip_hash(settings: Settings, request: Request) -> bytes:
    return hmac_sha256(b64url_decode(settings.hmac_key.get_secret_value()) + b"|ip", client_ip(request))[:16]


def ua_summary(request: Request) -> str | None:
    ua = request.headers.get("user-agent", "")
    if not ua:
        return None
    browser = next((b for b in ("Edg", "Firefox", "Chrome", "Safari") if b in ua), "Other")
    os_name = next((o for o in ("Android", "iPhone", "iPad", "Windows", "Mac OS", "Linux") if o in ua), "Other")
    return f"{ {'Edg': 'Edge'}.get(browser, browser) } on {os_name}"[:60]


def age_on(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def age_band_for(dob: date, today: date | None = None) -> AgeBand:
    today = today or utcnow().date()
    if dob > today or age_on(dob, today) > MAX_AGE_YEARS:
        raise Problem(
            422, "invalid_date_of_birth", errors=[{"field": "date_of_birth", "message": "Enter a real date of birth."}]
        )
    return AgeBand.MINOR if age_on(dob, today) < 18 else AgeBand.ADULT


async def role_codes(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    rows = await db.execute(
        select(Role.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id, UserRole.revoked_at.is_(None))
    )
    return sorted(rows.scalars().all())


async def role_id(db: AsyncSession, code: str) -> uuid.UUID:
    rid = (await db.execute(select(Role.id).where(Role.code == code))).scalar_one_or_none()
    if rid is None:
        raise RuntimeError(f"role {code} is not seeded")
    return rid


async def current_notice(db: AsyncSession, notice_type: str, language: str) -> PrivacyNotice | None:
    return (
        await db.execute(
            select(PrivacyNotice)
            .where(
                PrivacyNotice.notice_type == notice_type,
                PrivacyNotice.language == language,
                PrivacyNotice.retired_at.is_(None),
            )
            .order_by(PrivacyNotice.effective_from.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


def verification_link(settings: Settings, user: User) -> str:
    token = signed.make(
        settings, purpose="verify_email", user_id=user.id, binding=signed.binding_of(user.email), ttl_seconds=VERIFY_TTL
    )
    return f"{settings.public_base_url}/verify-email?token={token}"


# ---- registration ----------------------------------------------------------------------------------------------
async def register(db: AsyncSession, settings: Settings, mailer: Mailer, data: RegisterIn, request: Request) -> None:
    band = age_band_for(data.date_of_birth)
    if data.account_type == "GUARDIAN" and band is not AgeBand.ADULT:
        raise Problem(
            422,
            "guardian_must_be_adult",
            errors=[{"field": "date_of_birth", "message": "A guardian must be 18 or older."}],
        )
    # Two independent locks: the flag, and a guardian verification method that actually exists here (Q5). Without one
    # a minor's account could never be consented, so nothing about them is collected.
    if band is AgeBand.MINOR and not (
        guardian_verification_available(settings) and await flags.is_enabled(db, flags.MINOR_REGISTRATION)
    ):
        raise Problem(403, "minor_registration_unavailable", "Registration for users under 18 is not open yet.")
    passwords.check_policy(data.password, email=data.email, display_name=data.display_name)
    if await passwords.is_breached(settings, data.password):
        raise Problem(
            422,
            "weak_password",
            errors=[{"field": "password", "message": "This password appeared in a data breach. Choose another."}],
        )

    if band is AgeBand.ADULT:
        given = {c.purpose: c.notice_id for c in data.consents}
        if "ACCOUNT" not in given:
            raise Problem(
                422,
                "consent_required",
                errors=[{"field": "consents", "message": "Accept the privacy notice to create an account."}],
            )
        valid_ids = set(
            (
                await db.execute(
                    select(PrivacyNotice.id).where(
                        PrivacyNotice.notice_type == "GENERAL", PrivacyNotice.retired_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        if any(nid not in valid_ids for nid in given.values()):
            raise Problem(422, "notice_outdated", "The privacy notice changed. Reload and review it again.")

    existing = (
        await db.execute(select(User).where(User.email == data.email, User.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if existing is not None:
        # No account enumeration (V6.3.x): same response and the same work (one Argon2 hash, as for a new account,
        # so the timing matches); the owner of the address is told instead.
        await passwords.hash_password(settings, data.password)
        await mailer.send(
            db,
            user_id=existing.id,
            to=data.email,
            template_key="account_exists",
            data={"login_url": f"{settings.public_base_url}/login"},
        )
        await db.commit()
        return

    user = User(
        id=new_id(),
        email=data.email,
        password_hash=await passwords.hash_password(settings, data.password),
        display_name=data.display_name,
        date_of_birth=data.date_of_birth,
        age_band=band.value,
        account_state=AccountState.PENDING_EMAIL.value,
        preferred_language=data.preferred_language,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=await role_id(db, data.account_type)))
    if band is AgeBand.ADULT:
        for c in data.consents:
            db.add(
                ConsentRecord(
                    data_principal_user_id=user.id,
                    given_by_user_id=user.id,
                    purpose=c.purpose,
                    action="GRANT",
                    notice_id=c.notice_id,
                    method="CHECKBOX",
                )
            )
    await audit.record(
        db,
        actor=Actor(user.id, data.account_type, ip_hash(settings, request)),
        action="user.registered",
        entity_type="user",
        entity_id=user.id,
        after={
            "age_band": band.value,
            "account_type": data.account_type,
            "consents": sorted(c.purpose for c in data.consents),
        },
    )
    await mailer.send(
        db,
        user_id=user.id,
        to=data.email,
        template_key="verify_email",
        data={"link": verification_link(settings, user)},
    )
    await db.commit()


async def verify_email(db: AsyncSession, settings: Settings, token: str) -> None:
    claims = signed.read(settings, token, purpose="verify_email")
    if claims is None:
        raise Problem(400, "invalid_token", "This link is invalid or has expired.")
    user = await db.get(User, claims.user_id, with_for_update=True)
    if user is None or user.deleted_at is not None or signed.binding_of(user.email) != claims.binding:
        raise Problem(400, "invalid_token", "This link is invalid or has expired.")
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    if user.account_state == AccountState.PENDING_EMAIL:
        if user.age_band == AgeBand.MINOR:
            from examverse_api.identity.consent import minor_has_account_consent  # avoid import cycle

            user.account_state = (
                AccountState.ACTIVE_MINOR
                if await minor_has_account_consent(db, user.id)
                else AccountState.PENDING_GUARDIAN_CONSENT
            ).value
        else:
            user.account_state = AccountState.ACTIVE.value
        user.version += 1
    await audit.record(
        db,
        actor=Actor(user.id, None),
        action="user.email_verified",
        entity_type="user",
        entity_id=user.id,
        after={"account_state": user.account_state},
    )
    await db.commit()


# ---- sessions ---------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class IssuedSession:
    access_token: str
    refresh_token: str
    refresh_max_age: int
    session_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class AccessOnly:
    """A concurrent refresh inside the grace window: a new access token; the browser keeps its refresh cookie."""

    access_token: str
    session_id: uuid.UUID


def _lifetimes(settings: Settings, roles: list[str]) -> tuple[int, int, int]:
    if set(roles) & STAFF_ROLES:
        return settings.staff_session_idle_seconds, settings.staff_session_absolute_seconds, settings.max_sessions_staff
    return (
        settings.student_session_idle_seconds,
        settings.student_session_absolute_seconds,
        settings.max_sessions_student,
    )


async def _create_session(
    db: AsyncSession, settings: Settings, user: User, roles: list[str], amr: list[str], request: Request
) -> IssuedSession:
    idle, absolute, max_sessions = _lifetimes(settings, roles)
    now = utcnow()
    active = (
        (
            await db.execute(
                select(UserSession)
                .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None), UserSession.expires_at > now)
                .order_by(UserSession.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    for old in active[: max(0, len(active) - max_sessions + 1)]:
        old.revoked_at, old.revoke_reason = now, "SESSION_LIMIT"
    refresh = random_token(32)
    sess = UserSession(
        id=new_id(),
        user_id=user.id,
        refresh_token_hash=sha256(refresh),
        family_id=new_id(),
        amr=amr,
        rotated_at=now,
        expires_at=now + timedelta(seconds=absolute),
        idle_expires_at=now + timedelta(seconds=min(idle, absolute)),
        ip_hash=ip_hash(settings, request),
        user_agent_summary=ua_summary(request),
    )
    db.add(sess)
    await db.flush()
    access = issue_access_token(settings, AccessClaims(user.id, sess.id, tuple(roles), user.age_band, tuple(amr)))
    return IssuedSession(access, refresh, min(idle, absolute), sess.id)


INVALID_CREDENTIALS = (
    "Email or password is incorrect, or sign-in is paused after repeated attempts. "
    "Wait a few minutes or reset your password."
)


async def login(
    db: AsyncSession, settings: Settings, data: LoginIn, request: Request
) -> tuple[User | None, list[str], IssuedSession | None]:
    """Returns (user, roles, session). session is None when a TOTP code is still needed."""
    await get_limiter().check("login-account", data.email.lower(), limit=10, window_seconds=900)
    user = (
        await db.execute(select(User).where(User.email == data.email, User.deleted_at.is_(None)).with_for_update())
    ).scalar_one_or_none()
    now = utcnow()
    # The password is always checked (same work for every case), and a locked account answers exactly like a wrong
    # password, so neither timing nor status says whether an address has an account (V6.3.8).
    ok, needs_rehash = await passwords.verify_password(settings, user.password_hash if user else None, data.password)
    actor_ip = ip_hash(settings, request)
    locked = user is not None and user.locked_until is not None and user.locked_until > now
    if user is None or not ok or locked:
        if user is not None and not locked:
            await _register_failure(db, settings, user, actor_ip, "password")
            await db.commit()
        raise Problem(401, "invalid_credentials", INVALID_CREDENTIALS)
    if user.account_state in (AccountState.SUSPENDED, AccountState.DELETED, AccountState.PENDING_DELETION):
        raise Problem(403, "account_unavailable", "This account cannot sign in. Contact support.")
    amr = ["pwd"]
    if user.totp_enabled_at is not None and user.totp_secret_enc is not None:
        if not data.totp_code:
            return None, [], None
        step = totp.verify(
            totp.decrypt_secret(settings, user.id, user.totp_secret_enc), data.totp_code, user.totp_last_step
        )
        if step is None:
            await _register_failure(db, settings, user, actor_ip, "totp")
            await db.commit()
            raise Problem(401, "invalid_totp", "The two-step code is incorrect or already used.")
        user.totp_last_step = step
        amr.append("otp")
    if needs_rehash:
        user.password_hash = await passwords.hash_password(settings, data.password)
    user.failed_login_count, user.locked_until, user.last_active_at = 0, None, now
    roles = await role_codes(db, user.id)
    issued = await _create_session(db, settings, user, roles, amr, request)
    await audit.record(
        db,
        actor=Actor(user.id, None, actor_ip),
        action="auth.login_succeeded",
        entity_type="user",
        entity_id=user.id,
        after={"amr": amr, "session_id": str(issued.session_id)},
    )
    await db.commit()
    return user, roles, issued


async def _register_failure(db: AsyncSession, settings: Settings, user: User, actor_ip: bytes, factor: str) -> None:
    user.failed_login_count += 1
    if user.failed_login_count >= settings.login_max_failures:
        extra = user.failed_login_count - settings.login_max_failures
        user.locked_until = utcnow() + timedelta(seconds=min(3600, settings.login_lockout_base_seconds * (2**extra)))
    await audit.record(
        db,
        actor=Actor(user.id, None, actor_ip),
        action="auth.login_failed",
        entity_type="user",
        entity_id=user.id,
        after={"factor": factor, "failed_count": user.failed_login_count},
    )


# Two tabs (or a tab and the service worker) refreshing at the same moment send the same cookie; the second waits on
# the row lock and then finds it already rotated. Within this window that is concurrency, not theft: it gets a new
# access token and the refresh cookie the first response set is left alone. After it, it is treated as reuse.
REFRESH_GRACE = timedelta(seconds=20)


async def _usable_session_user(db: AsyncSession, sess: UserSession, now: datetime) -> User:
    if sess.revoked_at is not None or sess.expires_at <= now or sess.idle_expires_at <= now:
        raise Problem(401, "unauthenticated", "Sign in to continue.")
    user = await db.get(User, sess.user_id)
    if (
        user is None
        or user.deleted_at is not None
        or user.account_state in (AccountState.SUSPENDED, AccountState.DELETED)
    ):
        sess.revoked_at, sess.revoke_reason = now, "ADMIN"
        await db.commit()
        raise Problem(401, "unauthenticated", "Sign in to continue.")
    return user


async def refresh(
    db: AsyncSession, settings: Settings, refresh_token: str, request: Request
) -> IssuedSession | AccessOnly:
    h = sha256(refresh_token)
    now = utcnow()
    sess = (
        await db.execute(select(UserSession).where(UserSession.refresh_token_hash == h).with_for_update())
    ).scalar_one_or_none()
    if sess is None:
        reused = (
            await db.execute(select(UserSession).where(UserSession.previous_token_hash == h).with_for_update())
        ).scalar_one_or_none()
        if reused is not None and reused.revoked_at is None and now - reused.rotated_at <= REFRESH_GRACE:
            user = await _usable_session_user(db, reused, now)
            roles = await role_codes(db, user.id)
            access = issue_access_token(
                settings, AccessClaims(user.id, reused.id, tuple(roles), user.age_band, tuple(reused.amr))
            )
            await db.commit()
            return AccessOnly(access, reused.id)
        if reused is not None and reused.revoked_at is None:
            reused.revoked_at, reused.revoke_reason = now, "REUSE_DETECTED"
            await audit.record(
                db,
                actor=Actor(reused.user_id, None, ip_hash(settings, request)),
                action="auth.refresh_reuse_detected",
                entity_type="session",
                entity_id=reused.id,
            )
            await db.commit()
            log.warning("refresh_token_reuse_detected", session_id=str(reused.id))
            raise Problem(401, "session_revoked", "Your session was ended for safety. Sign in again.")
        raise Problem(401, "unauthenticated", "Sign in to continue.")
    user = await _usable_session_user(db, sess, now)
    roles = await role_codes(db, user.id)
    idle, _, _ = _lifetimes(settings, roles)
    new_refresh = random_token(32)
    sess.previous_token_hash, sess.refresh_token_hash, sess.rotated_at = (
        sess.refresh_token_hash,
        sha256(new_refresh),
        now,
    )
    sess.idle_expires_at = min(sess.expires_at, now + timedelta(seconds=idle))
    user.last_active_at = now
    access = issue_access_token(settings, AccessClaims(user.id, sess.id, tuple(roles), user.age_band, tuple(sess.amr)))
    await db.commit()
    return IssuedSession(access, new_refresh, int((sess.idle_expires_at - now).total_seconds()), sess.id)


async def logout(db: AsyncSession, refresh_token: str | None, session_id: uuid.UUID | None) -> None:
    now = utcnow()
    stmt = None
    if session_id is not None:
        stmt = select(UserSession).where(UserSession.id == session_id)
    elif refresh_token:
        stmt = select(UserSession).where(UserSession.refresh_token_hash == sha256(refresh_token))
    if stmt is None:
        return
    sess = (await db.execute(stmt)).scalar_one_or_none()
    if sess is not None and sess.revoked_at is None:
        sess.revoked_at, sess.revoke_reason = now, "LOGOUT"
        await audit.record(
            db, actor=Actor(sess.user_id, None), action="auth.logout", entity_type="session", entity_id=sess.id
        )
        await db.commit()


async def revoke_all_sessions(
    db: AsyncSession, user_id: uuid.UUID, reason: str, *, except_session: uuid.UUID | None = None
) -> int:
    stmt = (
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow(), revoke_reason=reason)
    )
    if except_session is not None:
        stmt = stmt.where(UserSession.id != except_session)
    result = await db.execute(stmt)
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


# ---- password reset / change -------------------------------------------------------------------------------------
async def forgot_password(db: AsyncSession, settings: Settings, mailer: Mailer, email: str) -> None:
    await get_limiter().check("forgot-account", email.lower(), limit=3, window_seconds=3600)
    user = (await db.execute(select(User).where(User.email == email, User.deleted_at.is_(None)))).scalar_one_or_none()
    if user is None or user.password_hash is None:
        return
    token = signed.make(
        settings,
        purpose="reset_password",
        user_id=user.id,
        binding=signed.binding_of(user.password_hash),
        ttl_seconds=RESET_TTL,
    )
    try:
        await mailer.send(
            db,
            user_id=user.id,
            to=email,
            template_key="reset_password",
            data={"link": f"{settings.public_base_url}/reset-password?token={token}"},
        )
    except Problem as p:
        if p.code != "email_unavailable":
            raise
        # Answer exactly as for an unknown address (no account enumeration); operators see the failure here.
        log.error("password_reset_email_unavailable", user_id=str(user.id))
        return
    await audit.record(
        db, actor=Actor(user.id, None), action="auth.password_reset_requested", entity_type="user", entity_id=user.id
    )
    await db.commit()


async def reset_password(db: AsyncSession, settings: Settings, token: str, new_password: str) -> None:
    claims = signed.read(settings, token, purpose="reset_password")
    user = await db.get(User, claims.user_id, with_for_update=True) if claims else None
    if (
        claims is None
        or user is None
        or user.deleted_at is not None
        or signed.binding_of(user.password_hash) != claims.binding
    ):
        raise Problem(400, "invalid_token", "This link is invalid or has expired.")
    passwords.check_policy(new_password, email=user.email, display_name=user.display_name)
    if await passwords.is_breached(settings, new_password):
        raise Problem(
            422,
            "weak_password",
            errors=[{"field": "new_password", "message": "This password appeared in a data breach."}],
        )
    user.password_hash = await passwords.hash_password(settings, new_password)
    user.failed_login_count, user.locked_until = 0, None
    user.version += 1
    n = await revoke_all_sessions(db, user.id, "PASSWORD_CHANGE")
    await audit.record(
        db,
        actor=Actor(user.id, None),
        action="auth.password_reset",
        entity_type="user",
        entity_id=user.id,
        after={"sessions_revoked": n},
    )
    await db.commit()


async def change_password(
    db: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    current: str,
    new: str,
    end_others: bool,
) -> None:
    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise RuntimeError("user unexpectedly missing")
    ok, _ = await passwords.verify_password(settings, user.password_hash, current)
    if not ok:
        raise Problem(403, "reauth_failed", "Your current password is incorrect.")
    passwords.check_policy(new, email=user.email, display_name=user.display_name)
    if await passwords.is_breached(settings, new):
        raise Problem(
            422,
            "weak_password",
            errors=[{"field": "new_password", "message": "This password appeared in a data breach."}],
        )
    user.password_hash = await passwords.hash_password(settings, new)
    user.version += 1
    n = await revoke_all_sessions(db, user.id, "PASSWORD_CHANGE", except_session=session_id) if end_others else 0
    await audit.record(
        db,
        actor=Actor(user.id, None),
        action="auth.password_changed",
        entity_type="user",
        entity_id=user.id,
        after={"sessions_revoked": n},
    )
    await db.commit()


async def reauthenticate(db: AsyncSession, settings: Settings, user_id: uuid.UUID, password: str) -> None:
    user = await db.get(User, user_id)
    ok, _ = await passwords.verify_password(settings, user.password_hash if user else None, password)
    if not ok:
        raise Problem(403, "reauth_failed", "Your password is incorrect.")


# ---- TOTP -------------------------------------------------------------------------------------------------------
async def totp_setup(db: AsyncSession, settings: Settings, user_id: uuid.UUID) -> str:
    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise RuntimeError("user unexpectedly missing")
    if user.totp_enabled_at is not None:
        raise Problem(409, "totp_already_enabled", "Two-step sign-in is already on.")
    secret = totp.new_secret()
    user.totp_secret_enc = totp.encrypt_secret(settings, user.id, secret)
    await audit.record(
        db, actor=Actor(user.id, None), action="auth.totp_setup_started", entity_type="user", entity_id=user.id
    )
    await db.commit()
    return totp.provisioning_uri(secret, user.email or str(user.id))


async def totp_confirm(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID, session_id: uuid.UUID, code: str
) -> str:
    """Enable TOTP and upgrade the current session to MFA. Returns a fresh access token."""
    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise RuntimeError("user unexpectedly missing")
    if user.totp_enabled_at is not None or user.totp_secret_enc is None:
        raise Problem(409, "totp_not_pending", "Start two-step setup first.")
    step = totp.verify(totp.decrypt_secret(settings, user.id, user.totp_secret_enc), code, user.totp_last_step)
    if step is None:
        raise Problem(422, "invalid_totp", "The code is incorrect. Check your device time and try again.")
    user.totp_enabled_at, user.totp_last_step = utcnow(), step
    sess = await db.get(UserSession, session_id, with_for_update=True)
    if sess is None:
        raise RuntimeError("sess unexpectedly missing")
    if "otp" not in sess.amr:
        sess.amr = [*sess.amr, "otp"]
    roles = await role_codes(db, user.id)
    access = issue_access_token(settings, AccessClaims(user.id, sess.id, tuple(roles), user.age_band, tuple(sess.amr)))
    await audit.record(
        db, actor=Actor(user.id, None), action="auth.totp_enabled", entity_type="user", entity_id=user.id
    )
    await db.commit()
    return access


def requires_totp_setup(user: User, roles: list[str]) -> bool:
    return bool(set(roles) & TOTP_REQUIRED_ROLES) and user.totp_enabled_at is None


async def active_session_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    return int(
        (
            await db.execute(
                select(func.count())
                .select_from(UserSession)
                .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            )
        ).scalar_one()
    )


RoleCodeT = RoleCode
