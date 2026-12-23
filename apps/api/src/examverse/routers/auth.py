"""Accounts, sessions, guardian consent and data-subject rights."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Header, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from examverse import audit, schemas
from examverse.config import get_settings
from examverse.deps import CurrentUser, Session
from examverse.errors import Problem
from examverse.models import (
    Attempt,
    Bookmark,
    ConsentRecord,
    ConsentStatus,
    Document,
    GuardianConsent,
    OutboxEmail,
    RefreshSession,
    User,
    UserStatus,
)
from examverse.security import access_token, hash_password, new_token, token_hash, verify_password

router = APIRouter(prefix="/api/v1", tags=["auth"])

COOKIE = "ev_refresh"
COOKIE_PATH = "/api/v1/auth"
CSRF_HEADER = "x-examverse-csrf"


def age_on(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _set_cookie(resp: Response, token: str) -> None:
    s = get_settings()
    resp.set_cookie(
        COOKIE,
        token,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.secure_cookies,
        samesite="strict",
        path=COOKIE_PATH,
    )


async def _issue(session: Session, resp: Response, user: User, family: uuid.UUID | None = None) -> str:
    token = new_token()
    session.add(
        RefreshSession(
            user_id=user.id,
            family_id=family or uuid.uuid4(),
            token_hash=token_hash(token),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days),
        )
    )
    _set_cookie(resp, token)
    return access_token(user.id, user.role)


def _csrf(value: str | None) -> None:
    # The refresh cookie is SameSite=Strict; requiring a custom header as well
    # means a cross-site form can never trigger a cookie-authenticated write.
    if value != "1":
        raise Problem(403, "Missing CSRF header")


@router.post("/auth/register", response_model=schemas.RegisterOut, status_code=201)
async def register(body: schemas.Register, session: Session, response: Response) -> schemas.RegisterOut:
    s = get_settings()
    if not body.accept_notice:
        raise Problem(422, "Consent required", "Please read and accept the privacy notice to create an account")
    minor = age_on(body.date_of_birth, date.today()) < s.adult_age
    if minor and not (body.guardian_email and body.guardian_name):
        raise Problem(
            422,
            "Guardian details required",
            "Users under 18 need a parent or guardian to approve the account. Enter their name and e-mail.",
        )
    if minor and body.guardian_email and body.guardian_email.lower() == body.email.lower():
        raise Problem(422, "Guardian e-mail must differ", "Use your parent or guardian's own e-mail address")
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        date_of_birth=body.date_of_birth,
        status=UserStatus.PENDING_GUARDIAN_CONSENT if minor else UserStatus.ACTIVE,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as e:
        raise Problem(409, "Account exists", "An account with this e-mail already exists") from e

    if minor:
        assert body.guardian_email and body.guardian_name
        token = new_token()
        session.add(
            GuardianConsent(
                user_id=user.id,
                guardian_name=body.guardian_name.strip(),
                guardian_email=body.guardian_email.lower(),
                token_hash=token_hash(token),
                expires_at=datetime.now(UTC) + timedelta(days=7),
            )
        )
        session.add(
            OutboxEmail(
                to_address=body.guardian_email.lower(),
                subject="Please approve an ExamVerse AI account",
                body=(
                    f"Hello {body.guardian_name.strip()},\n\n{body.full_name.strip()} has asked to create an "
                    "ExamVerse AI account for exam practice. Because they are under 18, the account stays locked "
                    "until you decide.\n\n"
                    f"Review and decide: /guardian/consent/{token}\n\nThis link expires in 7 days."
                ),
            )
        )
        audit.record(session, user.id, "user.registered", "user", user.id, minor=True)
        await session.commit()
        return schemas.RegisterOut(
            status=user.status,
            message=("We have e-mailed your parent or guardian. You can sign in once they approve the account."),
        )

    session.add(
        ConsentRecord(
            user_id=user.id, purpose="account_and_practice", notice_version=s.privacy_notice_version, granted_by="self"
        )
    )
    audit.record(session, user.id, "user.registered", "user", user.id, minor=False)
    token = await _issue(session, response, user)
    await session.commit()
    return schemas.RegisterOut(
        status=user.status, message="Account created", access_token=token, user=schemas.UserOut.model_validate(user)
    )


@router.post("/auth/login", response_model=schemas.TokenOut)
async def login(body: schemas.Login, session: Session, response: Response) -> schemas.TokenOut:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        raise Problem(401, "Incorrect e-mail or password")
    if user.status == UserStatus.PENDING_GUARDIAN_CONSENT:
        raise Problem(
            403, "Waiting for guardian approval", "Your parent or guardian has not approved this account yet."
        )
    if user.status != UserStatus.ACTIVE:
        raise Problem(403, "Account is not active")
    token = await _issue(session, response, user)
    await session.commit()
    return schemas.TokenOut(access_token=token, user=schemas.UserOut.model_validate(user))


@router.post("/auth/refresh", response_model=schemas.TokenOut)
async def refresh(
    session: Session,
    response: Response,
    ev_refresh: Annotated[str | None, Cookie()] = None,
    x_examverse_csrf: Annotated[str | None, Header()] = None,
) -> schemas.TokenOut:
    _csrf(x_examverse_csrf)
    if not ev_refresh:
        raise Problem(401, "No session")
    row = await session.scalar(
        select(RefreshSession).where(RefreshSession.token_hash == token_hash(ev_refresh)).with_for_update()
    )
    now = datetime.now(UTC)
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        response.delete_cookie(COOKIE, path=COOKIE_PATH)
        raise Problem(401, "Session expired")
    if row.rotated_at is not None:
        # A rotated token came back: someone else holds a copy. End the whole family.
        await session.execute(
            update(RefreshSession).where(RefreshSession.family_id == row.family_id).values(revoked_at=now)
        )
        audit.record(session, row.user_id, "session.reuse_detected", "session", row.family_id)
        await session.commit()
        response.delete_cookie(COOKIE, path=COOKIE_PATH)
        raise Problem(401, "Session expired")
    user = await session.get(User, row.user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        raise Problem(401, "Account is not active")
    row.rotated_at = now
    token = await _issue(session, response, user, family=row.family_id)
    await session.commit()
    return schemas.TokenOut(access_token=token, user=schemas.UserOut.model_validate(user))


@router.post("/auth/logout", status_code=204)
async def logout(
    session: Session,
    response: Response,
    ev_refresh: Annotated[str | None, Cookie()] = None,
    x_examverse_csrf: Annotated[str | None, Header()] = None,
) -> None:
    _csrf(x_examverse_csrf)
    if ev_refresh:
        row = await session.scalar(select(RefreshSession).where(RefreshSession.token_hash == token_hash(ev_refresh)))
        if row:
            await session.execute(
                update(RefreshSession)
                .where(RefreshSession.family_id == row.family_id)
                .values(revoked_at=datetime.now(UTC))
            )
            await session.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.get("/auth/me", response_model=schemas.UserOut)
async def me(user: CurrentUser) -> User:
    return user


# ---------------------------------------------------------------- guardian consent


@router.get("/guardian/consent/{token}")
async def consent_request(token: str, session: Session) -> dict[str, Any]:
    gc = await session.scalar(select(GuardianConsent).where(GuardianConsent.token_hash == token_hash(token)))
    if gc is None:
        raise Problem(404, "This link is not valid")
    child = await session.get(User, gc.user_id)
    assert child is not None
    return {
        "child_name": child.full_name,
        "guardian_name": gc.guardian_name,
        "status": gc.status,
        "expired": gc.expires_at <= datetime.now(UTC),
        "notice_version": get_settings().privacy_notice_version,
    }


@router.post("/guardian/consent/{token}")
async def consent_decide(token: str, body: schemas.GuardianDecision, session: Session) -> dict[str, str]:
    gc = await session.scalar(
        select(GuardianConsent).where(GuardianConsent.token_hash == token_hash(token)).with_for_update()
    )
    if gc is None:
        raise Problem(404, "This link is not valid")
    if gc.status != ConsentStatus.PENDING:
        raise Problem(409, "Already decided", f"This request was already {gc.status.lower()}.")
    if gc.expires_at <= datetime.now(UTC):
        raise Problem(410, "This link has expired")
    child = await session.get(User, gc.user_id)
    assert child is not None
    gc.decided_at = datetime.now(UTC)
    if body.approve:
        gc.status, child.status = ConsentStatus.GRANTED, UserStatus.ACTIVE
        session.add(
            ConsentRecord(
                user_id=child.id,
                purpose="account_and_practice",
                notice_version=get_settings().privacy_notice_version,
                granted_by="guardian",
            )
        )
    else:
        gc.status, child.status = ConsentStatus.DECLINED, UserStatus.DISABLED
    audit.record(session, None, f"guardian.{gc.status.lower()}", "user", child.id)
    await session.commit()
    return {"status": gc.status}


# ---------------------------------------------------------------- data-subject rights (DPDP Act 2023)


@router.get("/me/data")
async def export_my_data(user: CurrentUser, session: Session) -> dict[str, Any]:
    consents = (await session.scalars(select(ConsentRecord).where(ConsentRecord.user_id == user.id))).all()
    attempts = (await session.scalars(select(Attempt).where(Attempt.user_id == user.id))).all()
    docs = (await session.scalars(select(Document).where(Document.owner_id == user.id))).all()
    marks = (await session.scalars(select(Bookmark.question_id).where(Bookmark.user_id == user.id))).all()
    audit.record(session, user.id, "user.data_exported", "user", user.id)
    await session.commit()
    return {
        "account": {
            "email": user.email,
            "full_name": user.full_name,
            "date_of_birth": user.date_of_birth.isoformat(),
            "created_at": user.created_at.isoformat(),
            "role": user.role,
        },
        "consents": [
            {
                "purpose": c.purpose,
                "notice_version": c.notice_version,
                "granted_by": c.granted_by,
                "granted_at": c.granted_at.isoformat(),
                "withdrawn_at": c.withdrawn_at.isoformat() if c.withdrawn_at else None,
            }
            for c in consents
        ],
        "attempts": [
            {
                "id": str(a.id),
                "status": a.status,
                "started_at": a.started_at.isoformat(),
                "score": str(a.score) if a.score is not None else None,
            }
            for a in attempts
        ],
        "documents": [
            {"filename": d.filename, "uploaded_at": d.created_at.isoformat(), "status": d.status} for d in docs
        ],
        "bookmarks": [str(q) for q in marks],
    }


@router.delete("/me", status_code=204)
async def erase_me(user: CurrentUser, session: Session, response: Response) -> None:
    """Erasure: personal data and private uploads are deleted; the account row
    is kept as an anonymised tombstone so audit history stays consistent."""
    await session.execute(
        update(RefreshSession).where(RefreshSession.user_id == user.id).values(revoked_at=datetime.now(UTC))
    )
    for doc in (await session.scalars(select(Document).where(Document.owner_id == user.id))).all():
        await session.delete(doc)
    await session.execute(
        update(ConsentRecord)
        .where(ConsentRecord.user_id == user.id, ConsentRecord.withdrawn_at.is_(None))
        .values(withdrawn_at=datetime.now(UTC))
    )
    user.email = f"erased-{user.id}@invalid"
    user.full_name = "Erased user"
    user.password_hash = "!"  # noqa: S105 - not a password; no hash can match it
    user.date_of_birth = date(1900, 1, 1)
    user.status = UserStatus.ERASED
    audit.record(session, user.id, "user.erased", "user", user.id)
    await session.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
