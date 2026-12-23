"""Background worker: python -m examverse.worker"""

import asyncio
import logging
import signal
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from examverse import db
from examverse.ai.gateway import Gateway
from examverse.services import bank, documents, jobs

log = logging.getLogger("examverse.worker")


async def analyse_question(session: AsyncSession, payload: dict[str, Any]) -> None:
    await bank.analyse(session, uuid.UUID(payload["question_id"]), Gateway(session))


async def process_document(session: AsyncSession, payload: dict[str, Any]) -> None:
    await documents.process(session, uuid.UUID(payload["document_id"]))


HANDLERS: dict[str, jobs.Handler] = {
    "analyse_question": analyse_question,
    "process_document": process_document,
}


async def drain(limit: int = 1000) -> int:
    """Run due jobs until none are left (used by tests and the seed script)."""
    n = 0
    while n < limit and await jobs.run_once(db.sessions(), HANDLERS):
        n += 1
    return n


async def run() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            signal.signal(sig, lambda *_: stop.set())
    log.info("worker started")
    while not stop.is_set():
        try:
            busy = await jobs.run_once(db.sessions(), HANDLERS)
        except Exception:
            log.exception("worker loop error")
            busy = False
        if not busy:
            try:
                await asyncio.wait_for(stop.wait(), timeout=1.0)
            except TimeoutError:
                pass
    await db.dispose()
    log.info("worker stopped")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(run())


if __name__ == "__main__":
    main()
