"""Admin routes for M1: user lookup, roles, suspension, audit log, feature flags, privacy-request queue.

Rules (SECURITY_MODEL §3): ADMIN can grant/revoke every role except SUPER_ADMIN and ADMIN; only SUPER_ADMIN manages
those. Nobody changes their own roles or suspends themselves. The last active SUPER_ADMIN cannot be removed.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from examverse_api.core.config import get_settings
from examverse_api.core.deps import SessionDep
from examverse_api.core.envelope import Envelope, Page, PagedEnvelope, ok
from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.core.pagination import Cursor, Limit, decode_cursor, encode_cursor
from examverse_api.core.ratelimit import rate_limit
from examverse_api.identity import service
from examverse_api.identity.deps import Principal, require_user
from examverse_api.identity.guardian_verifier import guardian_verification_available
from examverse_api.identity.models import (
    STAFF_ROLES,
    AccountState,
    AgeBand,
    DataSubjectRequest,
    Role,
    RoleCode,
    User,
    UserRole,
)
from examverse_api.identity.schemas import (
    AdminChangeIn,
    AdminUserOut,
    Email,
    PrivacyRequestOut,
    RoleChangeIn,
    SuspendIn,
    TotpResetIn,
)
from examverse_api.platform import audit, flags
from examverse_api.platform.models import FeatureFlag  # read-only, for the response shape

router = APIRouter(tags=["admin"])

AdminUser = Annotated[Principal, Depends(require_user(roles=[RoleCode.ADMIN, RoleCode.SUPER_ADMIN]))]
PROTECTED_ROLES = frozenset({RoleCode.SUPER_ADMIN, RoleCode.ADMIN})
# Flags only SUPER_ADMIN may change, and only with a legal review reference to enable: Gemini (provider terms and
# under-18 users, project rules) and under-18 registration (guardian verification needs counsel, PROGRESS Q5).
PROTECTED_FLAGS = {flags.GEMINI: "legal_review_ref", flags.MINOR_REGISTRATION: "legal_review_ref"}


async def _admin_user_out(db: SessionDep, user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        account_state=user.account_state,
        age_band=user.age_band,
        roles=await service.role_codes(db, user.id),
        created_at=user.created_at,
        version=user.version,
        totp_enabled=user.totp_enabled_at is not None,
    )


async def _locked_target(
    db: SessionDep, principal: Principal, user_id: uuid.UUID, data: AdminChangeIn, *, self_code: str, self_msg: str
) -> tuple[User, list[str]]:
    """Shared checks for every admin change to an account: not yourself, the admin's own password (re-auth), the
    target exists, the change is based on its current version, and only a SUPER_ADMIN touches an ADMIN or
    SUPER_ADMIN account in any way (security review M5)."""
    if user_id == principal.user_id:
        raise Problem(403, self_code, self_msg)
    await service.reauthenticate(db, get_settings(), principal.user_id, data.password)
    target = (
        await db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)).with_for_update())
    ).scalar_one_or_none()
    if target is None:
        raise Problem(404, "not_found")
    roles = await service.role_codes(db, user_id)
    if set(roles) & PROTECTED_ROLES and RoleCode.SUPER_ADMIN not in principal.roles:
        raise Problem(403, "forbidden", "Only a super admin can change an admin's account.")
    if target.version != data.version:
        raise Problem(409, "version_conflict", "This account changed since you loaded it. Reload and try again.")
    return target, roles


REAUTH_LIMIT = Depends(rate_limit("reauth", 10, 600))


@router.get("/admin/users", response_model=PagedEnvelope[AdminUserOut])
async def list_users(
    principal: AdminUser,
    db: SessionDep,
    email: Annotated[Email | None, Query()] = None,
    user_id: Annotated[uuid.UUID | None, Query(alias="id")] = None,
    limit: Limit = 20,
    cursor: Cursor = None,
) -> PagedEnvelope[AdminUserOut]:
    """Exact email or id lookup, or a newest-first list. Minimal fields only (no date of birth, no phone)."""
    stmt = select(User).where(User.deleted_at.is_(None))
    if email is not None:
        stmt = stmt.where(User.email == email)
    if user_id is not None:
        stmt = stmt.where(User.id == user_id)
    pos = decode_cursor("admin-users", cursor)
    if pos is not None:
        try:
            stmt = stmt.where(User.id < uuid.UUID(str(pos["id"])))
        except (KeyError, ValueError):
            raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.") from None
    rows = (await db.execute(stmt.order_by(User.id.desc()).limit(limit + 1))).scalars().all()
    page, more = rows[:limit], len(rows) > limit
    data = [await _admin_user_out(db, u) for u in page]
    nxt = encode_cursor("admin-users", {"id": str(page[-1].id)}) if more and page else None
    return PagedEnvelope[AdminUserOut](data=data, meta=Page(next_cursor=nxt, has_more=more))


@router.post("/admin/users/{user_id}/roles", response_model=Envelope[AdminUserOut], dependencies=[REAUTH_LIMIT])
async def change_role(
    user_id: uuid.UUID, data: RoleChangeIn, principal: AdminUser, db: SessionDep
) -> Envelope[AdminUserOut]:
    if user_id == principal.user_id:
        raise Problem(403, "cannot_change_own_roles", "You cannot change your own roles.")
    if data.role in PROTECTED_ROLES and RoleCode.SUPER_ADMIN not in principal.roles:
        raise Problem(403, "forbidden", "Only a super admin can manage this role.")
    target, before = await _locked_target(
        db, principal, user_id, data, self_code="cannot_change_own_roles", self_msg="You cannot change your own roles."
    )
    if data.action == "GRANT" and target.age_band != AgeBand.ADULT:
        if data.role == RoleCode.GUARDIAN:
            raise Problem(422, "guardian_must_be_adult", "A guardian must be 18 or older.")
        if data.role in STAFF_ROLES:
            raise Problem(422, "staff_must_be_adult", "Staff roles need an adult account.")
    rid = await service.role_id(db, data.role)
    existing = (
        await db.execute(select(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == rid).with_for_update())
    ).scalar_one_or_none()
    if data.action == "GRANT":
        if existing is None:
            db.add(UserRole(user_id=user_id, role_id=rid, granted_by=principal.user_id))
        elif existing.revoked_at is not None:
            existing.revoked_at, existing.granted_by, existing.granted_at = None, principal.user_id, utcnow()
    else:
        if existing is None or existing.revoked_at is not None:
            raise Problem(409, "role_not_held", "The user does not hold this role.")
        if data.role == RoleCode.SUPER_ADMIN:
            # Lock every active SUPER_ADMIN grant before counting, so two super admins revoking each other at the
            # same moment cannot both succeed and leave none: the second waits, then sees the first's revocation.
            holders = set(
                (
                    await db.execute(
                        select(UserRole.user_id)
                        .join(Role, Role.id == UserRole.role_id)
                        .where(Role.code == RoleCode.SUPER_ADMIN, UserRole.revoked_at.is_(None))
                        .with_for_update(of=UserRole)
                    )
                )
                .scalars()
                .all()
            )
            if principal.user_id not in holders:
                raise Problem(403, "forbidden", "Only a super admin can manage this role.")
            if not holders - {user_id}:
                raise Problem(409, "last_super_admin", "At least one super admin must remain.")
        existing.revoked_at = utcnow()
    target.version += 1
    await db.flush()
    after = await service.role_codes(db, user_id)
    # Privilege changes end the target's sessions so new tokens carry the new role set and session lifetimes.
    await service.revoke_all_sessions(db, user_id, "ADMIN")
    await audit.record(
        db,
        actor=principal.actor(),
        action=f"admin.role_{data.action.lower()}",
        entity_type="user",
        entity_id=user_id,
        before={"roles": before},
        after={"roles": after, "role": data.role},
    )
    await db.commit()
    return ok(await _admin_user_out(db, target))


@router.post("/admin/users/{user_id}/suspend", response_model=Envelope[AdminUserOut], dependencies=[REAUTH_LIMIT])
async def suspend(user_id: uuid.UUID, data: SuspendIn, principal: AdminUser, db: SessionDep) -> Envelope[AdminUserOut]:
    target, _ = await _locked_target(
        db, principal, user_id, data, self_code="cannot_suspend_self", self_msg="You cannot suspend your own account."
    )
    before = target.account_state
    target.account_state = AccountState.SUSPENDED.value
    target.version += 1
    n = await service.revoke_all_sessions(db, user_id, "ADMIN")
    await audit.record(
        db,
        actor=principal.actor(),
        action="admin.user_suspended",
        entity_type="user",
        entity_id=user_id,
        before={"account_state": before},
        after={"account_state": target.account_state, "reason": data.reason, "sessions_revoked": n},
    )
    await db.commit()
    return ok(await _admin_user_out(db, target))


@router.post("/admin/users/{user_id}/totp-reset", response_model=Envelope[AdminUserOut], dependencies=[REAUTH_LIMIT])
async def reset_totp(
    user_id: uuid.UUID, data: TotpResetIn, principal: AdminUser, db: SessionDep
) -> Envelope[AdminUserOut]:
    """Recovery for a lost authenticator: turns two-step sign-in off and signs the account out everywhere. The owner
    (staff must) sets it up again at next sign-in. Only a SUPER_ADMIN may do this for an ADMIN or SUPER_ADMIN."""
    target, _ = await _locked_target(
        db,
        principal,
        user_id,
        data,
        self_code="cannot_reset_own_totp",
        self_msg="You cannot reset your own two-step sign-in.",
    )
    if target.totp_enabled_at is None and target.totp_secret_enc is None:
        raise Problem(409, "totp_not_enabled", "Two-step sign-in is not on for this account.")
    target.totp_secret_enc, target.totp_enabled_at, target.totp_last_step = None, None, None
    target.version += 1
    n = await service.revoke_all_sessions(db, user_id, "ADMIN")
    await audit.record(
        db,
        actor=principal.actor(),
        action="admin.totp_reset",
        entity_type="user",
        entity_id=user_id,
        after={"reason": data.reason, "sessions_revoked": n},
    )
    await db.commit()
    return ok(await _admin_user_out(db, target))


class AuditOut(BaseModel):
    id: uuid.UUID
    seq: int
    occurred_at: datetime
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    request_id: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


@router.get("/audit", response_model=PagedEnvelope[AuditOut])
async def list_audit(
    principal: AdminUser,
    db: SessionDep,
    entity_type: Annotated[str | None, Query(max_length=60)] = None,
    entity_id: uuid.UUID | None = None,
    actor: uuid.UUID | None = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    limit: Limit = 20,
    cursor: Cursor = None,
) -> PagedEnvelope[AuditOut]:
    pos = decode_cursor("audit", cursor)
    before_seq = None
    if pos is not None:
        seq = pos.get("seq")
        if not isinstance(seq, int):
            raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.")
        before_seq = seq
    rows = await audit.list_entries(
        db,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor,
        occurred_from=from_,
        occurred_to=to,
        before_seq=before_seq,
        limit=limit + 1,
    )
    page, more = rows[:limit], len(rows) > limit
    data = [
        AuditOut(
            id=r.id,
            seq=r.seq,
            occurred_at=r.occurred_at,
            actor_user_id=r.actor_user_id,
            actor_role=r.actor_role,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            request_id=r.request_id,
            before=r.before,
            after=r.after,
        )
        for r in page
    ]
    nxt = encode_cursor("audit", {"seq": page[-1].seq}) if more and page else None
    return PagedEnvelope[AuditOut](data=data, meta=Page(next_cursor=nxt, has_more=more))


class AuditVerifyOut(BaseModel):
    ok: bool
    rows_checked: int
    first_bad_row_id: uuid.UUID | None


@router.get("/audit/verify", response_model=Envelope[AuditVerifyOut])
async def verify_audit(principal: AdminUser, db: SessionDep) -> Envelope[AuditVerifyOut]:
    good, n, bad = await audit.verify_chain(db)
    return ok(AuditVerifyOut(ok=good, rows_checked=n, first_bad_row_id=bad))


class FlagOut(BaseModel):
    key: str
    enabled: bool
    description: str | None
    protected: bool
    updated_at: datetime
    version: int


class FlagPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int  # the version the change is based on (optimistic concurrency)
    enabled: bool
    reason: Annotated[str, Field(min_length=3, max_length=500)]
    legal_review_ref: Annotated[str | None, Field(max_length=200)] = None


def _flag_out(f: FeatureFlag) -> FlagOut:
    return FlagOut(
        key=f.key,
        enabled=f.enabled,
        description=f.description,
        protected=f.key in PROTECTED_FLAGS,
        updated_at=f.updated_at,
        version=f.version,
    )


@router.get("/admin/feature-flags", response_model=Envelope[list[FlagOut]])
async def list_flags(principal: AdminUser, db: SessionDep) -> Envelope[list[FlagOut]]:
    return ok([_flag_out(f) for f in await flags.list_all(db)])


@router.patch("/admin/feature-flags/{key}", response_model=Envelope[FlagOut])
async def patch_flag(key: str, data: FlagPatchIn, principal: AdminUser, db: SessionDep) -> Envelope[FlagOut]:
    f = await flags.lock(db, key)
    if f is None:
        raise Problem(404, "not_found")
    if key in PROTECTED_FLAGS:
        if RoleCode.SUPER_ADMIN not in principal.roles:
            raise Problem(403, "forbidden", "Only a super admin can change this flag.")
        if data.enabled and not data.legal_review_ref:
            raise Problem(
                422,
                "legal_review_required",
                errors=[{"field": "legal_review_ref", "message": "Enabling this needs a legal review reference."}],
            )
    if key == flags.MINOR_REGISTRATION and data.enabled and not guardian_verification_available(get_settings()):
        raise Problem(
            409,
            "guardian_verification_unavailable",
            "Under-18 registration cannot open until a guardian verification method is configured.",
        )
    before = await flags.change(db, f, enabled=data.enabled, version=data.version)
    await audit.record(
        db,
        actor=principal.actor(),
        action="admin.feature_flag_changed",
        entity_type="feature_flag",
        entity_id=None,
        before={"key": key, "enabled": before},
        after={"key": key, "enabled": data.enabled, "reason": data.reason, "legal_review_ref": data.legal_review_ref},
    )
    await db.commit()
    await db.refresh(f)
    flags.clear_cache()
    return ok(_flag_out(f))


@router.get("/admin/privacy-requests", response_model=PagedEnvelope[PrivacyRequestOut])
async def privacy_queue(
    principal: AdminUser, db: SessionDep, limit: Limit = 20, cursor: Cursor = None
) -> PagedEnvelope[PrivacyRequestOut]:
    stmt = select(DataSubjectRequest).where(DataSubjectRequest.status.in_(["RECEIVED", "VERIFYING", "IN_PROGRESS"]))
    pos = decode_cursor("dsr-queue", cursor)
    if pos is not None:
        try:
            stmt = stmt.where(DataSubjectRequest.id > uuid.UUID(str(pos["id"])))
        except (KeyError, ValueError):
            raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.") from None
    rows = (await db.execute(stmt.order_by(DataSubjectRequest.id.asc()).limit(limit + 1))).scalars().all()
    page, more = rows[:limit], len(rows) > limit
    data = [
        PrivacyRequestOut(
            id=r.id, request_type=r.request_type, status=r.status, due_at=r.due_at, created_at=r.created_at
        )
        for r in page
    ]
    nxt = encode_cursor("dsr-queue", {"id": str(page[-1].id)}) if more and page else None
    return PagedEnvelope[PrivacyRequestOut](data=data, meta=Page(next_cursor=nxt, has_more=more))
