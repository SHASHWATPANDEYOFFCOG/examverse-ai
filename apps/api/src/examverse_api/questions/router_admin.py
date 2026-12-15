"""Staff routes for the question bank and its publication workflow (see `service_admin` for the state machine).

| Route                      | Roles                                   |
|----------------------------|-----------------------------------------|
| create, edit, links, submit| CONTENT_MANAGER, ADMIN, SUPER_ADMIN     |
| topics                     | CONTENT_MANAGER, QUESTION_REVIEWER, ADMIN, SUPER_ADMIN |
| approve, reject            | QUESTION_REVIEWER, ADMIN, SUPER_ADMIN (never the version's author) |
| publish, withdraw          | ADMIN, SUPER_ADMIN                      |
| list, detail               | every staff role                        |

Responses here include answer keys and evidence-free source ids; they are staff-only and never cached.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.deps import SessionDep
from examverse_api.core.envelope import Envelope, Page, PagedEnvelope, ok
from examverse_api.core.errors import Problem
from examverse_api.core.pagination import Cursor, Limit, cursor_id, decode_cursor, encode_cursor
from examverse_api.core.writes import check_version, snapshot
from examverse_api.identity.deps import Principal, require_user
from examverse_api.identity.models import STAFF_ROLES, RoleCode
from examverse_api.platform import audit, idempotency
from examverse_api.questions import service_admin as service
from examverse_api.questions.models import (
    PublicationStatus,
    Question,
    QuestionAnswer,
    QuestionAsset,
    QuestionLanguage,
    QuestionOption,
    QuestionSourceLink,
    QuestionTopic,
    QuestionVersion,
    Visibility,
)

router = APIRouter(tags=["admin-questions"])
R = RoleCode
Authors = Annotated[Principal, Depends(require_user(roles=[R.CONTENT_MANAGER, R.ADMIN, R.SUPER_ADMIN]))]
Taggers = Annotated[
    Principal, Depends(require_user(roles=[R.CONTENT_MANAGER, R.QUESTION_REVIEWER, R.ADMIN, R.SUPER_ADMIN]))
]
Reviewers = Annotated[Principal, Depends(require_user(roles=[R.QUESTION_REVIEWER, R.ADMIN, R.SUPER_ADMIN]))]
Publishers = Annotated[Principal, Depends(require_user(roles=[R.ADMIN, R.SUPER_ADMIN]))]
Staff = Annotated[Principal, Depends(require_user(roles=sorted(STAFF_ROLES)))]

META_FIELDS = (
    "exam_id",
    "paper_id",
    "question_number",
    "section_id",
    "passage_id",
    "question_type",
    "origin",
    "difficulty",
    "marks",
    "negative_marks",
    "is_bonus",
    "presentation_tags",
    "publication_status",
    "verification_status",
)


class Created(BaseModel):
    id: uuid.UUID
    version: int


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TransitionIn(_In):
    version: int
    reason: Annotated[str, Field(min_length=3, max_length=1000)] | None = None


class LinksIn(_In):
    version: int
    links: list[service.LinkIn] = Field(max_length=20)


class TopicsIn(_In):
    version: int
    topics: list[service.TopicIn] = Field(max_length=20)


# --- outputs ------------------------------------------------------------------------------------------------------


class OptionOut(BaseModel):
    label: str
    side: str | None
    body_markdown: str


class KeyOut(BaseModel):
    key_kind: str
    answer_value: dict[str, Any]
    source_id: uuid.UUID | None


class LanguageOut(BaseModel):
    language: str
    stem_markdown: str
    options_markdown: dict[str, Any]
    is_original: bool
    translation_origin: str


class VersionOut(BaseModel):
    id: uuid.UUID
    version_no: int
    original_language: str
    stem_markdown: str
    answer_spec: dict[str, Any]
    is_locked: bool
    change_reason: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    options: list[OptionOut]
    key: KeyOut | None
    languages: list[LanguageOut]


class LinkOut(BaseModel):
    source_id: uuid.UUID
    contribution: str
    page_reference: str | None


class TopicOut(BaseModel):
    node_type: str
    node_id: uuid.UUID
    weight: Decimal
    status: str


class QuestionSummary(BaseModel):
    id: uuid.UUID
    version: int
    exam_id: uuid.UUID
    paper_id: uuid.UUID | None
    question_number: str | None
    section_id: uuid.UUID | None
    passage_id: uuid.UUID | None
    question_type: str
    origin: str
    difficulty: str | None
    marks: Decimal | None
    negative_marks: Decimal | None
    is_bonus: bool
    presentation_tags: list[str]
    publication_status: str
    verification_status: str
    is_demo: bool
    current_version_id: uuid.UUID | None
    published_version_id: uuid.UUID | None
    published_at: datetime | None
    updated_at: datetime


class AssetOut(BaseModel):
    id: uuid.UUID
    kind: str
    table_html: str | None
    alt_text_en: str
    alt_text_hi: str | None
    source_id: uuid.UUID | None
    sort_order: int


class QuestionDetail(QuestionSummary):
    current: VersionOut | None
    links: list[LinkOut]
    topics: list[TopicOut]
    assets: list[AssetOut]


def _summary(q: Question) -> QuestionSummary:
    return QuestionSummary.model_validate(q, from_attributes=True)


async def _version_out(db: AsyncSession, version_id: uuid.UUID | None) -> VersionOut | None:
    if version_id is None:
        return None
    v = await db.get(QuestionVersion, version_id)
    if v is None:
        return None
    options = (
        await db.execute(
            select(QuestionOption).where(QuestionOption.question_version_id == v.id).order_by(QuestionOption.sort_order)
        )
    ).scalars()
    key = (
        await db.execute(
            select(QuestionAnswer).where(
                QuestionAnswer.question_version_id == v.id, QuestionAnswer.is_authoritative.is_(True)
            )
        )
    ).scalar_one_or_none()
    languages = (
        await db.execute(
            select(QuestionLanguage)
            .where(QuestionLanguage.question_version_id == v.id)
            .order_by(QuestionLanguage.is_original.desc(), QuestionLanguage.language)
        )
    ).scalars()
    return VersionOut(
        id=v.id,
        version_no=v.version_no,
        original_language=v.original_language,
        stem_markdown=v.stem_markdown,
        answer_spec=v.answer_spec,
        is_locked=v.is_locked,
        change_reason=v.change_reason,
        created_by=v.created_by,
        created_at=v.created_at,
        options=[OptionOut(label=o.label, side=o.side, body_markdown=o.body_markdown) for o in options],
        key=KeyOut(key_kind=key.key_kind, answer_value=key.answer_value, source_id=key.source_id) if key else None,
        languages=[LanguageOut.model_validate(lang, from_attributes=True) for lang in languages],
    )


async def _detail(db: AsyncSession, q: Question) -> QuestionDetail:
    links = (await db.execute(select(QuestionSourceLink).where(QuestionSourceLink.question_id == q.id))).scalars()
    topics = (await db.execute(select(QuestionTopic).where(QuestionTopic.question_id == q.id))).scalars()
    assets = (
        await db.execute(
            select(QuestionAsset).where(QuestionAsset.question_id == q.id).order_by(QuestionAsset.sort_order)
        )
    ).scalars()
    return QuestionDetail(
        **_summary(q).model_dump(),
        current=await _version_out(db, q.current_version_id),
        links=[LinkOut.model_validate(link, from_attributes=True) for link in links],
        topics=[TopicOut.model_validate(tp, from_attributes=True) for tp in topics],
        assets=[AssetOut.model_validate(a, from_attributes=True) for a in assets],
    )


# --- writes -------------------------------------------------------------------------------------------------------


@router.post("/admin/questions", status_code=201, response_model=Envelope[Created])
async def create_question(data: service.QuestionIn, request: Request, principal: Authors, db: SessionDep) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    question = await service.create(db, principal.user_id, data)
    await audit.record(
        db,
        actor=principal.actor(),
        action="questions.create",
        entity_type="question",
        entity_id=question.id,
        after={**snapshot(question, META_FIELDS), "current_version_id": str(question.current_version_id)},
    )
    out = ok(Created(id=question.id, version=question.version or 1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.patch("/admin/questions/{question_id}", response_model=Envelope[Created])
async def update_question(
    question_id: uuid.UUID, data: service.QuestionPatch, principal: Authors, db: SessionDep
) -> Any:
    question = await service.get(db, question_id)
    before = {**snapshot(question, META_FIELDS), "current_version_id": str(question.current_version_id)}
    await service.update(db, principal.user_id, question_id, data)
    await audit.record(
        db,
        actor=principal.actor(),
        action="questions.update",
        entity_type="question",
        entity_id=question.id,
        before=before,
        after={**snapshot(question, META_FIELDS), "current_version_id": str(question.current_version_id)},
    )
    await db.commit()
    return ok(Created(id=question.id, version=question.version))


def _editable(question: Question, version: int) -> None:
    check_version(question, version)
    if question.publication_status == PublicationStatus.PUBLISHED:
        raise Problem(409, "withdraw_first", "Withdraw the published question before changing it.")


@router.put("/admin/questions/{question_id}/sources", response_model=Envelope[Created])
async def set_sources(question_id: uuid.UUID, data: LinksIn, principal: Authors, db: SessionDep) -> Any:
    """Replace the question's source links. Publication later requires every linked source to be cleared."""
    question = await service.get(db, question_id)
    _editable(question, data.version)
    await service.replace_links(db, question, data.links)
    await audit.record(
        db,
        actor=principal.actor(),
        action="questions.sources_set",
        entity_type="question",
        entity_id=question.id,
        after={"links": [link.model_dump(mode="json") for link in data.links]},
    )
    await db.commit()
    return ok(Created(id=question.id, version=question.version))


