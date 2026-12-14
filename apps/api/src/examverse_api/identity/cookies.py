"""Session cookies (API_DOCUMENTATION §1, V3.3). `__Host-` prefix: Secure, Path=/, no Domain."""

from __future__ import annotations

from fastapi import Response

from examverse_api.core.config import Settings
from examverse_api.core.csrf import CSRF_COOKIE

ACCESS_COOKIE = "__Host-ev_at"
REFRESH_COOKIE = "__Host-ev_rt"


def set_access_cookie(response: Response, settings: Settings, access: str) -> None:
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
        max_age=settings.access_token_ttl_seconds,
    )


def set_session_cookies(
    response: Response, settings: Settings, *, access: str, refresh: str, refresh_max_age: int
) -> None:
    set_access_cookie(response, settings, access)
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
        max_age=refresh_max_age,
    )


def clear_session_cookies(response: Response, settings: Settings, *, keep_csrf: bool = False) -> None:
    """Delete the session cookies. `keep_csrf` leaves the CSRF cookie alone: it is not a credential, and deleting it
    while another write from the same page is in flight makes that write fail its double-submit check."""
    names = (ACCESS_COOKIE, REFRESH_COOKIE) if keep_csrf else (ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE)
    for name in names:
        response.delete_cookie(
            name, path="/", secure=settings.cookie_secure, httponly=name != CSRF_COOKIE, samesite="lax"
        )
