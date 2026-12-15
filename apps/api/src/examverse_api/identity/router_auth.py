"""/auth routes (API_DOCUMENTATION: auth)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select

from examverse_api.core.config import get_settings
from examverse_api.core.csrf import issue_csrf_token, set_csrf_cookie
from examverse_api.core.deps import SessionDep, public_route
from examverse_api.core.envelope import Envelope, ok
from examverse_api.core.errors import Problem, problem_response
from examverse_api.core.ratelimit import rate_limit
from examverse_api.identity import service
from examverse_api.identity.cookies import REFRESH_COOKIE, clear_session_cookies, set_access_cookie, set_session_cookies
from examverse_api.identity.deps import OptionalPrincipal, Principal, require_user
from examverse_api.identity.models import AccountState, User
from examverse_api.identity.schemas import (
    ForgotIn,
    LoginIn,
    LoginOut,
    MeOut,
    ReauthIn,
    RegisterIn,
    ResetIn,
    TokenIn,
    TotpConfirmIn,
    TotpSetupOut,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])

ANY_STATE = [s.value for s in AccountState if s not in (AccountState.DELETED,)]
SignedIn = Annotated[Principal, Depends(require_user(states=ANY_STATE, enforce_staff_mfa=False))]


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        account_state=user.account_state,
        age_band=user.age_band,
        preferred_language=user.preferred_language,
        email_verified=user.email_verified_at is not None,
        totp_enabled=user.totp_enabled_at is not None,
    )


@router.get("/csrf", status_code=204, dependencies=[Depends(public_route)])
async def csrf(response: Response) -> None:
    """Issue a CSRF cookie for anonymous forms (login, register)."""
    set_csrf_cookie(response, issue_csrf_token(get_settings()), get_settings())


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(public_route), Depends(rate_limit("register", 10, 3600))],
)
async def register(data: RegisterIn, request: Request, db: SessionDep) -> Envelope[dict[str, str]]:
    await service.register(db, get_settings(), request.app.state.mailer, data, request)
    return ok({"status": "check_email"})


@router.post(
    "/verify-email", status_code=204, dependencies=[Depends(public_route), Depends(rate_limit("verify", 30, 3600))]
)
async def verify_email(data: TokenIn, db: SessionDep) -> None:
    await service.verify_email(db, get_settings(), data.token)


@router.post(
    "/login",
    response_model=Envelope[LoginOut],
    dependencies=[Depends(public_route), Depends(rate_limit("login", 20, 300))],
)
async def login(data: LoginIn, request: Request, response: Response, db: SessionDep) -> Envelope[LoginOut]:
    settings = get_settings()
    user, roles, issued = await service.login(db, settings, data, request)
    if issued is None or user is None:
        return ok(LoginOut(user=None, roles=[], requires_totp=True))
    set_session_cookies(
        response,
        settings,
        access=issued.access_token,
        refresh=issued.refresh_token,
        refresh_max_age=issued.refresh_max_age,
    )
    set_csrf_cookie(response, issue_csrf_token(settings), settings)
    return ok(LoginOut(user=user_out(user), roles=roles))


@router.post(
    "/refresh",
    status_code=204,
    response_model=None,
    dependencies=[Depends(public_route), Depends(rate_limit("refresh", 60, 60))],
)
async def refresh(request: Request, response: Response, db: SessionDep) -> Response | None:
    settings = get_settings()
    token = request.cookies.get(REFRESH_COOKIE)
    try:
        if not token:
            raise Problem(401, "unauthenticated", "Sign in to continue.")
        issued = await service.refresh(db, settings, token, request)
    except Problem as p:
        # Clear the session cookies on failure so the browser stops retrying a dead session. The CSRF cookie stays: an
        # anonymous page's failed refresh must not break a write the same page has in flight (e.g. email verification).
        failed = problem_response(p.status, p.code, p.detail, headers=p.headers, instance=request.url.path)
        clear_session_cookies(failed, settings, keep_csrf=True)
        return failed
    if isinstance(issued, service.AccessOnly):  # concurrent refresh in the grace window: keep the refresh cookie
        set_access_cookie(response, settings, issued.access_token)
        return None
    set_session_cookies(
        response,
        settings,
        access=issued.access_token,
        refresh=issued.refresh_token,
        refresh_max_age=issued.refresh_max_age,
    )
    return None


@router.post("/logout", status_code=204, dependencies=[Depends(public_route)])
async def logout(request: Request, response: Response, principal: OptionalPrincipal, db: SessionDep) -> None:
    settings = get_settings()
    await service.logout(db, request.cookies.get(REFRESH_COOKIE), principal.session_id if principal else None)
    clear_session_cookies(response, settings)
    response.headers["Clear-Site-Data"] = '"cache", "storage"'


@router.post(
    "/password/forgot", status_code=202, dependencies=[Depends(public_route), Depends(rate_limit("forgot", 10, 3600))]
)
async def forgot(data: ForgotIn, request: Request, db: SessionDep) -> Envelope[dict[str, str]]:
    await service.forgot_password(db, get_settings(), request.app.state.mailer, data.email)
    return ok({"status": "check_email"})


@router.post(
    "/password/reset", status_code=204, dependencies=[Depends(public_route), Depends(rate_limit("reset", 10, 3600))]
)
async def reset(data: ResetIn, db: SessionDep) -> None:
    await service.reset_password(db, get_settings(), data.token, data.new_password)


@router.get("/me", response_model=Envelope[MeOut])
async def me(principal: SignedIn, response: Response, db: SessionDep) -> Envelope[MeOut]:
    settings = get_settings()
    user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
    roles = sorted(principal.roles)
    token = issue_csrf_token(settings)
    set_csrf_cookie(response, token, settings)
    return ok(
        MeOut(
            user=user_out(user),
            roles=roles,
            mfa_satisfied="otp" in principal.amr,
            requires_totp_setup=service.requires_totp_setup(user, roles),
            csrf_token=token,
        )
    )


@router.post("/totp/setup", response_model=Envelope[TotpSetupOut], dependencies=[Depends(rate_limit("totp", 10, 600))])
async def totp_setup(data: ReauthIn, principal: SignedIn, db: SessionDep) -> Envelope[TotpSetupOut]:
    """Needs the account password: someone holding only a signed-in session (a shared phone) must not be able to
    enrol their own authenticator and lock the owner out (security review M4)."""
    settings = get_settings()
    await service.reauthenticate(db, settings, principal.user_id, data.password)
    return ok(TotpSetupOut(otpauth_uri=await service.totp_setup(db, settings, principal.user_id)))


@router.post("/totp/confirm", status_code=204, dependencies=[Depends(rate_limit("totp", 10, 600))])
async def totp_confirm(data: TotpConfirmIn, principal: SignedIn, response: Response, db: SessionDep) -> None:
    settings = get_settings()
    access = await service.totp_confirm(db, settings, principal.user_id, principal.session_id, data.code)
    set_access_cookie(response, settings, access)
