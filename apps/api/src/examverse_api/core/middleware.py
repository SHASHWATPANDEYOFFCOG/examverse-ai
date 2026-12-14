"""ASGI middleware: correlation id, security headers, access log (no bodies, no personal data)."""

from __future__ import annotations

import time

import structlog
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from examverse_api.core.ids import new_id
from examverse_api.core.request_context import is_valid_request_id, reset_request_id, set_request_id

log = structlog.get_logger("examverse.access")

# The API serves JSON only, so the policy can be fully restrictive (V3.4.x). The web app sets its own CSP.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


# Static router prefixes only: a prefix recovered from a real path is logged only if it is one of these.
KNOWN_PREFIXES = frozenset({"", "/api/v1"})


def route_template(scope: Scope) -> str:
    """The matched route's template (`/consent/guardian/{token}`), never the raw path: paths can carry secrets
    (guardian tokens) and query strings personal data. Unmatched requests are logged as such."""
    route = scope.get("route")
    template = getattr(route, "path_format", None) or getattr(route, "path", None)
    if not isinstance(template, str):
        return "(unmatched)"
    # Nested routers report the template relative to their own prefix. Recover the prefix (which has no parameters)
    # by formatting the template with the matched values and taking what precedes it in the real path. On any
    # mismatch the bare template is logged: never the raw path.
    path = scope.get("path", "")
    try:
        concrete = template.format(**{k: str(v) for k, v in (scope.get("path_params") or {}).items()})
    except (KeyError, IndexError, ValueError):
        return template
    prefix = path[: len(path) - len(concrete)] if isinstance(path, str) and path.endswith(concrete) else None
    return prefix + template if prefix in KNOWN_PREFIXES else template


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp, *, hsts: bool) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = ""
        for k, v in scope.get("headers", []):
            if k == b"x-request-id":
                incoming = v.decode("latin-1")
                break
        request_id = incoming if incoming and is_valid_request_id(incoming) else new_id().hex
        token = set_request_id(request_id)
        started = time.perf_counter()
        status_holder = {"status": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                headers.setdefault("Content-Security-Policy", API_CSP)
                headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
                headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
                headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
                headers.setdefault("Cache-Control", "no-store")
                if self.hsts:
                    headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            log.info(
                "request",
                method=scope.get("method"),
                route=route_template(scope),
                status=status_holder["status"],
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )
            reset_request_id(token)
