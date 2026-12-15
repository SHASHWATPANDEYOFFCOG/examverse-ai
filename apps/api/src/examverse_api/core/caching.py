"""HTTP caching for public content (API_DOCUMENTATION §1). Everything else keeps the middleware default `no-store`.

Public content may be withdrawn at any moment (takedown, expired rights), so the shared-cache lifetime is short and
`/rights/withdrawn` lets clients purge. Responses that depend on the signed-in user never use this.
"""

from __future__ import annotations

from fastapi import Response

PUBLIC_CACHE = "public, max-age=60, stale-while-revalidate=300"


async def public_cache(response: Response) -> None:
    response.headers["Cache-Control"] = PUBLIC_CACHE
