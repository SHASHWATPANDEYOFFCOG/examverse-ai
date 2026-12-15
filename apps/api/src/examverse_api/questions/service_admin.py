"""Staff workflow for the question bank (spec E1, CONTENT_RIGHTS_POLICY §4).

    DRAFT --submit--> IN_REVIEW --approve--> APPROVED --publish--> PUBLISHED --withdraw--> WITHDRAWN
      ^                  |reject                                                            |
      +------------------+------------------------------ edit ------------------------------+

- Every content edit writes a new `question_versions` row; a published version is locked by trigger. A published
  question is withdrawn before it is edited (409 `withdraw_first`), so unreviewed text is never public.
- Separation of duties: a reviewer cannot approve a version they wrote; publication needs ADMIN or SUPER_ADMIN and
  fails unless every linked source allows public display (409 `rights_not_cleared`) and no topic tag is still a
  suggestion (409 `classification_unreviewed`).
- AI_GENERATED and PRIVATE_UPLOAD questions are not created here (AI pipeline M4/M7, private uploads M7).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import case, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.catalogue import service as catalogue
from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.core.writes import bump, check_version, flush_or_conflict
from examverse_api.questions import types as t
from examverse_api.questions.hashing import OptionText, content_hash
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
from examverse_api.questions.sanitise import MAX_TABLE_HTML, InvalidTable, sanitise_table_html
from examverse_api.questions.validation import KEY, SPEC, SpecMismatch, parse_key, parse_spec
from examverse_api.rights import service_admin as rights
from examverse_api.syllabus import service as syllabus

Markdown = Annotated[str, Field(min_length=1, max_length=20000)]
Language = Literal["en", "hi"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OptionIn(_In):
    label: t.Label
    side: Literal["LEFT", "RIGHT"] | None = None
    body_markdown: Annotated[str, Field(min_length=1, max_length=5000)]


class KeyIn(_In):
    key_kind: Literal["OFFICIAL_PROVISIONAL", "OFFICIAL_FINAL", "LICENSED", "EXPERT"]
    answer_value: dict[str, Any]
    source_id: uuid.UUID | None = None


class TranslationIn(_In):
    language: Language
    stem_markdown: Markdown
    options_markdown: dict[t.Label, Annotated[str, Field(min_length=1, max_length=5000)]] = Field(default_factory=dict)
    translation_origin: Literal["OFFICIAL", "HUMAN"]  # AI_REVIEWED arrives with the AI pipeline


class ContentIn(_In):
    original_language: Language
    stem_markdown: Markdown
    answer_spec: dict[str, Any]
    options: list[OptionIn] = Field(default_factory=list, max_length=20)
    key: KeyIn
    translations: list[TranslationIn] = Field(default_factory=list, max_length=1)
    change_reason: Annotated[str, Field(max_length=500)] | None = None


class MetaIn(_In):
    paper_id: uuid.UUID | None = None
    question_number: Annotated[str, Field(min_length=1, max_length=20)] | None = None
    section_id: uuid.UUID | None = None
    passage_id: uuid.UUID | None = None
    difficulty: Literal["EASY", "MEDIUM", "HARD"] | None = None
    marks: Annotated[Decimal, Field(ge=0, max_digits=5, decimal_places=2)] | None = None
    negative_marks: Annotated[Decimal, Field(ge=0, max_digits=5, decimal_places=2)] | None = None
    is_bonus: bool = False
    presentation_tags: list[Literal["DIAGRAM", "IMAGE", "GRAPH", "TABLE"]] = Field(default_factory=list)


class QuestionIn(MetaIn):
    exam_id: uuid.UUID
    question_type: t.QuestionType
    origin: Literal["OFFICIAL_PYQ", "LICENSED", "EXPERT_VERIFIED"]
    content: ContentIn


class QuestionPatch(MetaIn):
    version: int
    content: ContentIn | None = None  # None: metadata only, no new version


class TableAssetIn(_In):
    version: int
    table_html: Annotated[str, Field(min_length=1, max_length=MAX_TABLE_HTML)]
    alt_text_en: Annotated[str, Field(min_length=1, max_length=1000)]
    alt_text_hi: Annotated[str, Field(min_length=1, max_length=1000)] | None = None
    source_id: uuid.UUID | None = None
    sort_order: int = 0


class LinkIn(_In):
    source_id: uuid.UUID
    contribution: Literal["STEM", "OPTIONS", "ANSWER_KEY", "ASSETS", "TRANSLATION"]
    page_reference: Annotated[str, Field(max_length=100)] | None = None


class TopicIn(_In):
    node_type: syllabus.NodeType
    node_id: uuid.UUID
    weight: Annotated[Decimal, Field(gt=0, le=1, max_digits=4, decimal_places=3)] = Decimal(1)


Action = Literal["submit", "approve", "reject", "publish", "withdraw"]


# --- validation ---------------------------------------------------------------------------------------------------


def _labels(options: list[OptionIn], side: str | None) -> list[str]:
    return [o.label for o in options if o.side == side]


def check_options(spec: t.AnswerSpec, options: list[OptionIn]) -> None:
    """Options must be exactly the ones the spec names (ADR-039), on the right side for match types."""
    inner = spec.inner if isinstance(spec, t.PassageItemSpec | t.CaseStudyItemSpec) else spec
    expected: dict[str | None, list[str]] = {}
    if isinstance(inner, t.McqSpec | t.AssertionReasonSpec | t.MsqSpec):
        expected = {None: inner.option_labels}
    elif isinstance(inner, t.CodingSpec) and inner.mode == "CHOICE":
        expected = {None: inner.option_labels or []}
    elif isinstance(inner, t.MatchSpec):
        expected = {"LEFT": inner.left_labels, "RIGHT": inner.right_labels}
    elif isinstance(inner, t.MatrixMatchSpec):
        expected = {"LEFT": inner.row_labels, "RIGHT": inner.col_labels}
    keys = [(o.side or "", o.label) for o in options]
    if len(set(keys)) != len(keys):
        raise Problem(422, "invalid_options", "Option labels must be unique on each side.")
    for side in {o.side for o in options} | set(expected):
        if sorted(_labels(options, side)) != sorted(expected.get(side, [])):
            where = f" ({side.lower()} column)" if side else ""
            raise Problem(422, "invalid_options", f"The options{where} must match the labels in answer_spec.")


def _validated(question_type: t.QuestionType, content: ContentIn) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        spec = parse_spec(content.answer_spec)
        key = parse_key(spec, content.key.answer_value)
    except (ValidationError, SpecMismatch) as exc:
        detail = str(exc) if isinstance(exc, SpecMismatch) else f"{exc.error_count()} problem(s) in the spec or key"
        raise Problem(422, "invalid_answer_spec", f"The answer spec or key is not valid: {detail}.") from None
    if spec.type != question_type:
        raise Problem(422, "invalid_answer_spec", f"answer_spec is for {spec.type}, the question is {question_type}.")
    check_options(spec, content.options)
    labels = {o.label for o in content.options}
    for tr in content.translations:
        if tr.language == content.original_language:
            raise Problem(422, "invalid_translation", "A translation must be in another language than the original.")
        if set(tr.options_markdown) - labels:
            raise Problem(422, "invalid_translation", "Translated options must use the question's option labels.")
    spec_json: dict[str, Any] = SPEC.dump_python(spec, mode="json")
    key_json: dict[str, Any] = KEY.dump_python(key, mode="json")
    return spec_json, key_json


async def _check_meta(db: AsyncSession, exam_id: uuid.UUID, meta: MetaIn, question_type: str, origin: str) -> None:
    if meta.paper_id is not None:
        paper = (await catalogue.paper_info(db, {meta.paper_id})).get(meta.paper_id)
        if paper is None or paper.exam_id != exam_id:
            raise Problem(422, "invalid_paper", "The paper does not belong to this exam.")
    elif origin == "OFFICIAL_PYQ":
        raise Problem(422, "invalid_paper", "An official previous-year question names its paper.")
    if meta.question_number is not None and meta.paper_id is None:
        raise Problem(422, "invalid_paper", "A question number only makes sense within a paper.")
    if meta.section_id is not None:
        sections = {s.id for _, secs in await catalogue.patterns(db, exam_id) for s in secs}
        if meta.section_id not in sections:
            raise Problem(422, "invalid_section", "The section does not belong to this exam's patterns.")
    if question_type in t.CONTAINER_TYPES and meta.passage_id is None:
        raise Problem(422, "invalid_passage", "Passage and case-study items need a passage.")
    if meta.passage_id is not None:
        passage = await db.get(QuestionPassage, meta.passage_id)
        if (
            passage is None
            or passage.exam_id != exam_id
            or passage.deleted_at is not None
            or passage.visibility_scope != Visibility.BANK
        ):
            raise Problem(422, "invalid_passage", "The passage does not belong to this exam.")


# --- writes -------------------------------------------------------------------------------------------------------


async def _write_version(
    db: AsyncSession, question: Question, content: ContentIn, author: uuid.UUID, version_no: int
) -> QuestionVersion:
    spec, key = _validated(t.QuestionType(question.question_type), content)
    if content.key.source_id is not None:
        await rights.require_sources(db, {content.key.source_id}, demo=question.is_demo)
    version = QuestionVersion(
        question_id=question.id,
        version_no=version_no,
        original_language=content.original_language,
        stem_markdown=content.stem_markdown,
        answer_spec=spec,
        answer_spec_schema_version=t.SCHEMA_VERSION,
        content_hash=content_hash(
            question.question_type,
            content.stem_markdown,
            [OptionText(o.label, o.body_markdown, o.side) for o in content.options],
            spec,
        ),
        change_reason=content.change_reason,
        created_by=author,
    )
    db.add(version)
    await db.flush()
    db.add_all(
        QuestionOption(
            question_version_id=version.id, label=o.label, side=o.side, body_markdown=o.body_markdown, sort_order=i
        )
        for i, o in enumerate(content.options)
    )
    db.add(
        QuestionAnswer(
            question_version_id=version.id,
            key_kind=content.key.key_kind,
            answer_value=key,
            schema_version=t.SCHEMA_VERSION,
            source_id=content.key.source_id,
            is_authoritative=True,
            created_by=author,
        )
    )
    original_origin = "OFFICIAL" if question.origin == "OFFICIAL_PYQ" else "HUMAN"
    db.add(
        QuestionLanguage(
            question_version_id=version.id,
            language=content.original_language,
            stem_markdown=content.stem_markdown,
            options_markdown={o.label: o.body_markdown for o in content.options},
            is_original=True,
            translation_origin=original_origin,
        )
    )
    db.add_all(
        QuestionLanguage(
            question_version_id=version.id,
            language=tr.language,
            stem_markdown=tr.stem_markdown,
            options_markdown=tr.options_markdown,
            is_original=False,
            translation_origin=tr.translation_origin,
        )
        for tr in content.translations
    )
    question.current_version_id = version.id
    return version


async def create(db: AsyncSession, author: uuid.UUID, data: QuestionIn) -> Question:
    exam = await catalogue.exam_ref(db, data.exam_id)
    is_demo = exam.is_demo
    await _check_meta(db, data.exam_id, data, data.question_type, data.origin)
    question = Question(
        exam_id=data.exam_id,
        question_type=data.question_type.value,
        origin=data.origin,
        visibility_scope=Visibility.BANK,
        publication_status=PublicationStatus.DRAFT,
        verification_status="UNVERIFIED",
        is_demo=is_demo,
        created_by=author,
        **data.model_dump(include=set(MetaIn.model_fields)),
    )
    db.add(question)
    await flush_or_conflict(db, "Another question already has this number in the paper.")
    await _write_version(db, question, data.content, author, 1)
    await flush_or_conflict(db, "The question could not be saved.")
    return question


async def get(db: AsyncSession, question_id: uuid.UUID) -> Question:
    question = await db.get(Question, question_id)
    if question is None or question.deleted_at is not None or question.visibility_scope != Visibility.BANK:
        raise Problem(404, "not_found", "No such question.")
    return question


async def update(db: AsyncSession, author: uuid.UUID, question_id: uuid.UUID, data: QuestionPatch) -> Question:
    question = await get(db, question_id)
    check_version(question, data.version)
    if question.publication_status == PublicationStatus.PUBLISHED:
        raise Problem(409, "withdraw_first", "Withdraw the published question before editing it.")
    await _check_meta(db, question.exam_id, data, question.question_type, question.origin)
    for field in MetaIn.model_fields:
        setattr(question, field, getattr(data, field))
    if data.content is not None:
        last = (
            await db.execute(
                select(func.max(QuestionVersion.version_no)).where(QuestionVersion.question_id == question.id)
            )
        ).scalar_one()
        await _write_version(db, question, data.content, author, (last or 0) + 1)
        # New content needs a new review, whatever state the old content had reached.
        question.publication_status = PublicationStatus.DRAFT
        question.verification_status = "UNVERIFIED"
    bump(question)
    await flush_or_conflict(db, "Another question already has this number in the paper.")
    return question


async def replace_links(db: AsyncSession, question: Question, links: list[LinkIn]) -> None:
    keys = [(link.source_id, link.contribution) for link in links]
    if len(set(keys)) != len(keys):
        raise Problem(422, "invalid_links", "Each source and contribution may appear once.")
    await rights.require_sources(db, {link.source_id for link in links}, demo=question.is_demo)
    await db.execute(delete(QuestionSourceLink).where(QuestionSourceLink.question_id == question.id))
    db.add_all(QuestionSourceLink(question_id=question.id, **link.model_dump()) for link in links)
    bump(question)
    await flush_or_conflict(db, "The source links could not be saved.")


async def replace_topics(db: AsyncSession, question: Question, topics: list[TopicIn], approver: uuid.UUID) -> None:
    """Reviewer-approved tags. Nodes must belong to the exam's active syllabus (no invented topics)."""
    active = await syllabus.active_syllabus_id(db, question.exam_id)
    if topics and active is None:
        raise Problem(422, "no_active_syllabus", "The exam has no active syllabus to tag against.")
    for tp in topics:
        if active is None or not await syllabus.node_in_version(db, tp.node_type, tp.node_id, active):
            raise Problem(422, "invalid_topic", "Every tag must be a node of the exam's active syllabus.")
    await db.execute(delete(QuestionTopic).where(QuestionTopic.question_id == question.id))
    now = utcnow()
    db.add_all(
        QuestionTopic(
            question_id=question.id,
            node_type=tp.node_type,
            node_id=tp.node_id,
            weight=tp.weight,
            status="APPROVED",
            approved_by=approver,
            approved_at=now,
        )
        for tp in topics
    )
    bump(question)
    await flush_or_conflict(db, "Each node may be tagged once.")


