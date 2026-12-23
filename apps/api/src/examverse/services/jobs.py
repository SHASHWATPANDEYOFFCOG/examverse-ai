"""A small Postgres-backed job queue: no broker to run, and a job is enqueued in
the same transaction as the change that needs it."""

import logging
import random
import traceback
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from examverse.models import Job

log = logging.getLogger("examverse.jobs")

Handler = Callable[[AsyncSession, dict[str, Any]], Awaitable[None]]


async def enqueue(
    session: AsyncSession,
    kind: str,
    payload: dict[str, Any],
    dedupe_key: str | None = None,
    delay: timedelta | None = None,
) -> None:
    values: dict[str, Any] = {"id": uuid.uuid4(), "kind": kind, "payload": payload, "dedupe_key": dedupe_key}
    if delay:
        values["run_after"] = datetime.now(UTC) + delay
    await session.execute(insert(Job).values(**values).on_conflict_do_nothing(index_elements=["dedupe_key"]))


def backoff(attempt: int) -> timedelta:
    """Exponential backoff with full jitter, capped at ten minutes."""
    return timedelta(seconds=random.uniform(0, min(600, 2**attempt * 5)))  # noqa: S311 - jitter, not crypto


async def run_once(
    sessions: async_sessionmaker[AsyncSession], handlers: dict[str, Handler], lease: timedelta = timedelta(minutes=5)
) -> bool:
    """Claim and run one due job. Returns False when there was nothing to do."""
    async with sessions() as s, s.begin():
        job = (
            await s.execute(
                select(Job)
                .where(
                    ((Job.status == "READY") & (Job.run_after <= datetime.now(UTC)))
                    | ((Job.status == "RUNNING") & (Job.locked_until < datetime.now(UTC)))
                )
                .order_by(Job.run_after)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
        ).scalar_one_or_none()
        if job is None:
            return False
        job.status, job.attempts = "RUNNING", job.attempts + 1
        job.locked_until = datetime.now(UTC) + lease
        job_id, kind, payload, attempts, max_attempts = job.id, job.kind, job.payload, job.attempts, job.max_attempts

    handler = handlers.get(kind)
    try:
        if handler is None:
            raise LookupError(f"no handler for job kind {kind}")
        async with sessions() as s, s.begin():
            await handler(s, payload)
        async with sessions() as s, s.begin():
            await s.execute(
                update(Job).where(Job.id == job_id).values(status="DONE", locked_until=None, last_error=None)
            )
    except Exception as e:
        dead = attempts >= max_attempts or isinstance(e, LookupError)
        log.warning("job %s (%s) failed on attempt %d: %s", job_id, kind, attempts, type(e).__name__)
        async with sessions() as s, s.begin():
            await s.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(
                    status="DEAD" if dead else "READY",
                    locked_until=None,
                    run_after=datetime.now(UTC) + backoff(attempts),
                    last_error="".join(traceback.format_exception_only(e))[-2000:],
                )
            )
    return True
