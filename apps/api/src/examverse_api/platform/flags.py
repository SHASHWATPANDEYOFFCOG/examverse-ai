"""Feature flags stored in `platform.feature_flags`, cached briefly per process."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.errors import Problem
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


async def list_all(session: AsyncSession) -> list[FeatureFlag]:
    return list((await session.execute(select(FeatureFlag).order_by(FeatureFlag.key).limit(200))).scalars().all())


async def lock(session: AsyncSession, key: str) -> FeatureFlag | None:
    """The flag row, locked for a change in the caller's transaction."""
    return (
        await session.execute(select(FeatureFlag).where(FeatureFlag.key == key).with_for_update())
    ).scalar_one_or_none()


async def change(session: AsyncSession, flag: FeatureFlag, *, enabled: bool, version: int) -> bool:
    """Apply a change to a flag locked with `lock`, checking the caller's version. Returns the previous value.
    The caller records the audit entry and commits; the cache is cleared after commit."""
    if flag.version != version:
        raise Problem(409, "version_conflict", "This flag changed since you loaded it. Reload and try again.")
    before = flag.enabled
    flag.enabled = enabled
    flag.version += 1
    await session.flush()
    return before
