"""Mock building, live attempts and results."""

import random
import uuid
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from examverse import schemas
from examverse.deps import CurrentUser, Session
from examverse.errors import Problem
from examverse.models import (
    Attempt,
    AttemptStatus,
    Document,
    Exam,
    ExtractedQuestion,
    IdempotencyKey,
    LinkStatus,
    Mock,
    MockQuestion,
    Paper,
    Question,
    QuestionChapter,
    Response,
    Similarity,
    SimilarityCategory,
    Subject,
    User,
)
from examverse.security import new_token, token_hash
from examverse.services import attempts, bank

router = APIRouter(prefix="/api/v1", tags=["mocks"])
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=80)]
DeviceToken = Annotated[str | None, Header(alias="X-Device-Token", max_length=100)]


async def _replay(session: Session, user: User, key: str | None, route: str) -> JSONResponse | None:
    if not key:
        return None
    row = await session.get(IdempotencyKey, (user.id, key))
    if row is None:
        return None
    if row.route != route:
        raise Problem(422, "Idempotency key reused for a different request")
    return JSONResponse(row.body, status_code=row.status_code)


async def _remember(session: Session, user: User, key: str | None, route: str, status: int, body: Any) -> None:
    if key:
        await session.execute(
            insert(IdempotencyKey)
            .values(user_id=user.id, key=key, route=route, status_code=status, body=body)
            .on_conflict_do_nothing()
        )


def _mock_out(m: Mock, exam: Exam, live: uuid.UUID | None = None, n_attempts: int = 0) -> schemas.MockOut:
    return schemas.MockOut(
        id=m.id,
        title=m.title,
        exam_slug=exam.slug,
        exam_name=exam.name,
        duration_seconds=m.duration_seconds,
        question_count=len(m.questions),
        negative_marking=m.negative_marking,
        created_at=m.created_at,
        config=m.config,
        live_attempt_id=live,
        attempts=n_attempts,
    )


def _ordered(questions: list[Question], order: dict[uuid.UUID, int]) -> list[Question]:
    """Group by subject in syllabus order, as a real paper is laid out."""

    def key(q: Question) -> tuple[int, int]:
        topics = [t for t in q.topics if t.verified] or q.topics
        return (order.get(topics[0].chapter.subject_id, 99) if topics else 99, q.number or 0)

    return sorted(questions, key=key)


@router.post("/mocks", response_model=schemas.MockOut, status_code=201)
async def create_mock(body: schemas.MockIn, session: Session, user: CurrentUser, idem: IdemKey = None) -> Any:
    if replay := await _replay(session, user, idem, "create_mock"):
        return replay
    exam = await session.get(Exam, body.exam_id)
    if exam is None:
        raise Problem(404, "Exam not found")
    stmt = bank.with_relations(select(Question)).where(Question.exam_id == exam.id, *bank.publicly_visible())
    title = body.title
    if body.paper_id:
        paper = await session.get(Paper, body.paper_id)
        if paper is None or paper.exam_id != exam.id:
            raise Problem(404, "Paper not found")
        stmt = stmt.where(Question.paper_id == paper.id)
        title = title or f"{exam.name} · {paper.title}"
    if body.chapter_ids:
        stmt = stmt.where(
            Question.id.in_(
                select(QuestionChapter.question_id).where(
                    QuestionChapter.chapter_id.in_(body.chapter_ids), QuestionChapter.verified
                )
            )
        )
    if body.year_from or body.year_to:
        years = select(Paper.id).where(
            Paper.exam_id == exam.id, Paper.year >= (body.year_from or 0), Paper.year <= (body.year_to or 9999)
        )
        stmt = stmt.where(Question.paper_id.in_(years))
    if body.qtypes:
        stmt = stmt.where(Question.qtype.in_(body.qtypes))
    if body.repeats_only:
        stmt = stmt.where(
            exists().where(
                Similarity.status == LinkStatus.CONFIRMED,
                Similarity.category.in_([SimilarityCategory.EXACT, SimilarityCategory.NEAR]),
                or_(Similarity.a_id == Question.id, Similarity.b_id == Question.id),
            )
        )
    pool = list((await session.execute(stmt)).scalars().all())
    if not pool:
        raise Problem(422, "No questions match", "No published questions match these filters. Widen the selection.")
    chosen = pool if body.paper_id else random.sample(pool, min(body.count, len(pool)))
    order = dict((await session.execute(select(Subject.id, Subject.position).where(Subject.exam_id == exam.id))).all())
    chosen = sorted(chosen, key=lambda q: q.number or 0) if body.paper_id else _ordered(chosen, order)
    mock = Mock(
        owner_id=user.id,
        exam_id=exam.id,
        title=title or f"{exam.name} practice · {len(chosen)} questions",
        duration_seconds=body.duration_minutes * 60,
        negative_marking=body.negative_marking,
        config=body.model_dump(mode="json", exclude={"title"}) | {"available": len(pool)},
    )
    mock.questions = [MockQuestion(position=i + 1, question_id=q.id) for i, q in enumerate(chosen)]
    session.add(mock)
    await session.flush()
    out = _mock_out(mock, exam)
    await _remember(session, user, idem, "create_mock", 201, out.model_dump(mode="json"))
    await session.commit()
    return out


