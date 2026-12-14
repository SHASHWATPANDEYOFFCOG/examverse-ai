"""Feature flags stored in `platform.feature_flags`, cached briefly per process."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.platform.models import FeatureFlag

MINOR_REGISTRATION = "identity.minor_registration.enabled"
GEMINI = "ai.provider.gemini.enabled"
PUBLIC_EXAM_ANALYTICS = "analytics.public_exam.enabled"

_CACHE_TTL = 30.0
_cache: dict[str, tuple[bool, float]] = {}


async def is_enabled(session: AsyncSession, key: str, *, default: bool = False) -> bool:
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and hit[1] > now:
        return hit[0]
    value = (await session.execute(select(FeatureFlag.enabled).where(FeatureFlag.key == key))).scalar_one_or_none()
    result = default if value is None else bool(value)
    _cache[key] = (result, now + _CACHE_TTL)
    return result


def clear_cache() -> None:
    _cache.clear()
