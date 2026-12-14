"""Password policy and hashing (V6.2, V11.4.2): Argon2id, 8–128 characters, no composition rules, common and
context-specific words rejected, optional breached-password range check (only a SHA-1 prefix leaves the server)."""

from __future__ import annotations

import asyncio
import hashlib
from functools import lru_cache
from pathlib import Path

import httpx
import structlog
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from examverse_api.core.config import Settings
from examverse_api.core.errors import Problem

log = structlog.get_logger("examverse.passwords")

MIN_LENGTH = 8
MAX_LENGTH = 128
_DATA = Path(__file__).parent / "data"
CONTEXT_WORDS = ("examverse", "exam verse", "gate", "jee", "neet", "password", "qwerty")


@lru_cache(maxsize=1)
def _common() -> frozenset[str]:
    lines = (_DATA / "common_passwords.txt").read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip())


@lru_cache(maxsize=4)
def _hasher(time_cost: int, memory_kib: int, parallelism: int) -> PasswordHasher:
    return PasswordHasher(time_cost=time_cost, memory_cost=memory_kib, parallelism=parallelism)


def hasher(settings: Settings) -> PasswordHasher:
    return _hasher(settings.argon2_time_cost, settings.argon2_memory_kib, settings.argon2_parallelism)


# Argon2id is deliberately slow and memory-hard (64 MiB per call in production). Running it on the event loop would
# stall every other request on the worker, so it runs in a thread (argon2-cffi releases the GIL), and a semaphore
# bounds concurrent calls so a login burst cannot exhaust memory: excess calls queue instead.
_MAX_CONCURRENT_HASHES = 4
_slots: tuple[asyncio.AbstractEventLoop, asyncio.Semaphore] | None = None


def _semaphore() -> asyncio.Semaphore:
    """One semaphore per event loop (a semaphore binds to the loop that first waits on it)."""
    global _slots
    loop = asyncio.get_running_loop()
    if _slots is None or _slots[0] is not loop:
        _slots = (loop, asyncio.Semaphore(_MAX_CONCURRENT_HASHES))
    return _slots[1]


async def hash_password(settings: Settings, password: str) -> str:
    async with _semaphore():
        return await asyncio.to_thread(hasher(settings).hash, password)


async def verify_password(settings: Settings, password_hash: str | None, password: str) -> tuple[bool, bool]:
    """Returns (ok, needs_rehash). Verification uses the password exactly as entered (V6.2.8)."""
    async with _semaphore():
        return await asyncio.to_thread(_verify_sync, settings, password_hash, password)


def _verify_sync(settings: Settings, password_hash: str | None, password: str) -> tuple[bool, bool]:
    h = hasher(settings)
    if not password_hash:
        # Spend comparable time to avoid account enumeration by timing.
        h.hash(password)
        return False, False
    try:
        h.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False
    return True, h.check_needs_rehash(password_hash)


def check_policy(password: str, *, email: str | None, display_name: str | None) -> None:
    errors: list[dict[str, str]] = []
    if len(password) < MIN_LENGTH:
        errors.append({"field": "password", "message": f"Use at least {MIN_LENGTH} characters (15 or more is better)."})
    if len(password) > MAX_LENGTH:
        errors.append({"field": "password", "message": f"Use at most {MAX_LENGTH} characters."})
    lower = password.lower()
    if lower in _common():
        errors.append({"field": "password", "message": "This password is too common. Choose another."})
    context = list(CONTEXT_WORDS)
    if email:
        local = email.split("@", 1)[0].lower()
        if len(local) >= 4:
            context.append(local)
    if display_name and len(display_name) >= 4:
        context.append(display_name.lower())
    if any(lower == w or (len(w) >= 4 and lower.replace(w, "") in ("", "1", "12", "123", "1234")) for w in context):
        errors.append({"field": "password", "message": "Avoid passwords based on your name, email or this site."})
    if errors:
        raise Problem(422, "weak_password", errors=errors)


async def is_breached(settings: Settings, password: str) -> bool:
    """k-anonymity range query to the Pwned Passwords API when enabled. Fails open with a warning (availability)."""
    if settings.breached_password_check != "hibp_range":  # noqa: S105 - a mode name, not a password
        return False
    digest = hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    try:
        async with httpx.AsyncClient(timeout=3.0, follow_redirects=False) as client:
            r = await client.get(f"https://api.pwnedpasswords.com/range/{prefix}", headers={"Add-Padding": "true"})
            r.raise_for_status()
    except httpx.HTTPError:
        log.warning("breached_password_check_unavailable")
        return False
    return any(line.split(":", 1)[0] == suffix and not line.endswith(":0") for line in r.text.splitlines())
