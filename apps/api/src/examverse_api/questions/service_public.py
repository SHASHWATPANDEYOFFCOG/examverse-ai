"""Public question reads and practice checking. Always called with the public (app_public_ro) session.

Rights are enforced twice: row-level security on every table, and the explicit predicate `PUBLIC` below in every
query (project rules: "Enforce in the service layer and database queries"). Answer keys are never part of a question
read; only `check` returns a key, after the student has answered.

A page of questions costs a fixed number of queries (questions, options, translations, passages, assets, topics,
source links, sources, papers, exams), never one per question.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy import ColumnElement, Select, and_, exists, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.catalogue import service as catalogue
from examverse_api.core.errors import Problem
from examverse_api.questions.models import (
    PublicationStatus,
    Question,
    QuestionAnswer,
    QuestionAsset,
    QuestionLanguage,
    QuestionOption,
    QuestionPassage,
    QuestionSourceLink,
    QuestionTopic,
    QuestionVersion,
    Visibility,
)
from examverse_api.questions.schemas import (
    CheckOut,
    PublicAsset,
    PublicOption,
    PublicPaper,
    PublicPassage,
    PublicQuestion,
    PublicSourceOut,
    PublicTopic,
    PublicTranslation,
)
from examverse_api.questions.scoring import Result, apply_rule, evaluate
from examverse_api.questions.types import QuestionType
from examverse_api.questions.validation import SpecMismatch, parse_key, parse_response, parse_spec
from examverse_api.rights import service as rights
from examverse_api.syllabus import service as syllabus

QuestionSort = Literal["-published_at", "number"]

PUBLIC: ColumnElement[bool] = and_(
    Question.deleted_at.is_(None),
    Question.visibility_scope == Visibility.BANK,
    Question.publication_status == PublicationStatus.PUBLISHED,
    Question.published_version_id.is_not(None),
    func.questions.question_rights_allow_public(Question.id),
)
NUMBER_KEY = func.lpad(func.coalesce(Question.question_number, ""), 20, "0")
INVALID_CURSOR = Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.")


def _base() -> Select[Question, QuestionVersion]:
    return (
        select(Question, QuestionVersion)
        .join(QuestionVersion, QuestionVersion.id == Question.published_version_id)
        .where(PUBLIC)
    )


@dataclass(frozen=True)
class Filters:
    exam: str | None = None
    paper_id: uuid.UUID | None = None
    question_type: str | None = None
    origin: str | None = None
    difficulty: str | None = None
    year_gte: int | None = None
    year_lte: int | None = None
    subject_id: uuid.UUID | None = None
    chapter_id: uuid.UUID | None = None
    topic_id: uuid.UUID | None = None


async def _filtered(db: AsyncSession, f: Filters) -> Select[Question, QuestionVersion] | None:
    """None when a filter names something that does not exist publicly (the result is simply empty)."""
    stmt = _base()
    exam_ids: list[uuid.UUID] | None = None
    if f.exam:
        found = await catalogue.exam_ids_for_slugs(db, [f.exam])
        if not found:
            return None
        exam_ids = list(found.values())
        stmt = stmt.where(Question.exam_id.in_(exam_ids))
    if f.paper_id:
        stmt = stmt.where(Question.paper_id == f.paper_id)
    if f.question_type:
        stmt = stmt.where(Question.question_type == f.question_type)
    if f.origin:
        stmt = stmt.where(Question.origin == f.origin)
    if f.difficulty:
        stmt = stmt.where(Question.difficulty == f.difficulty)
    if f.year_gte is not None or f.year_lte is not None:
        paper_ids = await catalogue.paper_ids_in_years(db, exam_ids, f.year_gte, f.year_lte)
        if not paper_ids:
            return None
        stmt = stmt.where(Question.paper_id.in_(paper_ids))
    node: tuple[syllabus.NodeType, uuid.UUID] | None = None
    if f.topic_id:
        node = ("TOPIC", f.topic_id)
    elif f.chapter_id:
        node = ("CHAPTER", f.chapter_id)
    elif f.subject_id:
        node = ("SUBJECT", f.subject_id)
    if node is not None:
        node_ids = await syllabus.node_and_descendants(db, *node)
        stmt = stmt.where(
            exists().where(
                QuestionTopic.question_id == Question.id,
                QuestionTopic.status == "APPROVED",
                QuestionTopic.node_id.in_(node_ids),
            )
        )
    return stmt


async def list_public(
    db: AsyncSession, f: Filters, *, sort: QuestionSort, limit: int, after: dict[str, Any] | None
) -> tuple[list[PublicQuestion], dict[str, Any] | None]:
    if sort == "number" and f.paper_id is None:
        raise Problem(400, "invalid_filter", "Sorting by question number needs a paper_id filter.")
    stmt = await _filtered(db, f)
    if stmt is None:
        return [], None
    try:
        if sort == "-published_at":
            stmt = stmt.order_by(Question.published_at.desc(), Question.id.desc())
            if after is not None:
                position = (datetime.fromisoformat(str(after["p"])), uuid.UUID(str(after["id"])))
                stmt = stmt.where(tuple_(Question.published_at, Question.id) < position)
        else:
            stmt = stmt.order_by(NUMBER_KEY, Question.id)
            if after is not None:
                stmt = stmt.where(tuple_(NUMBER_KEY, Question.id) > (str(after["k"]), uuid.UUID(str(after["id"]))))
    except (KeyError, ValueError):
        raise INVALID_CURSOR from None
    rows = (await db.execute(stmt.limit(limit + 1))).all()
    more = len(rows) > limit
    rows = rows[:limit]
    out = await hydrate(db, rows)
    next_position: dict[str, Any] | None = None
    if more and rows:
        last = rows[-1][0]
        if sort == "-published_at":
            next_position = {"p": last.published_at.isoformat() if last.published_at else "", "id": str(last.id)}
        else:
            next_position = {"k": (last.question_number or "").rjust(20, "0"), "id": str(last.id)}
    return out, next_position


async def get_public(db: AsyncSession, question_id: uuid.UUID) -> PublicQuestion:
    row = (await db.execute(_base().where(Question.id == question_id))).first()
    if row is None:
        raise Problem(404, "not_found", "This question is not available.")
    return (await hydrate(db, [row]))[0]


async def public_count(db: AsyncSession, exam_id: uuid.UUID) -> int:
    return (
        await db.execute(select(func.count()).select_from(Question).where(PUBLIC, Question.exam_id == exam_id))
    ).scalar_one()


async def hydrate(db: AsyncSession, rows: Sequence[tuple[Question, QuestionVersion]]) -> list[PublicQuestion]:
    if not rows:
        return []
    version_ids = [v.id for _, v in rows]
    question_ids = [q.id for q, _ in rows]
    options: dict[uuid.UUID, list[QuestionOption]] = defaultdict(list)
    for o in (
        await db.execute(
            select(QuestionOption)
            .where(QuestionOption.question_version_id.in_(version_ids))
            .order_by(QuestionOption.sort_order)
        )
    ).scalars():
        options[o.question_version_id].append(o)
    translations: dict[uuid.UUID, list[QuestionLanguage]] = defaultdict(list)
    for t in (
        await db.execute(select(QuestionLanguage).where(QuestionLanguage.question_version_id.in_(version_ids)))
    ).scalars():
        translations[t.question_version_id].append(t)
    passage_ids = {q.passage_id for q, _ in rows if q.passage_id}
    passages = (
        {
            p.id: p
            for p in (await db.execute(select(QuestionPassage).where(QuestionPassage.id.in_(passage_ids)))).scalars()
        }
        if passage_ids
        else {}
    )
    assets: dict[uuid.UUID, list[QuestionAsset]] = defaultdict(list)
    for a in (
        await db.execute(
            select(QuestionAsset)
            .where(or_(QuestionAsset.question_id.in_(question_ids), QuestionAsset.passage_id.in_(passage_ids)))
            .order_by(QuestionAsset.sort_order)
        )
    ).scalars():
        assets[a.question_id or a.passage_id].append(a)  # type: ignore[index]
    topics: dict[uuid.UUID, list[QuestionTopic]] = defaultdict(list)
    for tp in (
        await db.execute(
            select(QuestionTopic).where(QuestionTopic.question_id.in_(question_ids), QuestionTopic.status == "APPROVED")
        )
    ).scalars():
        topics[tp.question_id].append(tp)
    links: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for link in (
        await db.execute(select(QuestionSourceLink).where(QuestionSourceLink.question_id.in_(question_ids)))
    ).scalars():
        links[link.question_id].add(link.source_id)
    sources = await rights.public_sources(db, {s for ids in links.values() for s in ids})
    papers = await catalogue.paper_info(db, {q.paper_id for q, _ in rows if q.paper_id})
    slugs = await catalogue.exam_slugs(db, {q.exam_id for q, _ in rows})

    out: list[PublicQuestion] = []
    for q, v in rows:
        paper = papers.get(q.paper_id) if q.paper_id else None
        passage = passages.get(q.passage_id) if q.passage_id else None
        out.append(
            PublicQuestion(
                id=q.id,
                exam_slug=slugs[q.exam_id],
                paper=PublicPaper(
                    id=paper.id,
                    year=paper.year,
                    paper_code=paper.paper_code,
                    shift=paper.shift,
                    session=paper.session,
                    set_label=paper.set_label,
                )
                if paper
                else None,
                question_number=q.question_number,
                question_type=q.question_type,
                origin=q.origin,
                verification_status=q.verification_status,
                difficulty=q.difficulty,
                marks=q.marks,
                negative_marks=q.negative_marks,
                presentation_tags=q.presentation_tags,
                is_demo=q.is_demo,
                published_at=q.published_at,
                version_no=v.version_no,
                original_language=v.original_language,
                stem_markdown=v.stem_markdown,
                answer_spec=v.answer_spec,
                options=[
                    PublicOption(label=o.label, side=o.side, body_markdown=o.body_markdown) for o in options[v.id]
                ],
                translations=[
                    PublicTranslation(
                        language=t.language,
                        stem_markdown=t.stem_markdown,
                        options_markdown=t.options_markdown,
                        is_original=t.is_original,
                        translation_origin=t.translation_origin,
                    )
                    for t in translations[v.id]
                ],
                passage=PublicPassage(
                    id=passage.id,
                    title=passage.title,
                    body_markdown=passage.body_markdown,
                    assets=[PublicAsset.of(a) for a in assets[passage.id]],
                )
                if passage
                else None,
                assets=[PublicAsset.of(a) for a in assets[q.id]],
                topics=[PublicTopic(node_type=tp.node_type, node_id=tp.node_id) for tp in topics[q.id]],
                sources=[
                    PublicSourceOut(
                        kind=s.kind,
                        name=s.name,
                        attribution_text=s.attribution_text,
                        licence_name=s.licence_name,
                        licence_url=s.licence_url,
                    )
                    for sid in sorted(links[q.id])
                    if (s := sources.get(sid)) is not None
                ],
            )
        )
    return out


async def check(db: AsyncSession, question_id: uuid.UUID, response_data: dict[str, Any]) -> CheckOut:
    """Practice mode only (never the live exam path): score one answer and reveal the authoritative key."""
    row = (await db.execute(_base().where(Question.id == question_id))).first()
    if row is None:
        raise Problem(404, "not_found", "This question is not available.")
    question, version = row
    answer = (
        await db.execute(
            select(QuestionAnswer).where(
                QuestionAnswer.question_version_id == version.id, QuestionAnswer.is_authoritative.is_(True)
            )
        )
    ).scalar_one_or_none()
    if answer is None:
        raise Problem(409, "no_answer_key", "This question has no published answer key yet.")
    spec = parse_spec(version.answer_spec)
    key = parse_key(spec, answer.answer_value)
    try:
        response = parse_response(spec, response_data)
    except (ValidationError, SpecMismatch) as exc:
        raise Problem(422, "invalid_response", "That answer does not fit this question.") from exc
    evaluation = evaluate(spec, key, response)
    rule = await catalogue.marking_rule(
        db, question.paper_id, question.section_id, QuestionType(question.question_type)
    )
    marks = apply_rule(evaluation, rule).marks if rule is not None else None
    return CheckOut(
        result=evaluation.result,
        correct=evaluation.result is Result.CORRECT,
        marks_preview=marks,
        key=answer.answer_value,
        key_kind=answer.key_kind,
    )
