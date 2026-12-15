"""/consent routes: privacy notices, guardian invitation/verification/decision, records, withdrawal."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import or_, select

from examverse_api.core.config import get_settings
from examverse_api.core.deps import SessionDep, public_route
from examverse_api.core.envelope import Envelope, ok
from examverse_api.core.errors import Problem
from examverse_api.core.ratelimit import rate_limit
from examverse_api.identity import consent
from examverse_api.identity.deps import Principal, require_user
from examverse_api.identity.models import AccountState, ConsentRecord, Guardian, PrivacyNotice, RoleCode, User
from examverse_api.identity.schemas import (
    ChildOut,
    ConsentRecordOut,
    GuardianDecisionIn,
    GuardianDecisionOut,
    GuardianInviteIn,
    GuardianInviteOut,
    GuardianTokenInfoOut,
    GuardianVerifyIn,
    GuardianVerifyOut,
    NoticeOut,
    WithdrawIn,
    WithdrawOut,
)
from examverse_api.identity.service import current_notice
from examverse_api.platform import idempotency

router = APIRouter(prefix="/consent", tags=["consent"])

PendingMinor = Annotated[
    Principal, Depends(require_user(states=[AccountState.PENDING_GUARDIAN_CONSENT], enforce_staff_mfa=False))
]
GuardianUser = Annotated[Principal, Depends(require_user(roles=[RoleCode.GUARDIAN]))]
ConsentUser = Annotated[
    Principal,
    Depends(
        require_user(
            states=[AccountState.ACTIVE, AccountState.ACTIVE_MINOR, AccountState.RESTRICTED], enforce_staff_mfa=False
        )
    ),
]


def notice_out(n: PrivacyNotice) -> NoticeOut:
    return NoticeOut(
        id=n.id, notice_type=n.notice_type, language=n.language, version=n.version, body_markdown=n.body_markdown
    )


@router.get("/notices/current", response_model=Envelope[NoticeOut], dependencies=[Depends(public_route)])
async def notices_current(
    db: SessionDep,
    notice_type: Annotated[Literal["GENERAL", "CHILD_GUARDIAN"], Query(alias="type")] = "GENERAL",
    language: Annotated[Literal["en", "hi"], Query(alias="lang")] = "en",
) -> Envelope[NoticeOut]:
    n = await current_notice(db, notice_type, language) or await current_notice(db, notice_type, "en")
    if n is None:
        raise Problem(404, "not_found")
    return ok(notice_out(n))


async def _user(db: SessionDep, principal: Principal) -> User:
    return (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()


@router.post(
    "/guardian-invites",
    status_code=201,
    response_model=Envelope[GuardianInviteOut],
    dependencies=[Depends(rate_limit("guardian-invite", 5, 3600))],
)
async def invite(
    data: GuardianInviteIn, principal: PendingMinor, request: Request, db: SessionDep
) -> Envelope[GuardianInviteOut] | Response:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    child = await _user(db, principal)
    g, _ = await consent.invite_guardian(
        db, get_settings(), request.app.state.mailer, child, data.contact_email, data.relationship
    )
    if g.invite_expires_at is None:
        raise RuntimeError("g.invite_expires_at unexpectedly missing")
    out = ok(GuardianInviteOut(guardian_id=g.id, status=g.status, expires_at=g.invite_expires_at))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.get("/guardian/children", response_model=Envelope[list[ChildOut]])
async def guardian_children(principal: GuardianUser, db: SessionDep) -> Envelope[list[ChildOut]]:
    rows = await consent.children_of(db, principal.user_id)
    return ok(
        [
            ChildOut(
                guardian_id=g.id, child_user_id=c.id, child_display_name=c.display_name, status=g.status, consents=state
            )
            for g, c, state in rows
        ]
    )


@router.get(
    "/guardian/{token}",
    response_model=Envelope[GuardianTokenInfoOut],
    dependencies=[Depends(rate_limit("guardian-token", 30, 600))],
)
async def guardian_info(token: str, principal: GuardianUser, db: SessionDep) -> Envelope[GuardianTokenInfoOut]:
    g = await consent.guardian_by_token(db, token)
    guardian = await _user(db, principal)
    consent.ensure_invited_account(g, guardian)
    child = await db.get(User, g.child_user_id)
    notice = await current_notice(db, "CHILD_GUARDIAN", guardian.preferred_language) or await current_notice(
        db, "CHILD_GUARDIAN", "en"
    )
    if child is None or notice is None:
        raise Problem(404, "invite_not_found", "This invitation link is invalid or has expired.")
    verifier = consent.verifier_for(get_settings())
    return ok(
        GuardianTokenInfoOut(
            child_initial=child.display_name[:1],  # data minimisation: initial only until verified
            relationship=g.relationship,
            status=g.status,
            notice=notice_out(notice),
            purposes=list(consent.MINOR_PURPOSES),
            verification_methods=list(verifier.methods) if verifier else [],
        )
    )


@router.post(
    "/guardian/{token}/verify",
    response_model=Envelope[GuardianVerifyOut],
    dependencies=[Depends(rate_limit("guardian-verify", 10, 3600))],
)
async def guardian_verify(
    token: str, data: GuardianVerifyIn, principal: GuardianUser, db: SessionDep
) -> Envelope[GuardianVerifyOut]:
    g = await consent.verify_guardian(db, get_settings(), token, await _user(db, principal), data.method, data.evidence)
    return ok(GuardianVerifyOut(outcome="PASSED" if g.status == "VERIFIED" else "FAILED", status=g.status))


@router.post(
    "/guardian/{token}/decision",
    response_model=Envelope[GuardianDecisionOut],
    dependencies=[Depends(rate_limit("guardian-decision", 10, 3600))],
)
async def guardian_decision(
    token: str, data: GuardianDecisionIn, principal: GuardianUser, db: SessionDep
) -> Envelope[GuardianDecisionOut]:
    decisions: dict[str, bool] = {d.purpose: d.grant for d in data.purposes}
    if len(decisions) != len(data.purposes):
        raise Problem(
            422, "duplicate_purpose", errors=[{"field": "purposes", "message": "Each purpose may appear once."}]
        )
    g, child = await consent.guardian_decision(db, token, await _user(db, principal), decisions, data.notice_id)
    return ok(GuardianDecisionOut(guardian_status=g.status, child_account_state=child.account_state))


@router.get("/records", response_model=Envelope[list[ConsentRecordOut]])
async def records(principal: ConsentUser, db: SessionDep) -> Envelope[list[ConsentRecordOut]]:
    """Own consent history, plus records for children the caller is the verified guardian of."""
    child_ids = select(Guardian.child_user_id).where(
        Guardian.guardian_user_id == principal.user_id, Guardian.status.in_(consent.LINKED_STATUSES)
    )
    rows = (
        (
            await db.execute(
                select(ConsentRecord)
                .where(
                    or_(
                        ConsentRecord.data_principal_user_id == principal.user_id,
                        ConsentRecord.data_principal_user_id.in_(child_ids),
                    )
                )
                .order_by(ConsentRecord.created_at.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    return ok(
        [
            ConsentRecordOut(
                id=r.id,
                data_principal_user_id=r.data_principal_user_id,
                purpose=r.purpose,
                action=r.action,
                method=r.method,
                notice_id=r.notice_id,
                created_at=r.created_at,
            )
            for r in rows
        ]
    )


@router.post(
    "/withdraw", response_model=Envelope[WithdrawOut], dependencies=[Depends(rate_limit("withdraw", 20, 3600))]
)
async def withdraw(
    data: WithdrawIn, principal: ConsentUser, request: Request, db: SessionDep
) -> Envelope[WithdrawOut] | Response:
    """Accepts an Idempotency-Key: a retried withdrawal (flaky network) answers once and records one withdrawal."""
    if data.child_user_id is not None and RoleCode.GUARDIAN not in principal.roles:
        raise Problem(404, "not_found")
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    effect = await consent.withdraw(db, await _user(db, principal), data.purpose, data.child_user_id)
    out = ok(WithdrawOut(purpose=data.purpose, effect=effect))
    await idempotency.complete(db, claim, 200, out)
    await db.commit()
    return out