def _content_changed(question: Question) -> None:
    """Assets hang off the question, not a version, so changing one is a content change: never on a published
    question, and it sends the question back for review."""
    if question.publication_status == PublicationStatus.PUBLISHED:
        raise Problem(409, "withdraw_first", "Withdraw the published question before changing it.")
    question.publication_status = PublicationStatus.DRAFT
    question.verification_status = "UNVERIFIED"
    bump(question)


async def add_table(db: AsyncSession, author: uuid.UUID, question: Question, data: TableAssetIn) -> QuestionAsset:
    check_version(question, data.version)
    try:
        html = sanitise_table_html(data.table_html)
    except InvalidTable as exc:
        raise Problem(422, "invalid_table", str(exc)) from None
    if data.source_id is not None:
        await rights.require_sources(db, {data.source_id}, demo=question.is_demo)
    _content_changed(question)
    asset = QuestionAsset(
        question_id=question.id,
        kind="TABLE_HTML",
        table_html=html,
        alt_text_en=data.alt_text_en,
        alt_text_hi=data.alt_text_hi,
        source_id=data.source_id,
        sort_order=data.sort_order,
        created_by=author,
    )
    db.add(asset)
    await flush_or_conflict(db, "The table could not be saved.")
    return asset


async def remove_asset(db: AsyncSession, question: Question, asset_id: uuid.UUID, version: int) -> None:
    check_version(question, version)
    asset = await db.get(QuestionAsset, asset_id)
    if asset is None or asset.question_id != question.id:
        raise Problem(404, "not_found", "No such asset on this question.")
    _content_changed(question)
    await db.delete(asset)
    await flush_or_conflict(db, "The asset could not be removed.")


