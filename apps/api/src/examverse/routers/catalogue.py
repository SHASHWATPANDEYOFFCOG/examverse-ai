"""Exams, syllabus, papers, the public question bank and analytics."""

import base64
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import selectinload

from examverse import audit, schemas
from examverse.ai.gateway import AIUnavailable, Gateway
from examverse.deps import CurrentUser, OptionalUser, Session
from examverse.errors import Problem
from examverse.models import (
    Bookmark,
    Chapter,
    Exam,
    Origin,
    Paper,
    Question,
    QuestionChapter,
    Solution,
    SolutionOrigin,
    Subject,
)
from examverse.services import analytics, bank, scoring

router = APIRouter(prefix="/api/v1", tags=["catalogue"])


async def _exam(session: Session, slug: str) -> Exam:
    exam = await session.scalar(
        select(Exam).where(Exam.slug == slug).options(selectinload(Exam.subjects).selectinload(Subject.chapters))
    )
    if exam is None:
        raise Problem(404, "Exam not found")
    return exam


@router.get("/exams", response_model=list[schemas.ExamSummary])
async def list_exams(
    session: Session, q: Annotated[str | None, Query(max_length=80)] = None
) -> list[schemas.ExamSummary]:
    stmt = select(Exam).order_by(Exam.category, Exam.name)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Exam.name.ilike(like), Exam.slug.ilike(like), Exam.category.ilike(like)))
    exams = (await session.scalars(stmt)).all()
    counts = dict(
        (
            await session.execute(
                select(Question.exam_id, func.count()).where(*bank.publicly_visible()).group_by(Question.exam_id)
            )
        ).all()
    )
    papers = dict((await session.execute(select(Paper.exam_id, func.count()).group_by(Paper.exam_id))).all())
    return [
        schemas.ExamSummary.model_validate(e).model_copy(
            update={"published_questions": counts.get(e.id, 0), "papers": papers.get(e.id, 0)}
        )
        for e in exams
    ]


@router.get("/exams/{slug}", response_model=schemas.ExamDetail)
async def get_exam(slug: str, session: Session) -> schemas.ExamDetail:
    exam = await _exam(session, slug)
    papers = (
        await session.scalars(select(Paper).where(Paper.exam_id == exam.id).order_by(Paper.year.desc(), Paper.session))
    ).all()
    counts = await bank.paper_counts(session, [p.id for p in papers])
    total = sum(counts.values())
    return schemas.ExamDetail(
        **schemas.ExamSummary.model_validate(exam).model_dump(exclude={"published_questions", "papers"}),
        published_questions=total,
        papers=len(papers),
        marking=exam.marking,
        subjects=[schemas.SubjectOut.model_validate(s) for s in exam.subjects],
        paper_list=[
            schemas.PaperOut.model_validate(p).model_copy(update={"published_questions": counts.get(p.id, 0)})
            for p in papers
        ],
    )


@router.get("/exams/{slug}/analytics")
async def exam_analytics(slug: str, session: Session) -> dict[str, Any]:
    return await analytics.exam_analytics(session, await _exam(session, slug))


# ---------------------------------------------------------------- question bank


def _cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode()