@router.put("/admin/questions/{question_id}/topics", response_model=Envelope[Created])
async def set_topics(question_id: uuid.UUID, data: TopicsIn, principal: Taggers, db: SessionDep) -> Any:
    question = await service.get(db, question_id)
    _editable(question, data.version)
    await service.replace_topics(db, question, data.topics, principal.user_id)
    await audit.record(
        db,
        actor=principal.actor(),
        action="questions.topics_set",
        entity_type="question",
        entity_id=question.id,
        after={"topics": [tp.model_dump(mode="json") for tp in data.topics]},
    )
    await db.commit()
    return ok(Created(id=question.id, version=question.version))


class AssetRemoveIn(_In):
    version: int


@router.post("/admin/questions/{question_id}/tables", status_code=201, response_model=Envelope[Created])
async def add_table(question_id: uuid.UUID, data: service.TableAssetIn, principal: Authors, db: SessionDep) -> Any:
    """Attach a table. The HTML is cleaned to an allow-list (questions/sanitise.py); the question returns to DRAFT.
    Image assets arrive with the upload pipeline (M3)."""
    question = await service.get(db, question_id)
    asset = await service.add_table(db, principal.user_id, question, data)
    await audit.record(
        db,
        actor=principal.actor(),
        action="questions.asset_add",
        entity_type="question",
        entity_id=question.id,
        after={"asset_id": str(asset.id), "kind": asset.kind, "publication_status": question.publication_status},
    )
    await db.commit()
    return ok(Created(id=asset.id, version=question.version))


