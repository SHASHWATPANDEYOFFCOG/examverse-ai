"""Question-bank queries and the analysis pipeline (classification + repetition)."""

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import ColumnElement, Select, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from examverse import schemas
from examverse.ai.gateway import AIUnavailable, ChapterChoice, Gateway
from examverse.config import get_settings
from examverse.models import (
    PUBLISHABLE_RIGHTS,
    Bookmark,
    Chapter,
    Classification,
    Exam,
    LinkStatus,
    Origin,
    Paper,
    Question,
    QuestionChapter,
    QuestionStatus,
    Similarity,
    SimilarityCategory,
    Solution,
    Source,
    Subject,
)
from examverse.services import classify, similarity, text


def publicly_visible() -> list[ColumnElement[bool]]:
    """Conditions every public read path applies: published, not a private
    upload, and backed by a source whose rights allow display and have not expired."""
    return [
        Question.status == QuestionStatus.PUBLISHED,
        Question.origin != Origin.PRIVATE_UPLOAD,
        exists().where(
            Source.id == Question.source_id,
            Source.rights_status.in_(PUBLISHABLE_RIGHTS),
            or_(Source.expires_at.is_(None), Source.expires_at > func.now()),
        ),
    ]


def visible_to(user_id: uuid.UUID | None) -> ColumnElement[bool]:
    """Public questions, plus the user's own private questions."""
    public = and_(*publicly_visible())
    if user_id is None:
        return public
    return or_(public, and_(Question.origin == Origin.PRIVATE_UPLOAD, Question.owner_id == user_id))


def with_relations(stmt: Select[Question]) -> Select[Question]:
    return stmt.options(
        selectinload(Question.paper),
        selectinload(Question.source),
        selectinload(Question.topics).selectinload(QuestionChapter.chapter).selectinload(Chapter.subject),
        selectinload(Question.solutions),
    )