@router.post("/mocks/from-document", response_model=schemas.MockOut, status_code=201)
async def mock_from_document(
    body: schemas.DocumentMockIn, session: Session, user: CurrentUser, idem: IdemKey = None
) -> Any:
    """A private mock from an uploaded document: the bank questions its items
    match (by category), plus its own questions when the document had a key."""
    if replay := await _replay(session, user, idem, "mock_from_document"):
        return replay
    doc = await session.get(Document, body.document_id)
    if doc is None or doc.owner_id != user.id:
        raise Problem(404, "Document not found")
    items = (
        await session.scalars(
            select(ExtractedQuestion).where(ExtractedQuestion.document_id == doc.id).order_by(ExtractedQuestion.number)
        )
    ).all()
    ids: list[uuid.UUID] = []
    for it in items:
        if (
            it.match_category.value in body.include
            and it.match_id
            and it.match_category in (SimilarityCategory.EXACT, SimilarityCategory.NEAR, SimilarityCategory.CONCEPT)
        ):
            ids.append(it.match_id)
        elif (
            "UNMATCHED" in body.include
            and it.question_id
            and it.match_category not in (SimilarityCategory.EXACT, SimilarityCategory.NEAR)
        ):
            ids.append(it.question_id)
    ids = list(dict.fromkeys(ids))
    if ids:
        visible = set(await session.scalars(select(Question.id).where(Question.id.in_(ids), bank.visible_to(user.id))))
        ids = [i for i in ids if i in visible]
    if not ids:
        raise Problem(
            422,
            "Nothing to practise",
            "None of the document's questions fall in the chosen groups, or they have no answer key.",
        )
    exam = await session.get(Exam, doc.exam_id)
    assert exam is not None
    mock = Mock(
        owner_id=user.id,
        exam_id=doc.exam_id,
        title=f"From {doc.filename}",
        duration_seconds=body.duration_minutes * 60,
        negative_marking=body.negative_marking,
        config={"document_id": str(doc.id), "include": body.include},
    )
    mock.questions = [MockQuestion(position=i + 1, question_id=q) for i, q in enumerate(ids)]
    session.add(mock)
    await session.flush()
    out = _mock_out(mock, exam)
    await _remember(session, user, idem, "mock_from_document", 201, out.model_dump(mode="json"))
    await session.commit()
    return out


