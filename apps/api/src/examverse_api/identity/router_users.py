"""/users routes: own profile, password change, sessions, privacy requests (API_DOCUMENTATION: users)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from examverse_api.core.config import get_settings
from examverse_api.core.deps import SessionDep
from examverse_api.core.envelope import Envelope, ok
from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.core.ratelimit import rate_limit
from examverse_api.identity import consent, service
from examverse_api.identity.deps import ACTIVE_STATES, Principal, require_user
from examverse_api.identity.models import AccountState, DataSubjectRequest, User, UserSession
from examverse_api.identity.router_auth import user_out
from examverse_api.identity.schemas import (
    DisplayName,
    Language,
    PasswordChangeIn,
    PrivacyRequestIn,
    PrivacyRequestOut,
    ReauthIn,
    SessionOut,
    UserOut,
)
from examverse_api.platform import audit, idempotency

router = APIRouter(prefix="/users", tags=["users"])

Active = Annotated[Principal, Depends(require_user())]
# Privacy rights stay available to restricted and pending accounts (DPDP: withdrawal/erasure must not need consent).
PRIVACY_STATES = [
    *ACTIVE_STATES,
    AccountState.RESTRICTED,
    AccountState.PENDING_GUARDIAN_CONSENT,
    AccountState.PENDING_EMAIL,
]
PrivacyUser = Annotated[Principal, Depends(require_user(states=PRIVACY_STATES, enforce_staff_mfa=False))]


class ProfilePatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    display_name: DisplayName | None = None
    preferred_language: Language | None = None


class ProfileOut(BaseModel):
    user: UserOut
    version: int


@router.get("/me", response_model=Envelope[ProfileOut])
async def get_me(principal: Active, db: SessionDep) -> Envelope[ProfileOut]:
    user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
    return ok(ProfileOut(user=user_out(user), version=user.version))


@router.patch("/me", response_model=Envelope[ProfileOut])
async def patch_me(data: ProfilePatchIn, principal: Active, db: SessionDep) -> Envelope[ProfileOut]:
    user = (await db.execute(select(User).where(User.id == principal.user_id).with_for_update())).scalar_one()
    if user.version != data.version:
        raise Problem(409, "version_conflict", "Your profile changed elsewhere. Reload and try again.")
    before = {"display_name": user.display_name, "preferred_language": user.preferred_language}
    if data.display_name is not None:
        user.display_name = data.display_name
    if data.preferred_language is not None:
        user.preferred_language = data.preferred_language
    user.version += 1
    await audit.record(
        db,
        actor=principal.actor(),
        action="user.profile_updated",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after={"display_name": user.display_name, "preferred_language": user.preferred_language},
    )
    await db.commit()
    return ok(ProfileOut(user=user_out(user), version=user.version))


@router.post("/me/password", status_code=204, dependencies=[Depends(rate_limit("password-change", 10, 3600))])
async def change_password(data: PasswordChangeIn, principal: Active, db: SessionDep) -> None:
    await service.change_password(
        db,
        get_settings(),
        principal.user_id,
        principal.session_id,
        data.current_password,
        data.new_password,
        data.end_other_sessions,
    )


@router.get("/me/sessions", response_model=Envelope[list[SessionOut]])
async def list_sessions(principal: Active, db: SessionDep) -> Envelope[list[SessionOut]]:
    now = utcnow()
    rows = (
        (
            await db.execute(
                select(UserSession)
                .where(
                    UserSession.user_id == principal.user_id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                )
                .order_by(UserSession.created_at.desc())
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    return ok(
        [
            SessionOut(
                id=s.id,
                created_at=s.created_at,
                rotated_at=s.rotated_at,
                user_agent_summary=s.user_agent_summary,
                current=s.id == principal.session_id,
            )
            for s in rows
        ]
    )


@router.post("/me/sessions/{session_id}/revoke", status_code=204, dependencies=[Depends(rate_limit("reauth", 10, 600))])
async def revoke_session(session_id: uuid.UUID, data: ReauthIn, principal: Active, db: SessionDep) -> None:
    await service.reauthenticate(db, get_settings(), principal.user_id, data.password)
    sess = (
        await db.execute(
            select(UserSession)
            .where(UserSession.id == session_id, UserSession.user_id == principal.user_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if sess is None:  # someone else's session id looks exactly like a missing one (no IDOR oracle)
        raise Problem(404, "not_found")
    if sess.revoked_at is None:
        sess.revoked_at, sess.revoke_reason = utcnow(), "USER"
        await audit.record(
            db, actor=principal.actor(), action="auth.session_revoked", entity_type="session", entity_id=sess.id
        )
        await db.commit()


@router.post(
    "/me/sessions/revoke-others",
    response_model=Envelope[dict[str, int]],
    dependencies=[Depends(rate_limit("reauth", 10, 600))],
)
async def revoke_other_sessions(data: ReauthIn, principal: Active, db: SessionDep) -> Envelope[dict[str, int]]:
    await service.reauthenticate(db, get_settings(), principal.user_id, data.password)
    n = await service.revoke_all_sessions(db, principal.user_id, "USER", except_session=principal.session_id)
    await audit.record(
        db,
        actor=principal.actor(),
        action="auth.sessions_revoked",
        entity_type="user",
        entity_id=principal.user_id,
        after={"count": n},
    )
    await db.commit()
    return ok({"revoked": n})


@router.post(
    "/me/privacy-requests",
    status_code=201,
    response_model=Envelope[PrivacyRequestOut],
    dependencies=[Depends(rate_limit("dsr", 10, 3600))],
)
async def create_privacy_request(
    data: PrivacyRequestIn, principal: PrivacyUser, request: Request, db: SessionDep
) -> Envelope[PrivacyRequestOut] | Response:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
    dsr = await consent.create_privacy_request(db, user, data.request_type, data.details)
    out = ok(
        PrivacyRequestOut(
            id=dsr.id, request_type=dsr.request_type, status=dsr.status, due_at=dsr.due_at, created_at=dsr.created_at
        )
    )
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.get("/me/privacy-requests", response_model=Envelope[list[PrivacyRequestOut]])
async def list_privacy_requests(principal: PrivacyUser, db: SessionDep) -> Envelope[list[PrivacyRequestOut]]:
    rows = (
        (
            await db.execute(
                select(DataSubjectRequest)
                .where(DataSubjectRequest.user_id == principal.user_id)
                .order_by(DataSubjectRequest.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return ok(
        [
            PrivacyRequestOut(
                id=r.id, request_type=r.request_type, status=r.status, due_at=r.due_at, created_at=r.created_at
            )
            for r in rows
        ]
    )