@router.post("/admin/questions/{question_id}/assets/{asset_id}/delete", response_model=Envelope[Created])
async def remove_asset(
    question_id: uuid.UUID, asset_id: uuid.UUID, data: AssetRemoveIn, principal: Authors, db: SessionDep
) -> Any:
    question = await service.get(db, question_id)
    await service.remove_asset(db, question, asset_id, data.version)
    await audit.record(
        db,
        actor=principal.actor(),
        action="questions.asset_remove",
        entity_type="question",
        entity_id=question.id,
        after={"asset_id": str(asset_id), "publication_status": question.publication_status},
    )
    await db.commit()
    return ok(Created(id=question.id, version=question.version))


async def _transition(
    db: AsyncSession, principal: Principal, question_id: uuid.UUID, action: service.Action, data: TransitionIn
) -> Any:
    question = await service.get(db, question_id)
    if action in ("reject", "withdraw") and not data.reason:
        raise Problem(422, "reason_required", f"Say why you {action} this question.")
    before = snapshot(question, ("publication_status", "verification_status", "published_version_id"))
    await service.transition(db, principal.user_id, question, action, data.version)
    await audit.record(
        db,
        actor=principal.actor(),
        action=f"questions.{action}",
        entity_type="question",
        entity_id=question.id,
        before=before,
        after={
            **snapshot(question, ("publication_status", "verification_status", "published_version_id")),
            "version_id": str(question.current_version_id),
            "reason": data.reason,
        },
    )
    await db.commit()
    return ok(Created(id=question.id, version=question.version))