@router.get("/mocks", response_model=list[schemas.MockOut])
async def my_mocks(session: Session, user: CurrentUser) -> list[schemas.MockOut]:
    rows = (
        await session.execute(
            select(Mock, Exam)
            .join(Exam, Exam.id == Mock.exam_id)
            .where(Mock.owner_id == user.id)
            .order_by(Mock.created_at.desc())
            .limit(100)
        )
    ).all()
    mock_ids = [m.id for m, _ in rows]
    counts = {
        r.mock_id: r.n
        for r in (
            await session.execute(
                select(MockQuestion.mock_id, func.count().label("n"))
                .where(MockQuestion.mock_id.in_(mock_ids))
                .group_by(MockQuestion.mock_id)
            )
        ).all()
    }
    live = dict(
        (
            await session.execute(
                select(Attempt.mock_id, Attempt.id).where(
                    Attempt.user_id == user.id, Attempt.status == AttemptStatus.IN_PROGRESS
                )
            )
        ).all()
    )
    done = dict(
        (
            await session.execute(
                select(Attempt.mock_id, func.count())
                .where(Attempt.user_id == user.id, Attempt.status == AttemptStatus.SUBMITTED)
                .group_by(Attempt.mock_id)
            )
        ).all()
    )
    out = []
    for m, e in rows:
        mo = schemas.MockOut(
            id=m.id,
            title=m.title,
            exam_slug=e.slug,
            exam_name=e.name,
            duration_seconds=m.duration_seconds,
            question_count=counts.get(m.id, 0),
            negative_marking=m.negative_marking,
            created_at=m.created_at,
            config=m.config,
            live_attempt_id=live.get(m.id),
            attempts=done.get(m.id, 0),
        )
        out.append(mo)
    return out


# ---------------------------------------------------------------- attempts


async def _attempt(session: Session, attempt_id: uuid.UUID, user: User, lock: bool = False) -> Attempt:
    stmt = select(Attempt).where(Attempt.id == attempt_id)
    if lock:
        stmt = stmt.with_for_update()
    att = await session.scalar(stmt)
    if att is None or att.user_id != user.id:
        raise Problem(404, "Attempt not found")
    return att


@router.post("/mocks/{mock_id}/attempts", response_model=schemas.AttemptState, status_code=201)
async def start_attempt(mock_id: uuid.UUID, session: Session, user: CurrentUser) -> schemas.AttemptState:
    """Start a timed attempt, or resume the live one. Resuming from another
    device returns the state read-only until that device takes over."""
    mock = await attempts.load_mock(session, mock_id)
    if mock is None or mock.owner_id != user.id:
        raise Problem(404, "Mock not found")
    live = await session.scalar(
        select(Attempt)
        .where(Attempt.mock_id == mock.id, Attempt.user_id == user.id, Attempt.status == AttemptStatus.IN_PROGRESS)
        .with_for_update()
    )
    if live is not None:
        if await attempts.expire_if_due(session, live):
            await session.commit()
        else:
            return await attempts.state(session, live, mock, write_access=False)
    token = new_token()
    started = attempts.now()
    att = Attempt(
        mock_id=mock.id,
        user_id=user.id,
        device_token_hash=token_hash(token),
        started_at=started,
        deadline=started + timedelta(seconds=mock.duration_seconds),
    )
    session.add(att)
    try:
        await session.flush()
    except IntegrityError as e:  # a concurrent start won the race
        raise Problem(409, "Attempt already in progress") from e
    st = await attempts.state(session, att, mock, write_access=True, device_token=token)
    await session.commit()
    return st


@router.get("/attempts/{attempt_id}", response_model=schemas.AttemptState)
async def get_attempt(
    attempt_id: uuid.UUID, session: Session, user: CurrentUser, device: DeviceToken = None
) -> schemas.AttemptState:
    att = await _attempt(session, attempt_id, user, lock=True)
    if await attempts.expire_if_due(session, att):
        await session.commit()
    mock = await attempts.load_mock(session, att.mock_id)
    assert mock is not None
    write = (
        att.status == AttemptStatus.IN_PROGRESS and device is not None and token_hash(device) == att.device_token_hash
    )
    st = await attempts.state(session, att, mock, write_access=write)
    await session.commit()
    return st


@router.post("/attempts/{attempt_id}/takeover", response_model=schemas.AttemptState)
async def takeover(attempt_id: uuid.UUID, session: Session, user: CurrentUser) -> schemas.AttemptState:
    """Move the live attempt to this device. The previous device's token stops working."""
    att = await _attempt(session, attempt_id, user, lock=True)
    if await attempts.expire_if_due(session, att):
        await session.commit()
    if att.status != AttemptStatus.IN_PROGRESS:
        raise Problem(409, "Attempt already submitted")
    token = new_token()
    att.device_token_hash = token_hash(token)
    att.version += 1
    mock = await attempts.load_mock(session, att.mock_id)
    assert mock is not None
    st = await attempts.state(session, att, mock, write_access=True, device_token=token)
    await session.commit()
    return st


