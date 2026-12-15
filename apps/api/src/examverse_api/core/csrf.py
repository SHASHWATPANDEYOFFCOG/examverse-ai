"""CSRF protection for cookie-authenticated writes (V3.5.1): signed double-submit token + Origin check.

The token is `<random>.<hmac(random)>`. The `__Host-ev_csrf` cookie and the `X-CSRF-Token` header must carry the same
valid token, and the request's Origin (or Sec-Fetch-Site) must be same-site. Applied app-wide as a dependency.
"""

from __future__ import annotations

import structlog
from fastapi import Request, Response

from examverse_api.core.config import Settings, get_settings
from examverse_api.core.crypto import b64url_decode, b64url_encode, constant_time_equals, hmac_sha256, random_token
from examverse_api.core.errors import Problem

CSRF_COOKIE = "__Host-ev_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
log = structlog.get_logger("examverse.csrf")


def _key(settings: Settings) -> bytes:
    return b64url_decode(settings.hmac_key.get_secret_value()) + b"|csrf"


def issue_csrf_token(settings: Settings) -> str:
    nonce = random_token(18)
    sig = b64url_encode(hmac_sha256(_key(settings), nonce))
    return f"{nonce}.{sig}"


def is_valid_csrf_token(token: str, settings: Settings) -> bool:
    nonce, _, sig = token.partition(".")
    if not nonce or not sig or len(token) > 200:
        return False
    expected = b64url_encode(hmac_sha256(_key(settings), nonce))
    return constant_time_equals(expected, sig)


def set_csrf_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        CSRF_COOKIE, token, path="/", secure=settings.cookie_secure, httponly=False, samesite="strict", max_age=None
    )


def _origin_allowed(request: Request, settings: Settings) -> bool:
    origin = request.headers.get("origin")
    if origin:
        return origin in settings.allowed_origins
    # Browsers send Sec-Fetch-Site on all modern requests; absence of both headers is rejected.
    return request.headers.get("sec-fetch-site") == "same-origin"


async def csrf_protect(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    settings = get_settings()
    if not _origin_allowed(request, settings):
        _log_failure(request, "origin")
        raise Problem(403, "csrf_failed", "Request origin is not allowed.")
    header = request.headers.get(CSRF_HEADER, "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    if (
        not header
        or not cookie
        or not constant_time_equals(header, cookie)
        or not is_valid_csrf_token(header, settings)
    ):
        _log_failure(request, "missing" if not header or not cookie else "invalid")
        raise Problem(403, "csrf_failed", "Missing or invalid CSRF token.")


def _log_failure(request: Request, reason: str) -> None:
    """Security event (V16.3.3): the reason and route template, never the token, origin URL or cookie values."""
    from examverse_api.core.middleware import route_template

    log.warning("csrf_failed", reason=reason, method=request.method, route=route_template(request.scope))