@router.post("/admin/questions/{question_id}/submit", response_model=Envelope[Created])
async def submit(question_id: uuid.UUID, data: TransitionIn, principal: Authors, db: SessionDep) -> Any:
    return await _transition(db, principal, question_id, "submit", data)


@router.post("/admin/questions/{question_id}/approve", response_model=Envelope[Created])
async def approve(question_id: uuid.UUID, data: TransitionIn, principal: Reviewers, db: SessionDep) -> Any:
    return await _transition(db, principal, question_id, "approve", data)


@router.post("/admin/questions/{question_id}/reject", response_model=Envelope[Created])
async def reject(question_id: uuid.UUID, data: TransitionIn, principal: Reviewers, db: SessionDep) -> Any:
    return await _transition(db, principal, question_id, "reject", data)


@router.post("/admin/questions/{question_id}/publish", response_model=Envelope[Created])
async def publish(question_id: uuid.UUID, data: TransitionIn, principal: Publishers, db: SessionDep) -> Any:
    return await _transition(db, principal, question_id, "publish", data)


@router.post("/admin/questions/{question_id}/withdraw", response_model=Envelope[Created])
async def withdraw(question_id: uuid.UUID, data: TransitionIn, principal: Publishers, db: SessionDep) -> Any:
    return await _transition(db, principal, question_id, "withdraw", data)


# --- reads --------------------------------------------------------------------------------------------------------


@router.get("/admin/questions/{question_id}", response_model=Envelope[QuestionDetail])
async def get_question(question_id: uuid.UUID, _staff: Staff, db: SessionDep) -> Any:
    return ok(await _detail(db, await service.get(db, question_id)))


@router.get("/admin/questions", response_model=PagedEnvelope[QuestionSummary])
async def list_questions(
    _staff: Staff,
    db: SessionDep,
    exam_id: uuid.UUID | None = None,
    paper_id: uuid.UUID | None = None,
    status: PublicationStatus | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Any:
    """Bank questions, newest first; filter by exam, paper or workflow state (the review queue is status=IN_REVIEW)."""
    position = decode_cursor("admin_questions", cursor)
    stmt = select(Question).where(Question.deleted_at.is_(None), Question.visibility_scope == Visibility.BANK)
    if exam_id is not None:
        stmt = stmt.where(Question.exam_id == exam_id)
    if paper_id is not None:
        stmt = stmt.where(Question.paper_id == paper_id)
    if status is not None:
        stmt = stmt.where(Question.publication_status == status)
    if position is not None:
        stmt = stmt.where(Question.id < cursor_id(position))
    rows = list((await db.execute(stmt.order_by(Question.id.desc()).limit(limit + 1))).scalars())
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor("admin_questions", {"id": str(rows[-1].id)}) if more else None
    return PagedEnvelope[QuestionSummary](
        data=[_summary(q) for q in rows], meta=Page(next_cursor=next_cursor, has_more=more)
    )