ALLOWED_FROM: dict[str, set[str]] = {
    "submit": {PublicationStatus.DRAFT, PublicationStatus.WITHDRAWN},
    "approve": {PublicationStatus.IN_REVIEW},
    "reject": {PublicationStatus.IN_REVIEW},
    "publish": {PublicationStatus.APPROVED},
    "withdraw": {PublicationStatus.PUBLISHED},
}


async def transition(db: AsyncSession, actor: uuid.UUID, question: Question, action: Action, version: int) -> None:
    check_version(question, version)
    if question.publication_status not in ALLOWED_FROM[action]:
        raise Problem(409, "invalid_transition", f"Cannot {action} a question that is {question.publication_status}.")
    current = await db.get(QuestionVersion, question.current_version_id) if question.current_version_id else None
    if current is None:
        raise Problem(409, "invalid_transition", "The question has no content yet.")
    if action == "submit":
        question.publication_status = PublicationStatus.IN_REVIEW
    elif action == "approve":
        if current.created_by == actor:
            raise Problem(403, "own_work", "Someone other than the author must approve this version.")
        question.publication_status = PublicationStatus.APPROVED
        question.verification_status = "VERIFIED"
    elif action == "reject":
        question.publication_status = PublicationStatus.DRAFT
        question.verification_status = "REJECTED"
    elif action == "publish":
        links = list(
            (
                await db.execute(
                    select(QuestionSourceLink.source_id).where(QuestionSourceLink.question_id == question.id)
                )
            ).scalars()
        )
        answer_sources = list(
            (
                await db.execute(
                    select(QuestionAnswer.source_id).where(
                        QuestionAnswer.question_version_id == current.id, QuestionAnswer.source_id.is_not(None)
                    )
                )
            ).scalars()
        )
        if not links or not await rights.all_allow_public(db, set(links) | {s for s in answer_sources if s}):
            raise Problem(
                409, "rights_not_cleared", "Every linked source must be cleared for public display in India first."
            )
        suggested = (
            await db.execute(
                select(func.count()).where(
                    QuestionTopic.question_id == question.id, QuestionTopic.status == "SUGGESTED"
                )
            )
        ).scalar_one()
        if suggested:
            raise Problem(409, "classification_unreviewed", "A reviewer must accept or reject the suggested topics.")
        current.is_locked = True
        question.published_version_id = current.id
        question.publication_status = PublicationStatus.PUBLISHED
        question.published_at = utcnow()
        question.published_by = actor
    elif action == "withdraw":
        question.publication_status = PublicationStatus.WITHDRAWN
    bump(question)
    await flush_or_conflict(db, "The change could not be saved.")