def _offset(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return max(0, int(base64.urlsafe_b64decode(cursor.encode()).decode()))
    except ValueError as e:
        raise Problem(400, "Invalid cursor") from e


def _filtered(
    stmt: Select[Question],
    exam: Exam,
    subject: uuid.UUID | None,
    chapter: uuid.UUID | None,
    year: int | None,
    qtype: str | None,
    search: str | None,
) -> Select[Question]:
    stmt = stmt.where(Question.exam_id == exam.id)
    if chapter:
        stmt = stmt.where(
            Question.id.in_(
                select(QuestionChapter.question_id).where(
                    QuestionChapter.chapter_id == chapter, QuestionChapter.verified
                )
            )
        )
    elif subject:
        stmt = stmt.where(
            Question.id.in_(
                select(QuestionChapter.question_id)
                .join(Chapter, Chapter.id == QuestionChapter.chapter_id)
                .where(Chapter.subject_id == subject, QuestionChapter.verified)
            )
        )
    if year:
        stmt = stmt.where(Question.paper_id.in_(select(Paper.id).where(Paper.exam_id == exam.id, Paper.year == year)))
    if qtype:
        stmt = stmt.where(Question.qtype == qtype)
    if search:
        stmt = stmt.where(Question.stem.ilike(f"%{search.strip()}%"))
    return stmt


@router.get("/exams/{slug}/questions", response_model=schemas.Page[schemas.QuestionCard])
async def list_questions(
    slug: str,
    session: Session,
    user: OptionalUser,
    subject: uuid.UUID | None = None,
    chapter: uuid.UUID | None = None,
    year: int | None = None,
    qtype: Literal["MCQ", "MSQ", "NAT"] | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    sort: Literal["recent", "oldest"] = "recent",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> schemas.Page[schemas.QuestionCard]:
    exam = await _exam(session, slug)
    base = _filtered(select(Question).where(*bank.publicly_visible()), exam, subject, chapter, year, qtype, search)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    offset = _offset(cursor)
    order = (
        (Paper.year.desc().nulls_last(), Question.number)
        if sort == "recent"
        else (Paper.year.asc().nulls_last(), Question.number)
    )
    stmt = bank.with_relations(base).outerjoin(Paper, Paper.id == Question.paper_id).order_by(*order, Question.id)
    rows = (await session.execute(stmt.offset(offset).limit(limit))).scalars().all()
    ids = [q.id for q in rows]
    repeats = await bank.repeat_counts(session, ids)
    marked = await bank.bookmarked(session, user.id if user else None, ids)
    nxt = offset + limit
    return schemas.Page(
        items=[bank.card(q, slug, repeats.get(q.id, 0), q.id in marked) for q in rows],
        next_cursor=_cursor(nxt) if nxt < total else None,
        total=total,
    )


async def _visible_question(session: Session, question_id: uuid.UUID, user_id: uuid.UUID | None) -> Question:
    q = (
        await session.execute(
            bank.with_relations(select(Question)).where(Question.id == question_id, bank.visible_to(user_id))
        )
    ).scalar_one_or_none()
    if q is None:
        raise Problem(404, "Question not found")
    return q


@router.get("/questions/{question_id}", response_model=schemas.QuestionDetail)
async def get_question(question_id: uuid.UUID, session: Session, user: OptionalUser) -> schemas.QuestionDetail:
    """The key and solutions are not included: they come from /check after an answer."""
    q = await _visible_question(session, question_id, user.id if user else None)
    slugs = await bank.exam_slugs(session, {q.exam_id})
    repeats = await bank.repeat_counts(session, [q.id])
    marked = await bank.bookmarked(session, user.id if user else None, [q.id])
    detail = schemas.QuestionDetail(**bank.card(q, slugs[q.exam_id], repeats.get(q.id, 0), q.id in marked).model_dump())
    detail.similar = await bank.confirmed_links(session, q)
    return detail


@router.post("/questions/{question_id}/check", response_model=schemas.CheckResult)
async def check_answer(
    question_id: uuid.UUID, body: schemas.CheckAnswer, session: Session, user: OptionalUser
) -> schemas.CheckResult:
    """Untimed practice: reveal the key and solutions after an answer."""
    q = await _visible_question(session, question_id, user.id if user else None)
    if not scoring.is_attempted(q.qtype, body.answer):
        raise Problem(422, "Choose an answer first")
    return schemas.CheckResult(
        correct=scoring.is_correct(q.qtype, q.answer_spec, body.answer),
        answer_spec=q.answer_spec,
        solutions=[
            schemas.SolutionOut.model_validate(s)
            for s in q.solutions
            if s.verified or s.origin == SolutionOrigin.AI_GENERATED
        ],
    )


@router.post("/questions/{question_id}/explain", response_model=schemas.SolutionOut, status_code=201)
async def explain(question_id: uuid.UUID, session: Session, user: CurrentUser) -> schemas.SolutionOut:
    """Ask the configured model for a worked solution. Only the question and its
    key are sent. The result is stored and always labelled AI-generated."""
    q = await _visible_question(session, question_id, user.id)
    if q.origin == Origin.PRIVATE_UPLOAD:
        raise Problem(403, "AI explanations are not generated for private uploads")
    existing = next((s for s in q.solutions if s.origin == SolutionOrigin.AI_GENERATED), None)
    if existing:
        return schemas.SolutionOut.model_validate(existing)
    gw = Gateway(session)
    if not gw.enabled:
        raise Problem(503, "AI explanations are not enabled on this server")
    spec = q.answer_spec
    key = (
        spec.get("correct")
        if spec["type"] != "NAT"
        else (spec["min"] if spec["min"] == spec["max"] else f"between {spec['min']} and {spec['max']}")
    )
    options = "\n".join(f"({o['key']}) {o['text']}" for o in q.options)
    try:
        body, model = await gw.explain(f"{q.stem}\n{options}".strip(), str(key))
    except AIUnavailable as e:
        await session.commit()  # keep the usage record
        raise Problem(503, "AI explanation unavailable", str(e)) from e
    sol = Solution(
        question_id=q.id,
        origin=SolutionOrigin.AI_GENERATED,
        body=body,
        provider=gw.provider.name if gw.provider else None,
        model=model,
        verified=False,
    )
    session.add(sol)
    audit.record(session, user.id, "solution.ai_generated", "question", q.id, model=model)
    await session.commit()
    return schemas.SolutionOut.model_validate(sol)


@router.put("/questions/{question_id}/bookmark", status_code=204)
async def add_bookmark(question_id: uuid.UUID, session: Session, user: CurrentUser) -> None:
    await _visible_question(session, question_id, user.id)
    if not await session.get(Bookmark, (user.id, question_id)):
        session.add(Bookmark(user_id=user.id, question_id=question_id))
        await session.commit()


@router.delete("/questions/{question_id}/bookmark", status_code=204)
async def remove_bookmark(question_id: uuid.UUID, session: Session, user: CurrentUser) -> None:
    if row := await session.get(Bookmark, (user.id, question_id)):
        await session.delete(row)
        await session.commit()


@router.get("/me/bookmarks", response_model=list[schemas.QuestionCard])
async def my_bookmarks(session: Session, user: CurrentUser) -> list[schemas.QuestionCard]:
    rows = (
        (
            await session.execute(
                bank.with_relations(select(Question))
                .join(Bookmark, Bookmark.question_id == Question.id)
                .where(Bookmark.user_id == user.id, bank.visible_to(user.id))
                .order_by(Bookmark.created_at.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    slugs = await bank.exam_slugs(session, {q.exam_id for q in rows})
    repeats = await bank.repeat_counts(session, [q.id for q in rows])
    return [bank.card(q, slugs[q.exam_id], repeats.get(q.id, 0), True) for q in rows]


@router.get("/me/analytics")
async def my_analytics(session: Session, user: CurrentUser) -> dict[str, Any]:
    return await analytics.student_analytics(session, user.id)