def _conflict(title: str, detail: str, att: Attempt) -> Problem:
    return Problem(409, title, detail, version=att.version, status_value=att.status)


@router.put("/attempts/{attempt_id}/responses/{question_id}", response_model=schemas.SaveAck)
async def save_response(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    body: schemas.SaveResponse,
    session: Session,
    user: CurrentUser,
    device: DeviceToken = None,
    idem: IdemKey = None,
) -> Any:
    """Autosave one answer. Every save carries the attempt version it was based
    on; a stale version is refused with the current version so the client can
    re-sync. Acknowledged saves are committed to PostgreSQL before the reply."""
    route = f"save:{attempt_id}"
    if replay := await _replay(session, user, idem, route):
        return replay
    att = await _attempt(session, attempt_id, user, lock=True)
    if await attempts.expire_if_due(session, att):
        await session.commit()
    if att.status != AttemptStatus.IN_PROGRESS:
        raise _conflict("Attempt already submitted", "Time is over or the attempt was submitted.", att)
    if device is None or token_hash(device) != att.device_token_hash:
        raise _conflict("Another device has this attempt", "Take over on this device to continue answering.", att)
    if body.base_version != att.version:
        raise _conflict("Stale version", "The attempt changed since this answer was made. Reload the state.", att)
    now = attempts.now()
    if now > att.deadline and (body.client_saved_at is None or body.client_saved_at > att.deadline):
        raise _conflict("Time is over", "Answers made after the deadline are not accepted.", att)
    in_mock = await session.scalar(
        select(exists().where(MockQuestion.mock_id == att.mock_id, MockQuestion.question_id == question_id))
    )
    if not in_mock:
        raise Problem(404, "Question is not part of this attempt")
    q = await session.get(Question, question_id)
    assert q is not None
    if body.answer is not None:
        _validate_answer(q, body.answer)
    stmt = insert(Response).values(
        attempt_id=att.id,
        question_id=question_id,
        answer=body.answer,
        marked=body.marked,
        visited=True,
        time_spent_ms=body.time_spent_ms,
        updated_at=now,
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["attempt_id", "question_id"],
            set_={
                "answer": stmt.excluded.answer,
                "marked": stmt.excluded.marked,
                "visited": True,
                "time_spent_ms": stmt.excluded.time_spent_ms,
                "updated_at": now,
            },
        )
    )
    att.version += 1
    ack = schemas.SaveAck(version=att.version, saved_at=now)
    await _remember(session, user, idem, route, 200, ack.model_dump(mode="json"))
    await session.commit()
    return ack


def _validate_answer(q: Question, answer: dict[str, Any]) -> None:
    keys = {o["key"] for o in q.options}
    if q.qtype == "MCQ":
        if answer.get("choice") not in keys | {None, ""}:
            raise Problem(422, "Invalid answer", "Choose one of the options")
    elif q.qtype == "MSQ":
        choices = answer.get("choices") or []
        if not isinstance(choices, list) or not set(choices) <= keys:
            raise Problem(422, "Invalid answer", "Choose from the options")
    elif q.qtype == "NAT":
        value = str(answer.get("value", "")).strip()
        if value and not _is_number(value):
            raise Problem(422, "Invalid answer", "Enter a number")


def _is_number(v: str) -> bool:
    try:
        float(v)
    except ValueError:
        return False
    return len(v) <= 20


@router.post("/attempts/{attempt_id}/submit", response_model=schemas.ResultOut)
async def submit(
    attempt_id: uuid.UUID, session: Session, user: CurrentUser, device: DeviceToken = None
) -> schemas.ResultOut:
    """Atomic and safe to retry: the attempt row is locked, and an attempt that
    is already submitted simply returns its result."""
    att = await _attempt(session, attempt_id, user, lock=True)
    if att.status == AttemptStatus.IN_PROGRESS:
        if not await attempts.expire_if_due(session, att):
            if device is None or token_hash(device) != att.device_token_hash:
                raise _conflict("Another device has this attempt", "Take over on this device to submit.", att)
            await attempts.submit(session, att)
        await session.commit()
    return await _result(session, att)


