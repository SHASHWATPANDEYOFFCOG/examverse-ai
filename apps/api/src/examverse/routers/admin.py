"""Reviewer and admin surfaces: content intake, review queue, repetition links,
sources and rights, copyright complaints, users and audit history."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import aliased, selectinload

from examverse import audit, schemas
from examverse.deps import Admin, Reviewer, Session
from examverse.errors import Problem
from examverse.models import (
    AIUsage,
    AuditLog,
    Chapter,
    Classification,
    ComplaintStatus,
    CopyrightComplaint,
    Job,
    LinkStatus,
    Paper,
    Question,
    QuestionStatus,
    RightsStatus,
    Role,
    Similarity,
    SimilarityCategory,
    Source,
    Subject,
    User,
)
from examverse.services import bank, jobs

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])
public_router = APIRouter(prefix="/api/v1", tags=["rights"])


# ---------------------------------------------------------------- content intake


@router.post("/questions", response_model=schemas.QuestionDetail, status_code=201)
async def create_question(body: schemas.QuestionIn, session: Session, user: Reviewer) -> schemas.QuestionDetail:
    """New content always enters review; publication is a separate, audited step."""
    source = await session.get(Source, body.source_id)
    if source is None:
        raise Problem(404, "Source not found")
    if body.paper_id:
        paper = await session.get(Paper, body.paper_id)
        if paper is None or paper.exam_id != body.exam_id:
            raise Problem(422, "The paper belongs to a different exam")
    q = bank.new_question(body)
    session.add(q)
    await session.flush()
    await jobs.enqueue(session, "analyse_question", {"question_id": str(q.id)}, dedupe_key=f"analyse:{q.id}:1")
    audit.record(session, user.id, "question.created", "question", q.id, origin=body.origin)
    await session.commit()
    return await _detail(session, q.id)


async def _detail(session: Session, question_id: uuid.UUID) -> schemas.QuestionDetail:
    q = (await session.execute(bank.with_relations(select(Question)).where(Question.id == question_id))).scalar_one()
    slugs = await bank.exam_slugs(session, {q.exam_id})
    d = schemas.QuestionDetail(**bank.card(q, slugs[q.exam_id]).model_dump())
    d.answer_spec = q.answer_spec
    d.solutions = [schemas.SolutionOut.model_validate(s) for s in q.solutions]
    return d


# ---------------------------------------------------------------- review queue


async def _syllabus(session: Session, exam_ids: set[uuid.UUID]) -> dict[uuid.UUID, list[schemas.SubjectOut]]:
    subjects = (
        await session.scalars(
            select(Subject)
            .where(Subject.exam_id.in_(exam_ids))
            .options(selectinload(Subject.chapters))
            .order_by(Subject.position)
        )
    ).all()
    out: dict[uuid.UUID, list[schemas.SubjectOut]] = {}
    for s in subjects:
        out.setdefault(s.exam_id, []).append(schemas.SubjectOut.model_validate(s))
    return out


@router.get("/review", response_model=list[schemas.ReviewItem])
async def review_queue(
    session: Session, user: Reviewer, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> list[schemas.ReviewItem]:
    """Questions waiting for a reviewer, least certain first."""
    rows = (
        (
            await session.execute(
                bank.with_relations(select(Question))
                .where(Question.status == QuestionStatus.IN_REVIEW)
                .order_by(Question.created_at)
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    ids = [q.id for q in rows]
    cls = (
        (
            await session.execute(
                select(Classification)
                .where(Classification.question_id.in_(ids))
                .options(selectinload(Classification.chapter))
                .order_by(Classification.created_at)
            )
        )
        .scalars()
        .all()
    )
    by_q: dict[uuid.UUID, list[Classification]] = {}
    for c in cls:
        by_q.setdefault(c.question_id, []).append(c)
    slugs = await bank.exam_slugs(session, {q.exam_id for q in rows})
    syllabus = await _syllabus(session, set(slugs))
    items = []
    for q in rows:
        d = schemas.QuestionDetail(**bank.card(q, slugs[q.exam_id]).model_dump())
        d.answer_spec, d.solutions = q.answer_spec, [schemas.SolutionOut.model_validate(s) for s in q.solutions]
        links = await _links_for(session, q)
        cl = by_q.get(q.id, [])
        best = max((float(c.confidence) for c in cl if c.chapter_id), default=0.0)
        chapters = {c.chapter_id for c in cl if c.chapter_id and c.decision == "PROPOSED"}
        priority = (
            "high"
            if best < 0.6 or len(chapters) > 1 or any(link.category == "EXACT" for link in links)
            else ("normal" if best < 0.85 else "low")
        )
        items.append(
            schemas.ReviewItem(
                question=d,
                version=q.version,
                syllabus=syllabus.get(q.exam_id, []),
                links=links,
                priority=priority,
                classifications=[
                    schemas.ClassificationOut.model_validate(c).model_copy(
                        update={"chapter_name": c.chapter.name if c.chapter else None}
                    )
                    for c in cl
                ],
            )
        )
    order = {"high": 0, "normal": 1, "low": 2}
    return sorted(items, key=lambda i: order[i.priority])[:limit]


async def _links_for(session: Session, q: Question) -> list[schemas.SimilarOut]:
    rows = (
        (
            await session.execute(
                select(Similarity).where(
                    Similarity.status != LinkStatus.REJECTED, or_(Similarity.a_id == q.id, Similarity.b_id == q.id)
                )
            )
        )
        .scalars()
        .all()
    )
    other = {r.b_id if r.a_id == q.id else r.a_id: r for r in rows}
    if not other:
        return []
    qs = (
        (await session.execute(select(Question).where(Question.id.in_(other)).options(selectinload(Question.paper))))
        .scalars()
        .all()
    )
    return [bank.similar_out(o, other[o.id].category, other[o.id].score) for o in qs]


async def _locked_question(session: Session, question_id: uuid.UUID, version: int) -> Question:
    q = (
        await session.execute(
            bank.with_relations(select(Question)).where(Question.id == question_id).with_for_update(of=Question)
        )
    ).scalar_one_or_none()
    if q is None:
        raise Problem(404, "Question not found")
    if q.version != version:
        raise Problem(409, "Changed by someone else", "Reload the question before deciding", version=q.version)
    if q.status != QuestionStatus.IN_REVIEW:
        raise Problem(409, "Not in review", f"The question is {q.status.lower()}")
    return q


@router.post("/questions/{question_id}/approve", response_model=schemas.QuestionDetail)
async def approve(
    question_id: uuid.UUID, body: schemas.Approve, session: Session, user: Reviewer
) -> schemas.QuestionDetail:
    """Publish with reviewer-confirmed chapters. The source's rights must allow
    display; otherwise the question stays out of every public path."""
    q = await _locked_question(session, question_id, body.version)
    source = await session.get(Source, q.source_id) if q.source_id else None
    if source is None or source.rights_status not in {
        RightsStatus.PUBLIC_DOMAIN_VERIFIED,
        RightsStatus.OPEN_LICENSE_VERIFIED,
        RightsStatus.OFFICIAL_PERMISSION_VERIFIED,
        RightsStatus.COMMERCIAL_LICENSE_VERIFIED,
        RightsStatus.ORIGINAL_CONTENT,
    }:
        raise Problem(
            409,
            "Rights not cleared",
            "The question's source does not have verified rights to publish. Update the source first.",
        )
    if source.expires_at and source.expires_at <= datetime.now(UTC):
        raise Problem(409, "Rights expired", "The source's permission has expired")
    await bank.set_chapters(session, q, body.chapter_ids)
    await session.execute(
        update(Classification)
        .where(Classification.question_id == q.id, Classification.decision == "PROPOSED")
        .values(decision="REJECTED")
    )
    await session.execute(
        update(Classification)
        .where(Classification.question_id == q.id, Classification.chapter_id.in_(body.chapter_ids))
        .values(decision="ACCEPTED")
    )
    q.status, q.version = QuestionStatus.PUBLISHED, q.version + 1
    for s in q.solutions:
        if s.origin != "AI_GENERATED":
            s.verified, s.reviewer_id = True, user.id
    if q.paper_id:
        paper = await session.get(Paper, q.paper_id)
        if paper:
            await session.flush()
            await bank.recompute_coverage(session, paper)
    audit.record(session, user.id, "question.published", "question", q.id, chapters=[str(c) for c in body.chapter_ids])
    await session.commit()
    return await _detail(session, q.id)


@router.post("/questions/{question_id}/reject", response_model=schemas.QuestionDetail)
async def reject(
    question_id: uuid.UUID, body: schemas.Reject, session: Session, user: Reviewer
) -> schemas.QuestionDetail:
    q = await _locked_question(session, question_id, body.version)
    q.status, q.version = QuestionStatus.REJECTED, q.version + 1
    audit.record(session, user.id, "question.rejected", "question", q.id, reason=body.reason)
    await session.commit()
    return await _detail(session, q.id)


@router.post("/questions/{question_id}/unpublish", response_model=schemas.QuestionDetail)
async def unpublish(question_id: uuid.UUID, session: Session, user: Reviewer) -> schemas.QuestionDetail:
    q = await session.get(Question, question_id, with_for_update=True)
    if q is None:
        raise Problem(404, "Question not found")
    if q.status != QuestionStatus.PUBLISHED:
        raise Problem(409, "Not published")
    q.status, q.version = QuestionStatus.IN_REVIEW, q.version + 1
    if q.paper_id and (paper := await session.get(Paper, q.paper_id)):
        await session.flush()
        await bank.recompute_coverage(session, paper)
    audit.record(session, user.id, "question.unpublished", "question", q.id)
    await session.commit()
    return await _detail(session, q.id)


# ---------------------------------------------------------------- repetition links


@router.get("/links", response_model=list[schemas.LinkOut])
async def links(
    session: Session,
    user: Reviewer,
    status: Literal["PROPOSED", "CONFIRMED", "REJECTED"] = "PROPOSED",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[schemas.LinkOut]:
    a, b = aliased(Question), aliased(Question)
    rows = (
        await session.execute(
            select(Similarity, a, b)
            .join(a, a.id == Similarity.a_id)
            .join(b, b.id == Similarity.b_id)
            .where(Similarity.status == status)
            .options(selectinload(a.paper), selectinload(b.paper))
            .order_by(Similarity.score.desc())
            .limit(limit)
        )
    ).all()
    return [
        schemas.LinkOut(
            id=s.id,
            category=s.category,
            score=s.score,
            method=s.method,
            status=s.status,
            a=bank.similar_out(qa, s.category, s.score),
            b=bank.similar_out(qb, s.category, s.score),
        )
        for s, qa, qb in rows
    ]


@router.post("/links/{link_id}", response_model=schemas.LinkOut)
async def decide_link(
    link_id: uuid.UUID, body: schemas.LinkDecision, session: Session, user: Reviewer
) -> schemas.LinkOut:
    link = await session.get(Similarity, link_id, with_for_update=True)
    if link is None:
        raise Problem(404, "Link not found")
    before = (link.status, link.category)
    link.status = LinkStatus(body.status)
    if body.category:
        link.category = SimilarityCategory(body.category)
    link.reviewed_by = user.id
    audit.record(
        session,
        user.id,
        "link.decided",
        "similarity",
        link.id,
        before=[str(x) for x in before],
        after=[link.status, link.category],
    )
    await session.commit()
    qa, qb = (
        (
            await session.execute(
                select(Question).where(Question.id.in_([link.a_id, link.b_id])).options(selectinload(Question.paper))
            )
        )
        .scalars()
        .all()
    )
    if qa.id != link.a_id:
        qa, qb = qb, qa
    return schemas.LinkOut(
        id=link.id,
        category=link.category,
        score=link.score,
        method=link.method,
        status=link.status,
        a=bank.similar_out(qa, link.category, link.score),
        b=bank.similar_out(qb, link.category, link.score),
    )


# ---------------------------------------------------------------- sources and rights


async def _source_out(session: Session, s: Source) -> schemas.SourceAdminOut:
    n = await session.scalar(select(func.count()).where(Question.source_id == s.id)) or 0
    return schemas.SourceAdminOut(**schemas.SourceOut.model_validate(s).model_dump(), evidence=s.evidence, questions=n)


@router.get("/sources", response_model=list[schemas.SourceAdminOut])
async def list_sources(session: Session, user: Reviewer) -> list[schemas.SourceAdminOut]:
    return [await _source_out(session, s) for s in (await session.scalars(select(Source).order_by(Source.name))).all()]


def _rights(value: str) -> RightsStatus:
    try:
        return RightsStatus(value)
    except ValueError as e:
        raise Problem(422, "Unknown rights status") from e


@router.post("/sources", response_model=schemas.SourceAdminOut, status_code=201)
async def create_source(body: schemas.SourceIn, session: Session, user: Admin) -> schemas.SourceAdminOut:
    s = Source(**body.model_dump(exclude={"rights_status"}), rights_status=_rights(body.rights_status))
    session.add(s)
    await session.flush()
    audit.record(session, user.id, "source.created", "source", s.id, rights=s.rights_status)
    await session.commit()
    return await _source_out(session, s)


@router.put("/sources/{source_id}", response_model=schemas.SourceAdminOut)
async def update_source(
    source_id: uuid.UUID, body: schemas.SourceIn, session: Session, user: Admin
) -> schemas.SourceAdminOut:
    """Changing a source's rights takes effect on every public path at once,
    because those paths check the source on each read."""
    s = await session.get(Source, source_id, with_for_update=True)
    if s is None:
        raise Problem(404, "Source not found")
    before = s.rights_status
    for k, v in body.model_dump(exclude={"rights_status"}).items():
        setattr(s, k, v)
    s.rights_status = _rights(body.rights_status)
    audit.record(session, user.id, "source.updated", "source", s.id, rights_before=before, rights_after=s.rights_status)
    await session.commit()
    return await _source_out(session, s)


# ---------------------------------------------------------------- copyright complaints


@public_router.post("/copyright/complaints", status_code=201)
async def file_complaint(body: schemas.ComplaintIn, session: Session) -> dict[str, str]:
    if not body.good_faith:
        raise Problem(422, "Please confirm the good-faith statement")
    qid = None
    for part in body.content_url.replace("?", "/").split("/"):
        try:
            qid = uuid.UUID(part)
            break
        except ValueError:
            continue
    if qid and not await session.get(Question, qid):
        qid = None
    c = CopyrightComplaint(
        complainant_name=body.complainant_name,
        complainant_email=body.complainant_email,
        content_url=body.content_url,
        question_id=qid,
        description=body.description,
        respond_by=datetime.now(UTC) + timedelta(hours=36),
    )
    session.add(c)
    await session.flush()
    audit.record(session, None, "complaint.received", "complaint", c.id)
    await session.commit()
    return {"id": str(c.id), "message": "Complaint received. We will respond within 36 hours."}


@router.get("/complaints", response_model=list[schemas.ComplaintOut])
async def list_complaints(session: Session, user: Admin) -> list[CopyrightComplaint]:
    return list(
        (
            await session.scalars(select(CopyrightComplaint).order_by(CopyrightComplaint.created_at.desc()).limit(200))
        ).all()
    )


@router.post("/complaints/{complaint_id}", response_model=schemas.ComplaintOut)
async def decide_complaint(
    complaint_id: uuid.UUID, body: schemas.ComplaintDecision, session: Session, user: Admin
) -> CopyrightComplaint:
    """Upholding a complaint about a question removes it from every public path."""
    c = await session.get(CopyrightComplaint, complaint_id, with_for_update=True)
    if c is None:
        raise Problem(404, "Complaint not found")
    if c.status != ComplaintStatus.RECEIVED:
        raise Problem(409, "Already decided")
    c.status = ComplaintStatus.UPHELD if body.uphold else ComplaintStatus.DISMISSED
    c.resolution = body.resolution
    if body.uphold and c.question_id and (q := await session.get(Question, c.question_id, with_for_update=True)):
        q.status, q.version = QuestionStatus.REMOVED, q.version + 1
        audit.record(session, user.id, "question.taken_down", "question", q.id, complaint=str(c.id))
        if q.paper_id and (paper := await session.get(Paper, q.paper_id)):
            await session.flush()
            await bank.recompute_coverage(session, paper)
    audit.record(session, user.id, f"complaint.{c.status.lower()}", "complaint", c.id)
    await session.commit()
    return c


# ---------------------------------------------------------------- users, audit, system


@router.get("/users")
async def list_users(
    session: Session, user: Admin, q: Annotated[str | None, Query(max_length=100)] = None
) -> list[dict[str, Any]]:
    stmt = select(User).order_by(User.created_at.desc()).limit(100)
    if q:
        stmt = stmt.where(or_(User.email.ilike(f"%{q}%"), User.full_name.ilike(f"%{q}%")))
    return [
        {
            "id": str(u.id),
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "status": u.status,
            "created_at": u.created_at.isoformat(),
        }
        for u in (await session.scalars(stmt)).all()
    ]


@router.put("/users/{user_id}/role")
async def set_role(user_id: uuid.UUID, role: Annotated[Role, Query()], session: Session, user: Admin) -> dict[str, str]:
    target = await session.get(User, user_id, with_for_update=True)
    if target is None:
        raise Problem(404, "User not found")
    if target.id == user.id:
        raise Problem(409, "You cannot change your own role")
    before, target.role = target.role, role
    audit.record(session, user.id, "user.role_changed", "user", target.id, before=before, after=role)
    await session.commit()
    return {"role": target.role}


@router.get("/audit")
async def audit_log(
    session: Session, user: Admin, limit: Annotated[int, Query(ge=1, le=200)] = 100
) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.actor_id)
            .order_by(AuditLog.at.desc())
            .limit(limit)
        )
    ).all()
    return [
        {
            "id": str(a.id),
            "at": a.at.isoformat(),
            "actor": email,
            "action": a.action,
            "entity": a.entity,
            "entity_id": a.entity_id,
            "detail": a.detail,
        }
        for a, email in rows
    ]


@router.get("/system")
async def system(session: Session, user: Reviewer) -> dict[str, Any]:
    from examverse.ai.gateway import Gateway

    gw = Gateway(session)
    job_counts = dict((await session.execute(select(Job.status, func.count()).group_by(Job.status))).all())
    usage = (
        await session.execute(
            select(
                AIUsage.task,
                func.count(),
                func.sum(AIUsage.input_tokens + AIUsage.output_tokens),
                func.count().filter(AIUsage.cached),
            ).group_by(AIUsage.task)
        )
    ).all()
    review = await session.scalar(select(func.count()).where(Question.status == QuestionStatus.IN_REVIEW)) or 0
    proposed = await session.scalar(select(func.count()).where(Similarity.status == LinkStatus.PROPOSED)) or 0
    complaints = (
        await session.scalar(select(func.count()).where(CopyrightComplaint.status == ComplaintStatus.RECEIVED)) or 0
    )
    return {
        "ai": {
            "provider": gw.settings.ai_provider,
            "enabled": gw.enabled,
            "tokens_this_month": await gw.tokens_this_month(),
            "monthly_budget": gw.settings.ai_monthly_token_budget,
            "usage": [
                {"task": t, "calls": n, "tokens": int(tok or 0), "cached": int(c or 0)} for t, n, tok, c in usage
            ],
        },
        "jobs": job_counts,
        "queues": {"questions_in_review": review, "links_proposed": proposed, "complaints_open": complaints},
        "chapters": await session.scalar(select(func.count()).select_from(Chapter)) or 0,
    }