async def exam_slugs(session: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = await session.execute(select(Exam.id, Exam.slug).where(Exam.id.in_(ids)))
    return {r.id: r.slug for r in rows}


async def repeat_counts(session: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Confirmed EXACT or NEAR repeats per question (unverified links never count)."""
    if not ids:
        return {}
    counts: dict[uuid.UUID, int] = {}
    rows = await session.execute(
        select(Similarity.a_id, Similarity.b_id).where(
            Similarity.status == LinkStatus.CONFIRMED,
            Similarity.category.in_([SimilarityCategory.EXACT, SimilarityCategory.NEAR]),
            or_(Similarity.a_id.in_(ids), Similarity.b_id.in_(ids)),
        )
    )
    for a, b in rows:
        for q in (a, b):
            if q in ids:
                counts[q] = counts.get(q, 0) + 1
    return counts


def card(q: Question, slug: str, repeats: int = 0, bookmarked: bool = False) -> schemas.QuestionCard:
    verified = [t for t in q.topics if t.verified] or q.topics
    return schemas.QuestionCard(
        id=q.id,
        exam_slug=slug,
        qtype=q.qtype,
        stem=q.stem,
        options=[schemas.Option(**o) for o in q.options],
        marks=q.marks,
        negative_marks=q.negative_marks,
        difficulty=q.difficulty,
        origin=q.origin,
        status=q.status,
        year=q.paper.year if q.paper else None,
        paper_title=q.paper.title if q.paper else None,
        number=q.number,
        chapters=[t.chapter.name for t in verified],
        subject=verified[0].chapter.subject.name if verified else None,
        source=q.source.name if q.source else None,
        attribution=q.source.attribution if q.source else None,
        is_demo=q.is_demo,
        repeats=repeats,
        bookmarked=bookmarked,
    )


def similar_out(q: Question, category: str, score: Decimal) -> schemas.SimilarOut:
    return schemas.SimilarOut(
        id=q.id,
        category=category,
        score=score,
        year=q.paper.year if q.paper else None,
        paper_title=q.paper.title if q.paper else None,
        stem=q.stem[:400],
    )


async def confirmed_links(session: AsyncSession, q: Question, public_only: bool = True) -> list[schemas.SimilarOut]:
    rows = (
        (
            await session.execute(
                select(Similarity).where(
                    Similarity.status == LinkStatus.CONFIRMED, or_(Similarity.a_id == q.id, Similarity.b_id == q.id)
                )
            )
        )
        .scalars()
        .all()
    )
    other_ids = {r.b_id if r.a_id == q.id else r.a_id: r for r in rows}
    if not other_ids:
        return []
    stmt = select(Question).where(Question.id.in_(other_ids)).options(selectinload(Question.paper))
    if public_only:
        stmt = stmt.where(*publicly_visible())
    others = (await session.execute(stmt)).scalars().all()
    out = [similar_out(o, other_ids[o.id].category, other_ids[o.id].score) for o in others]
    return sorted(out, key=lambda s: (similarity.RANK[SimilarityCategory(s.category)], s.score), reverse=True)


async def bookmarked(session: AsyncSession, user_id: uuid.UUID | None, ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    if user_id is None or not ids:
        return set()
    rows = await session.scalars(
        select(Bookmark.question_id).where(Bookmark.user_id == user_id, Bookmark.question_id.in_(ids))
    )
    return set(rows)


# ---------------------------------------------------------------- analysis pipeline


async def chapter_rules(session: AsyncSession, exam_id: uuid.UUID) -> list[classify.ChapterRule]:
    rows = await session.execute(
        select(Chapter.id, Chapter.name, Chapter.keywords, Subject.name.label("subject"))
        .join(Subject, Subject.id == Chapter.subject_id)
        .where(Subject.exam_id == exam_id)
        .order_by(Subject.position, Chapter.position)
    )
    return [classify.ChapterRule(str(r.id), f"{r.subject} › {r.name}", tuple(r.keywords or ())) for r in rows]


async def _bank_peers(session: AsyncSession, q: Question) -> list[Question]:
    """Bank questions of the same exam that a new question is compared with."""
    stmt = with_relations(select(Question)).where(
        Question.exam_id == q.exam_id,
        Question.id != q.id,
        Question.origin != Origin.PRIVATE_UPLOAD,
        Question.status.in_([QuestionStatus.PUBLISHED, QuestionStatus.IN_REVIEW]),
    )
    return list((await session.execute(stmt)).scalars().all())


async def analyse(session: AsyncSession, question_id: uuid.UUID, gateway: Gateway | None = None) -> None:
    """Propose chapters and repetition links for a question in review. Nothing is
    published here: a reviewer accepts or rejects every proposal."""
    settings = get_settings()
    q = (await session.execute(with_relations(select(Question)).where(Question.id == question_id))).scalar_one()
    rules = await chapter_rules(session, q.exam_id)
    peers = await _bank_peers(session, q)
    input_hash = text.content_hash(q.stem, q.options)

    proposal = classify.by_rules(q.stem, q.options, rules)
    neighbours = [
        classify.Neighbour(
            str(t.chapter_id), frozenset(text.shingles(text.skeleton(text.question_text(p.stem, p.options))))
        )
        for p in peers
        if p.status == QuestionStatus.PUBLISHED
        for t in p.topics
        if t.verified
    ]
    near = classify.by_neighbours(q.stem, q.options, neighbours)
    for p in (proposal, near):
        if p is not None and p.chapter_id is not None:
            session.add(
                Classification(
                    question_id=q.id,
                    chapter_id=uuid.UUID(p.chapter_id),
                    method=p.method,
                    input_hash=input_hash,
                    confidence=Decimal(str(p.confidence)),
                    rationale=p.rationale,
                )
            )
    combined = classify.combine(proposal, near)

    if combined.confidence < settings.classification_review_threshold and gateway is not None and gateway.enabled:
        try:
            r = await gateway.classify(
                text.question_text(q.stem, q.options), [ChapterChoice(c.id, c.name) for c in rules]
            )
            session.add(
                Classification(
                    question_id=q.id,
                    chapter_id=uuid.UUID(r.chapter_id) if r.chapter_id else None,
                    suggestion=r.suggestion,
                    method="llm",
                    provider=gateway.provider.name if gateway.provider else None,
                    model=settings.ai_classify_model,
                    prompt_version="classify-v2",
                    input_hash=input_hash,
                    confidence=Decimal(str(round(r.confidence, 3))),
                    rationale=r.rationale,
                )
            )
        except AIUnavailable as e:
            session.add(
                Classification(
                    question_id=q.id,
                    method="llm",
                    input_hash=input_hash,
                    confidence=Decimal(0),
                    rationale=f"not run: {e}",
                    decision="SKIPPED",
                )
            )

    # Repetition links against the rest of the bank.
    mine = similarity.fingerprint(
        q.qtype,
        q.stem,
        q.options,
        {str(t.chapter_id) for t in q.topics} | ({combined.chapter_id} if combined.chapter_id else set()),
    )
    existing: set[tuple[uuid.UUID, uuid.UUID]] = {
        (r[0], r[1])
        for r in await session.execute(
            select(Similarity.a_id, Similarity.b_id).where(or_(Similarity.a_id == q.id, Similarity.b_id == q.id))
        )
    }
    for peer in peers:
        fp = similarity.fingerprint(peer.qtype, peer.stem, peer.options, {str(t.chapter_id) for t in peer.topics})
        m = similarity.compare(mine, fp, settings.near_threshold, settings.concept_threshold)
        if m.category not in (SimilarityCategory.EXACT, SimilarityCategory.NEAR, SimilarityCategory.CONCEPT):
            continue
        a, b = sorted([peer, q], key=lambda x: ((x.paper.year if x.paper else 9999), x.created_at))
        if (a.id, b.id) in existing:
            continue
        existing.add((a.id, b.id))
        session.add(Similarity(a_id=a.id, b_id=b.id, score=Decimal(str(m.score)), category=m.category, method=m.method))


async def set_chapters(session: AsyncSession, q: Question, chapter_ids: list[uuid.UUID]) -> None:
    valid = set(
        await session.scalars(
            select(Chapter.id)
            .join(Subject, Subject.id == Chapter.subject_id)
            .where(Subject.exam_id == q.exam_id, Chapter.id.in_(chapter_ids))
        )
    )
    if valid != set(chapter_ids):
        from examverse.errors import Problem

        raise Problem(422, "Unknown chapter", "Every chapter must belong to the question's exam syllabus")
    q.topics.clear()
    await session.flush()
    weight = Decimal(1) / len(chapter_ids)
    for cid in chapter_ids:
        q.topics.append(QuestionChapter(chapter_id=cid, weight=weight.quantize(Decimal("0.01")), verified=True))


def new_question(data: schemas.QuestionIn, creator_status: QuestionStatus = QuestionStatus.IN_REVIEW) -> Question:
    opts = [o.model_dump() for o in data.options]
    q = Question(
        exam_id=data.exam_id,
        paper_id=data.paper_id,
        number=data.number,
        qtype=data.qtype,
        stem=data.stem.strip(),
        options=opts,
        answer_spec=data.answer_spec.model_dump(mode="json"),
        marks=data.marks,
        negative_marks=data.negative_marks,
        difficulty=data.difficulty,
        origin=data.origin,
        source_id=data.source_id,
        status=creator_status,
        norm_hash=text.content_hash(data.stem, opts),
    )
    if data.solution:
        q.solutions.append(
            Solution(
                origin="OFFICIAL"
                if data.origin == "OFFICIAL_PYQ"
                else ("LICENSED" if data.origin == "LICENSED" else "EXPERT_VERIFIED"),
                body=data.solution.strip(),
                verified=True,
            )
        )
    return q


async def paper_counts(session: AsyncSession, paper_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not paper_ids:
        return {}
    rows = await session.execute(
        select(Question.paper_id, func.count())
        .where(Question.paper_id.in_(paper_ids), *publicly_visible())
        .group_by(Question.paper_id)
    )
    return {r[0]: r[1] for r in rows if r[0] is not None}


async def recompute_coverage(session: AsyncSession, paper: Paper) -> None:
    """A paper is VERIFIED only when every expected question is published."""
    from examverse.models import CoverageStatus

    total = await session.scalar(
        select(func.count()).where(Question.paper_id == paper.id, Question.origin != Origin.PRIVATE_UPLOAD)
    )
    published = (await paper_counts(session, [paper.id])).get(paper.id, 0)
    if paper.coverage == CoverageStatus.NOT_AVAILABLE:
        return
    if published >= paper.expected_questions:
        paper.coverage = CoverageStatus.VERIFIED
    elif published > 0:
        paper.coverage = CoverageStatus.PARTIALLY_AVAILABLE
    elif total:
        paper.coverage = CoverageStatus.UNDER_REVIEW
    else:
        paper.coverage = CoverageStatus.NOT_YET_IMPORTED