@router.get("/attempts/{attempt_id}/result", response_model=schemas.ResultOut)
async def result(attempt_id: uuid.UUID, session: Session, user: CurrentUser) -> schemas.ResultOut:
    att = await _attempt(session, attempt_id, user, lock=True)
    if await attempts.expire_if_due(session, att):
        await session.commit()
    if att.status != AttemptStatus.SUBMITTED:
        raise Problem(409, "Not submitted yet", "Results are available after you submit.")
    return await _result(session, att)


async def _result(session: Session, att: Attempt) -> schemas.ResultOut:
    """Content whose rights were withdrawn after the attempt keeps its score but
    hides the question text (architecture §5)."""
    res = att.result or {}
    mock = await session.get(Mock, att.mock_id)
    assert mock is not None and att.submitted_at is not None
    ids = [uuid.UUID(r["question_id"]) for r in res.get("questions", [])]
    qs = {
        q.id: q
        for q in (await session.execute(bank.with_relations(select(Question)).where(Question.id.in_(ids)))).scalars()
    }
    visible = set(await session.scalars(select(Question.id).where(Question.id.in_(ids), bank.visible_to(att.user_id))))
    slugs = await bank.exam_slugs(session, {q.exam_id for q in qs.values()})
    responses = {
        r.question_id: r for r in (await session.scalars(select(Response).where(Response.attempt_id == att.id))).all()
    }
    out = []
    for row in res.get("questions", []):
        q = qs.get(uuid.UUID(row["question_id"]))
        if q is None:  # a private question deleted with its document
            continue
        detail = schemas.QuestionDetail(**bank.card(q, slugs[q.exam_id]).model_dump())
        if q.id in visible:
            detail.answer_spec = q.answer_spec
            detail.solutions = [schemas.SolutionOut.model_validate(s) for s in q.solutions]
        else:
            detail.stem, detail.options = "This question is no longer available.", []
        r = responses.get(q.id)
        out.append(
            schemas.QuestionResult(
                position=row["position"],
                question=detail,
                answer=r.answer if r else None,
                status=row["status"],
                marks=row["marks"],
                time_spent_ms=row["time_ms"],
            )
        )
    chapters = [
        schemas.GroupStat(**{k: c[k] for k in ("name", "attempted", "correct", "total", "accuracy")})
        for c in res.get("chapters", [])
    ]
    revise = [
        c.name
        for c in sorted(chapters, key=lambda c: c.accuracy if c.accuracy is not None else -1)
        if c.attempted == 0 or (c.accuracy is not None and c.accuracy < 0.6)
    ][:5]
    return schemas.ResultOut(
        attempt_id=att.id,
        mock_id=att.mock_id,
        title=mock.title,
        submitted_at=att.submitted_at,
        auto_submitted=att.auto_submitted,
        score=att.score or 0,
        max_score=att.max_score or 0,
        correct=res.get("correct", 0),
        incorrect=res.get("incorrect", 0),
        unattempted=res.get("unattempted", 0),
        negative=res.get("negative", "0"),
        accuracy=res.get("accuracy"),
        time_spent_ms=res.get("time_ms", 0),
        subjects=[schemas.GroupStat(**s) for s in res.get("subjects", [])],
        chapters=chapters,
        questions=out,
        revise=revise,
    )


@router.get("/me/attempts")
async def my_attempts(session: Session, user: CurrentUser) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(Attempt, Mock.title)
            .join(Mock, Mock.id == Attempt.mock_id)
            .where(Attempt.user_id == user.id)
            .order_by(Attempt.started_at.desc())
            .limit(100)
        )
    ).all()
    return [
        {
            "id": str(a.id),
            "mock_id": str(a.mock_id),
            "title": t,
            "status": a.status,
            "started_at": a.started_at.isoformat(),
            "deadline": a.deadline.isoformat(),
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            "score": float(a.score) if a.score is not None else None,
            "max_score": float(a.max_score) if a.max_score is not None else None,
        }
        for a, t in rows
    ]
