"""The live exam path. It reads and writes PostgreSQL only: no AI gateway, no
document processing, no similarity code is imported here (architecture §8)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from examverse import schemas
from examverse.models import (
    Attempt,
    AttemptStatus,
    Chapter,
    Mock,
    MockQuestion,
    Question,
    QuestionChapter,
    Response,
)
from examverse.services import scoring

# Answers queued offline may arrive shortly after the deadline; they count only
# if the client saved them before the deadline and they arrive within this window.
LATE_SYNC_GRACE = timedelta(seconds=60)


def now() -> datetime:
    return datetime.now(UTC)


async def load_mock(session: AsyncSession, mock_id: uuid.UUID) -> Mock | None:
    return (
        await session.execute(
            select(Mock)
            .where(Mock.id == mock_id)
            .options(
                selectinload(Mock.questions)
                .selectinload(MockQuestion.question)
                .selectinload(Question.topics)
                .selectinload(QuestionChapter.chapter)
                .selectinload(Chapter.subject)
            )
        )
    ).scalar_one_or_none()


def _subject(q: Question) -> str | None:
    topics = [t for t in q.topics if t.verified] or q.topics
    return topics[0].chapter.subject.name if topics else None


async def state(
    session: AsyncSession, attempt: Attempt, mock: Mock, write_access: bool, device_token: str | None = None
) -> schemas.AttemptState:
    responses = (await session.scalars(select(Response).where(Response.attempt_id == attempt.id))).all()
    return schemas.AttemptState(
        id=attempt.id,
        mock_id=mock.id,
        title=mock.title,
        status=attempt.status,
        started_at=attempt.started_at,
        deadline=attempt.deadline,
        server_now=now(),
        version=attempt.version,
        negative_marking=mock.negative_marking,
        questions=[
            schemas.AttemptQuestion(
                position=mq.position,
                id=mq.question.id,
                qtype=mq.question.qtype,
                stem=mq.question.stem,
                options=[schemas.Option(**o) for o in mq.question.options],
                marks=mq.question.marks,
                negative_marks=mq.question.negative_marks if mock.negative_marking else Decimal(0),
                subject=_subject(mq.question),
                origin=mq.question.origin,
                is_demo=mq.question.is_demo,
            )
            for mq in mock.questions
        ],
        responses=[
            schemas.ResponseState(
                question_id=r.question_id,
                answer=r.answer,
                marked=r.marked,
                visited=r.visited,
                time_spent_ms=r.time_spent_ms,
            )
            for r in responses
        ],
        device_token=device_token,
        write_access=write_access,
    )


def _stat(name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    attempted = sum(1 for r in rows if r["status"] != "unattempted")
    correct = sum(1 for r in rows if r["status"] == "correct")
    return {
        "name": name,
        "attempted": attempted,
        "correct": correct,
        "total": len(rows),
        "accuracy": round(correct / attempted, 3) if attempted else None,
    }


async def submit(session: AsyncSession, attempt: Attempt, auto: bool = False) -> None:
    """Score and close an attempt. Call with the attempt row locked; a second
    call finds it SUBMITTED and does nothing, so retries are safe."""
    if attempt.status == AttemptStatus.SUBMITTED:
        return
    mock = await load_mock(session, attempt.mock_id)
    assert mock is not None
    responses = {
        r.question_id: r
        for r in (await session.scalars(select(Response).where(Response.attempt_id == attempt.id))).all()
    }
    rows: list[dict[str, Any]] = []
    total = max_total = negative = Decimal(0)
    for mq in mock.questions:
        q = mq.question
        r = responses.get(q.id)
        out = scoring.score(
            q.qtype, q.answer_spec, r.answer if r else None, q.marks, q.negative_marks, mock.negative_marking
        )
        topics = [t for t in q.topics if t.verified] or q.topics
        rows.append(
            {
                "question_id": str(q.id),
                "position": mq.position,
                "status": out.status,
                "marks": str(out.marks),
                "time_ms": r.time_spent_ms if r else 0,
                "subject": topics[0].chapter.subject.name if topics else "Unclassified",
                "chapters": [{"id": str(t.chapter_id), "name": t.chapter.name} for t in topics],
            }
        )
        total += out.marks
        max_total += q.marks
        if out.marks < 0:
            negative += -out.marks

    subjects: dict[str, list[dict[str, Any]]] = {}
    chapters: dict[str, list[dict[str, Any]]] = {}
    chapter_names: dict[str, str] = {}
    for row in rows:
        subjects.setdefault(row["subject"], []).append(row)
        for c in row["chapters"]:
            chapters.setdefault(c["id"], []).append(row)
            chapter_names[c["id"]] = c["name"]
    attempted = [r for r in rows if r["status"] != "unattempted"]
    correct = sum(1 for r in rows if r["status"] == "correct")
    attempt.result = {
        "questions": rows,
        "subjects": [_stat(n, v) for n, v in subjects.items()],
        "chapters": [{**_stat(chapter_names[cid], v), "id": cid} for cid, v in chapters.items()],
        "correct": correct,
        "incorrect": sum(1 for r in rows if r["status"] == "incorrect"),
        "unattempted": len(rows) - len(attempted),
        "negative": str(negative),
        "accuracy": round(correct / len(attempted), 3) if attempted else None,
        "time_ms": sum(r["time_ms"] for r in rows),
    }
    attempt.score, attempt.max_score = total, max_total
    attempt.status, attempt.submitted_at, attempt.auto_submitted = AttemptStatus.SUBMITTED, now(), auto
    attempt.version += 1


async def expire_if_due(session: AsyncSession, attempt: Attempt) -> bool:
    """Server-side auto-submit: once the deadline and grace window pass, the
    attempt is scored from what was saved, whether or not a client is connected."""
    if attempt.status == AttemptStatus.IN_PROGRESS and now() > attempt.deadline + LATE_SYNC_GRACE:
        await submit(session, attempt, auto=True)
        return True
    return False
