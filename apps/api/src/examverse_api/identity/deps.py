"""Authentication and authorisation dependencies (V8.2, V8.3).

Every route declares a policy: `public_route` or a dependency returned by `require_user(...)`. The access cookie is
verified, then the session row (revocation, idle/absolute expiry) and the user (account state) are checked on every
request, so logout, suspension and reuse detection take effect immediately.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select

from examverse_api.core.config import get_settings
from examverse_api.core.deps import SessionDep
from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.core.ratelimit import get_limiter
from examverse_api.identity.cookies import ACCESS_COOKIE
from examverse_api.identity.models import (
    STAFF_ROLES,
    TOTP_REQUIRED_ROLES,
    AccountState,
    Role,
    User,
    UserRole,
    UserSession,
)
from examverse_api.identity.tokens import decode_access_token
from examverse_api.platform.audit import Actor

ACTIVE_STATES = frozenset({AccountState.ACTIVE, AccountState.ACTIVE_MINOR})


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    session_id: uuid.UUID
    roles: frozenset[str]
    age_band: str
    account_state: str
    amr: frozenset[str]
    email: str | None
    display_name: str

    @property
    def is_staff(self) -> bool:
        return bool(self.roles & STAFF_ROLES)

    @property
    def top_role(self) -> str:
        for r in ("SUPER_ADMIN", "ADMIN", "CONTENT_MANAGER", "QUESTION_REVIEWER", "GUARDIAN", "STUDENT"):
            if r in self.roles:
                return r
        return "NONE"

    def actor(self, ip_hash: bytes | None = None) -> Actor:
        return Actor(user_id=self.user_id, role=self.top_role, ip_hash=ip_hash)


async def load_principal(request: Request, db: SessionDep) -> Principal | None:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        return None
    settings = get_settings()
    claims = decode_access_token(settings, token)
    if claims is None:
        return None
    now = utcnow()
    row = (
        await db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.id == claims.session_id, UserSession.user_id == claims.user_id)
        )
    ).one_or_none()
    if row is None:
        return None
    sess, user = row
    if sess.revoked_at is not None or sess.expires_at <= now or sess.idle_expires_at <= now or user.deleted_at:
        return None
    # Roles come from the database, not the token, so a revocation applies to the very next request.
    role_codes = (
        (
            await db.execute(
                select(Role.code)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user.id, UserRole.revoked_at.is_(None))
            )
        )
        .scalars()
        .all()
    )
    return Principal(
        user_id=user.id,
        session_id=sess.id,
        roles=frozenset(role_codes),
        age_band=user.age_band,
        account_state=user.account_state,
        amr=frozenset(claims.amr),
        email=user.email,
        display_name=user.display_name,
    )


OptionalPrincipal = Annotated[Principal | None, Depends(load_principal)]


def require_user(
    *,
    roles: Iterable[str] | None = None,
    states: Iterable[str] = ACTIVE_STATES,
    enforce_staff_mfa: bool = True,
) -> Callable[..., Awaitable[Principal]]:
    """Dependency factory. `roles=None` means any authenticated user in an allowed account state."""
    role_set = frozenset(roles) if roles is not None else None
    state_set = frozenset(states)

    async def _dep(principal: OptionalPrincipal) -> Principal:
        if principal is None:
            raise Problem(401, "unauthenticated", "Sign in to continue.")
        settings = get_settings()
        await get_limiter().check(
            "user",
            str(principal.user_id),
            settings.user_rate_limit * settings.rate_limit_multiplier,
            settings.user_rate_window_seconds,
        )
        if principal.account_state not in state_set:
            raise Problem(
                403, "account_state_forbids", f"Not available while the account is {principal.account_state}."
            )
        if role_set is not None and not (principal.roles & role_set):
            raise Problem(403, "forbidden", "You do not have permission for this action.")
        if enforce_staff_mfa and (principal.roles & TOTP_REQUIRED_ROLES) and "otp" not in principal.amr:
            raise Problem(403, "mfa_required", "Set up and use two-step sign-in to continue.")
        return principal

    _dep.__access_policy__ = "authenticated"  # type: ignore[attr-defined]
    _dep.__allowed_roles__ = role_set  # type: ignore[attr-defined]  # read by the authorisation-matrix test
    return _dep
