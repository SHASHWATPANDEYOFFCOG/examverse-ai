"""Consent records, the under-18 guardian flow and data-subject requests (spec J2, PRIVACY_AND_DPDP §4–§6).

Guardian flow: the minor (PENDING_GUARDIAN_CONSENT) invites a guardian by email → the guardian signs in with their own
adult GUARDIAN account and opens the single-use invite link → adult verification through a `GuardianVerifier` →
per-purpose decision → the child becomes ACTIVE_MINOR (ACCOUNT granted) or stays blocked (refused).
Production has no verifier until the owner and counsel choose the method (PROGRESS Q5): verification returns 503.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.config import Settings
from examverse_api.core.crypto import random_token, sha256
from examverse_api.core.errors import Problem
from examverse_api.core.ids import new_id, utcnow
from examverse_api.identity.models import (
    AccountState,
    AgeBand,
    ConsentRecord,
    DataSubjectRequest,
    Guardian,
    GuardianStatus,
    GuardianVerification,
    PrivacyNotice,
    User,
)
from examverse_api.identity.service import current_notice, revoke_all_sessions
from examverse_api.platform import audit
from examverse_api.platform.audit import Actor
from examverse_api.platform.notifications import Mailer

INVITE_TTL = timedelta(hours=72)
MINOR_PURPOSES = ("ACCOUNT", "LEARNING_ANALYTICS", "EMAIL_UPDATES")  # never product analytics/tracking for minors
DSR_DUE_DAYS = {"CONSENT_WITHDRAWAL": 0}  # others: 30 days default [counsel]
DEFAULT_DSR_DAYS = 30


# ---- verifier ---------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    evidence_ref: str | None


class GuardianVerifier(Protocol):
    methods: tuple[str, ...]

    async def verify(self, guardian_user: User, method: str, evidence: str | None) -> VerificationResult: ...


class DevStubVerifier:
    """Development/test only. Passes for an adult account with a verified email. NOT an age-verification method."""

    methods: tuple[str, ...] = ("DEV_STUB",)

    async def verify(self, guardian_user: User, method: str, evidence: str | None) -> VerificationResult:
        ok = (
            method == "DEV_STUB"
            and guardian_user.age_band == AgeBand.ADULT
            and guardian_user.email_verified_at is not None
        )
        return VerificationResult(passed=ok, evidence_ref="dev-stub" if ok else None)


def verifier_for(settings: Settings) -> GuardianVerifier | None:
    return DevStubVerifier() if settings.is_dev_like else None


# ---- consent state ------------------------------------------------------------------------------------------------
async def latest_consents(db: AsyncSession, user_id: uuid.UUID) -> dict[str, bool]:
    rows = (
        await db.execute(
            select(ConsentRecord.purpose, ConsentRecord.action)
            .where(ConsentRecord.data_principal_user_id == user_id)
            .order_by(ConsentRecord.created_at.asc(), ConsentRecord.id.asc())
        )
    ).all()
    state: dict[str, bool] = {}
    for purpose, action in rows:
        state[purpose] = action == "GRANT"
    return state


async def minor_has_account_consent(db: AsyncSession, child_id: uuid.UUID) -> bool:
    g = (
        await db.execute(
            select(Guardian.id).where(
                Guardian.child_user_id == child_id, Guardian.status == GuardianStatus.CONSENT_GIVEN
            )
        )
    ).scalar_one_or_none()
    return g is not None and (await latest_consents(db, child_id)).get("ACCOUNT", False)


# ---- invite -----------------------------------------------------------------------------------------------------
async def invite_guardian(
    db: AsyncSession, settings: Settings, mailer: Mailer, child: User, contact_email: str, relationship: str
) -> tuple[Guardian, str]:
    if child.age_band != AgeBand.MINOR or child.account_state != AccountState.PENDING_GUARDIAN_CONSENT:
        raise Problem(409, "invite_not_needed", "A guardian invitation is only needed for accounts awaiting consent.")
    if child.email and contact_email.lower() == child.email.lower():
        raise Problem(
            422,
            "guardian_email_same_as_child",
            errors=[{"field": "contact_email", "message": "Use your parent's or guardian's own email."}],
        )
    now = utcnow()
    # One open invitation per child: expire any earlier open invitation first.
    for g in (
        await db.execute(
            select(Guardian)
            .where(Guardian.child_user_id == child.id, Guardian.status.in_(["INVITED", "VERIFYING", "VERIFIED"]))
            .with_for_update()
        )
    ).scalars():
        g.status, g.invite_token_hash = GuardianStatus.EXPIRED.value, None
    await db.flush()
    token = random_token(32)
    guardian = Guardian(
        id=new_id(),
        child_user_id=child.id,
        contact_email=contact_email,
        relationship=relationship,
        status=GuardianStatus.INVITED.value,
        invite_token_hash=sha256(token),
        invite_expires_at=now + INVITE_TTL,
        created_by=child.id,
    )
    db.add(guardian)
    await db.flush()
    await audit.record(
        db,
        actor=Actor(child.id, "STUDENT"),
        action="consent.guardian_invited",
        entity_type="guardian",
        entity_id=guardian.id,
        after={"relationship": relationship},
    )
    await mailer.send(
        db,
        user_id=child.id,
        to=contact_email,
        template_key="guardian_invite",
        data={"link": f"{settings.public_base_url}/guardian/consent/{token}", "child_initial": child.display_name[:1]},
    )
    return guardian, token  # the caller commits (with its idempotency record)


# A guardian account sees a child (name, consent state, consent history) only through a link that verification
# passed: never while invited or verifying, and not after refusing or expiry (security review M3).
LINKED_STATUSES = (GuardianStatus.VERIFIED, GuardianStatus.CONSENT_GIVEN, GuardianStatus.CONSENT_WITHDRAWN)


def ensure_invited_account(g: Guardian, guardian_user: User) -> None:
    """An invitation is usable only by the account whose email it was sent to, so a forwarded or leaked link is
    useless to anyone else (security review L1)."""
    if not (g.contact_email and guardian_user.email and g.contact_email.lower() == guardian_user.email.lower()):
        raise Problem(
            403,
            "invite_for_other_email",
            "This invitation was sent to a different email address. Sign in with that address to answer it.",
        )


async def guardian_by_token(db: AsyncSession, token: str, *, lock: bool = False) -> Guardian:
    stmt = select(Guardian).where(Guardian.invite_token_hash == sha256(token))
    if lock:
        stmt = stmt.with_for_update()
    g = (await db.execute(stmt)).scalar_one_or_none()
    if g is None or g.invite_expires_at is None or g.invite_expires_at <= utcnow():
        raise Problem(404, "invite_not_found", "This invitation link is invalid or has expired.")
    if g.status not in (GuardianStatus.INVITED, GuardianStatus.VERIFYING, GuardianStatus.VERIFIED):
        raise Problem(410, "invite_closed", "This invitation has already been answered.")
    return g


async def verify_guardian(
    db: AsyncSession, settings: Settings, token: str, guardian_user: User, method: str, evidence: str | None
) -> Guardian:
    verifier = verifier_for(settings)
    if verifier is None:
        raise Problem(503, "verification_unavailable", "Guardian verification is not available yet.")
    if method not in verifier.methods:
        raise Problem(
            422,
            "method_unavailable",
            errors=[{"field": "method", "message": "This verification method is not available."}],
        )
    g = await guardian_by_token(db, token, lock=True)
    ensure_invited_account(g, guardian_user)
    if g.child_user_id == guardian_user.id or guardian_user.age_band != AgeBand.ADULT:
        raise Problem(403, "not_eligible_guardian", "This account cannot act as a guardian.")
    if g.guardian_user_id is not None and g.guardian_user_id != guardian_user.id:
        raise Problem(403, "invite_bound_to_other_account", "This invitation is linked to another guardian account.")
    child = await db.get(User, g.child_user_id)
    if child is not None and child.email and guardian_user.email and child.email.lower() == guardian_user.email.lower():
        raise Problem(403, "not_eligible_guardian", "This account cannot act as a guardian.")
    result = await verifier.verify(guardian_user, method, evidence)
    now = utcnow()
    db.add(
        GuardianVerification(
            guardian_id=g.id,
            method=method,
            outcome="PASSED" if result.passed else "FAILED",
            evidence_ref=result.evidence_ref,
            verified_at=now if result.passed else None,
        )
    )
    if result.passed:
        g.guardian_user_id = guardian_user.id  # bound only on success: a failed attempt links nothing
    g.status = (GuardianStatus.VERIFIED if result.passed else GuardianStatus.VERIFYING).value
    g.version += 1
    await audit.record(
        db,
        actor=Actor(guardian_user.id, "GUARDIAN"),
        action="consent.guardian_verification",
        entity_type="guardian",
        entity_id=g.id,
        after={"method": method, "passed": result.passed},
    )
    await db.commit()
    return g


async def guardian_decision(
    db: AsyncSession, token: str, guardian_user: User, decisions: dict[str, bool], notice_id: uuid.UUID
) -> tuple[Guardian, User]:
    g = await guardian_by_token(db, token, lock=True)
    ensure_invited_account(g, guardian_user)
    if g.status != GuardianStatus.VERIFIED or g.guardian_user_id != guardian_user.id:
        raise Problem(403, "guardian_not_verified", "Complete verification before giving consent.")
    notice = await db.get(PrivacyNotice, notice_id)
    if notice is None or notice.notice_type != "CHILD_GUARDIAN" or notice.retired_at is not None:
        raise Problem(422, "notice_outdated", "The notice changed. Reload and review it again.")
    if any(p not in MINOR_PURPOSES for p in decisions):
        raise Problem(422, "purpose_not_allowed_for_minor", "Some purposes are never offered for children.")
    child = await db.get(User, g.child_user_id, with_for_update=True)
    if child is None:
        raise RuntimeError("child unexpectedly missing")
    for purpose, grant in decisions.items():
        db.add(
            ConsentRecord(
                data_principal_user_id=child.id,
                given_by_user_id=guardian_user.id,
                guardian_id=g.id,
                purpose=purpose,
                action="GRANT" if grant else "WITHDRAW",
                notice_id=notice_id,
                method="GUARDIAN_FLOW",
            )
        )
    if decisions.get("ACCOUNT"):
        g.status = GuardianStatus.CONSENT_GIVEN.value
        if child.account_state in (AccountState.PENDING_GUARDIAN_CONSENT, AccountState.RESTRICTED):
            child.account_state = AccountState.ACTIVE_MINOR.value
            child.version += 1
    else:
        g.status = GuardianStatus.REJECTED.value
    g.invite_token_hash = None  # single use
    g.version += 1
    await audit.record(
        db,
        actor=Actor(guardian_user.id, "GUARDIAN"),
        action="consent.guardian_decision",
        entity_type="guardian",
        entity_id=g.id,
        after={"decisions": decisions, "child_account_state": child.account_state},
    )
    await db.commit()
    return g, child


async def children_of(db: AsyncSession, guardian_user_id: uuid.UUID) -> list[tuple[Guardian, User, dict[str, bool]]]:
    rows = (
        await db.execute(
            select(Guardian, User)
            .join(User, User.id == Guardian.child_user_id)
            .where(Guardian.guardian_user_id == guardian_user_id, Guardian.status.in_(LINKED_STATUSES))
            .order_by(Guardian.created_at.desc())
            .limit(50)
        )
    ).all()
    return [(g, child, await latest_consents(db, child.id)) for g, child in rows]


async def withdraw(db: AsyncSession, actor_user: User, purpose: str, child_user_id: uuid.UUID | None) -> str:
    """Withdraw consent for self (adult) or, as guardian, for a linked child. Effective immediately once the caller
    commits (with its idempotency record)."""
    if child_user_id is not None:
        g = (
            await db.execute(
                select(Guardian)
                .where(
                    Guardian.child_user_id == child_user_id,
                    Guardian.guardian_user_id == actor_user.id,
                    Guardian.status == GuardianStatus.CONSENT_GIVEN,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if g is None:
            raise Problem(404, "not_found")
        principal_id, guardian_id, method, notice_type = child_user_id, g.id, "GUARDIAN_FLOW", "CHILD_GUARDIAN"
    else:
        if actor_user.age_band != AgeBand.ADULT:
            raise Problem(403, "guardian_required", "Ask your parent or guardian to change consent.")
        principal_id, guardian_id, method, notice_type, g = actor_user.id, None, "SETTINGS_PAGE", "GENERAL", None
    notice = await current_notice(db, notice_type, actor_user.preferred_language) or await current_notice(
        db, notice_type, "en"
    )
    if notice is None:
        raise RuntimeError("notice unexpectedly missing")
    db.add(
        ConsentRecord(
            data_principal_user_id=principal_id,
            given_by_user_id=actor_user.id,
            guardian_id=guardian_id,
            purpose=purpose,
            action="WITHDRAW",
            notice_id=notice.id,
            method=method,
        )
    )
    effect = "Recorded. This purpose is no longer used."
    if purpose == "ACCOUNT":
        target = await db.get(User, principal_id, with_for_update=True)
        if target is None:
            raise RuntimeError("target unexpectedly missing")
        target.account_state = AccountState.RESTRICTED.value
        target.version += 1
        await revoke_all_sessions(db, target.id, "USER")
        if g is not None:
            g.status = GuardianStatus.CONSENT_WITHDRAWN.value
        effect = "The account is restricted and signed out. Data is handled under the retention schedule."
    await audit.record(
        db,
        actor=Actor(actor_user.id, None),
        action="consent.withdrawn",
        entity_type="user",
        entity_id=principal_id,
        after={"purpose": purpose},
    )
    return effect


async def create_privacy_request(
    db: AsyncSession, user: User, request_type: str, details: str | None
) -> DataSubjectRequest:
    open_count = len(
        (
            await db.execute(
                select(DataSubjectRequest.id)
                .where(
                    DataSubjectRequest.user_id == user.id,
                    DataSubjectRequest.status.in_(["RECEIVED", "VERIFYING", "IN_PROGRESS"]),
                )
                .limit(11)
            )
        ).all()
    )
    if open_count >= 10:
        raise Problem(429, "too_many_open_requests", "You have many open requests. Wait for them to be handled.")
    now = utcnow()
    dsr = DataSubjectRequest(
        id=new_id(),
        user_id=user.id,
        requested_by_user_id=user.id,
        request_type=request_type,
        status="RECEIVED",
        details=details,
        due_at=now + timedelta(days=DSR_DUE_DAYS.get(request_type, DEFAULT_DSR_DAYS)),
        created_by=user.id,
    )
    db.add(dsr)
    await db.flush()
    await audit.record(
        db,
        actor=Actor(user.id, None),
        action="privacy.request_created",
        entity_type="data_subject_request",
        entity_id=dsr.id,
        after={"request_type": request_type},
    )
    return dsr  # the caller commits (with its idempotency record)