# --- reads for staff and other modules ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PaperCounts:
    extracted: int = 0
    verified: int = 0
    official_answers: int = 0


async def paper_counts(db: AsyncSession, paper_ids: list[uuid.UUID]) -> dict[uuid.UUID, PaperCounts]:
    """Per paper: questions in the bank (any state), verified questions, and verified questions whose current
    version has an official authoritative key. Withdrawn and dropped questions are not counted as verified."""
    if not paper_ids:
        return {}
    official = (
        select(QuestionAnswer.question_version_id)
        .where(QuestionAnswer.is_authoritative.is_(True), QuestionAnswer.key_kind.like("OFFICIAL_%"))
        .scalar_subquery()
    )
    verified = (Question.verification_status == "VERIFIED") & Question.publication_status.not_in(
        [PublicationStatus.WITHDRAWN, PublicationStatus.DROPPED_BY_AUTHORITY]
    )
    rows = await db.execute(
        select(
            Question.paper_id,
            func.count(),
            func.count(case((verified, 1))),
            func.count(case((verified & Question.current_version_id.in_(official), 1))),
        )
        .where(Question.paper_id.in_(paper_ids), Question.deleted_at.is_(None), Question.visibility_scope == "BANK")
        .group_by(Question.paper_id)
    )
    return {pid: PaperCounts(extracted, ver, off) for pid, extracted, ver, off in rows.all() if pid is not None}
