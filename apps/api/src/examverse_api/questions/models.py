"""Question bank tables (DATABASE_DESIGN §4, migration 0003). Schema `questions`.

Published versions are immutable (trigger), and the public pool only ever sees the published version of a question
whose sources are all cleared (row-level security). Writers set `current_version_id`; publication sets
`published_version_id` and locks that version.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import LargeBinary, Numeric, SmallInteger, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from examverse_api.core.columns import AuditMixin, IdMixin, SoftDeleteMixin, VersionMixin
from examverse_api.core.db import Base

SCHEMA = "questions"


class Origin(StrEnum):
    OFFICIAL_PYQ = "OFFICIAL_PYQ"
    LICENSED = "LICENSED"
    EXPERT_VERIFIED = "EXPERT_VERIFIED"
    AI_GENERATED = "AI_GENERATED"
    PRIVATE_UPLOAD = "PRIVATE_UPLOAD"


class PublicationStatus(StrEnum):
    DRAFT = "DRAFT"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    PUBLISHED = "PUBLISHED"
    WITHDRAWN = "WITHDRAWN"
    DROPPED_BY_AUTHORITY = "DROPPED_BY_AUTHORITY"


class Visibility(StrEnum):
    BANK = "BANK"
    ADMIN_PRIVATE = "ADMIN_PRIVATE"
    OWNER_PRIVATE = "OWNER_PRIVATE"


class QuestionPassage(IdMixin, AuditMixin, SoftDeleteMixin, VersionMixin, Base):
    __tablename__ = "question_passages"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    exam_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    title: Mapped[str | None] = mapped_column(Text)
    body_markdown: Mapped[str] = mapped_column(Text)
    original_language: Mapped[str] = mapped_column(Text)
    visibility_scope: Mapped[str] = mapped_column(Text)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_demo: Mapped[bool] = mapped_column(server_default=text("false"))


class Question(IdMixin, AuditMixin, SoftDeleteMixin, VersionMixin, Base):
    __tablename__ = "questions"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    exam_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    paper_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    question_number: Mapped[str | None] = mapped_column(Text)
    section_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    passage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    question_type: Mapped[str] = mapped_column(Text)
    presentation_tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    origin: Mapped[str] = mapped_column(Text)
    visibility_scope: Mapped[str] = mapped_column(Text)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    publication_status: Mapped[str] = mapped_column(Text, server_default=text("'DRAFT'"))
    verification_status: Mapped[str] = mapped_column(Text, server_default=text("'UNVERIFIED'"))
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    published_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    difficulty: Mapped[str | None] = mapped_column(Text)
    marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    negative_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    is_bonus: Mapped[bool] = mapped_column(server_default=text("false"))
    published_at: Mapped[datetime | None] = mapped_column()
    published_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_demo: Mapped[bool] = mapped_column(server_default=text("false"))


class QuestionVersion(IdMixin, Base):
    __tablename__ = "question_versions"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    question_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    version_no: Mapped[int] = mapped_column()
    original_language: Mapped[str] = mapped_column(Text)
    stem_markdown: Mapped[str] = mapped_column(Text)
    original_format_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    answer_spec: Mapped[dict[str, Any]] = mapped_column(JSONB)
    answer_spec_schema_version: Mapped[int] = mapped_column(SmallInteger)
    content_hash: Mapped[bytes] = mapped_column(LargeBinary)
    change_reason: Mapped[str | None] = mapped_column(Text)
    is_locked: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class QuestionOption(IdMixin, Base):
    __tablename__ = "question_options"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    question_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    label: Mapped[str] = mapped_column(Text)
    side: Mapped[str | None] = mapped_column(Text)
    body_markdown: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column()


class QuestionAnswer(IdMixin, AuditMixin, Base):
    __tablename__ = "question_answers"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    question_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    key_kind: Mapped[str] = mapped_column(Text)
    answer_value: Mapped[dict[str, Any]] = mapped_column(JSONB)
    schema_version: Mapped[int] = mapped_column(SmallInteger)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_authoritative: Mapped[bool] = mapped_column()


class QuestionLanguage(IdMixin, Base):
    __tablename__ = "question_languages"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    question_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    language: Mapped[str] = mapped_column(Text)
    stem_markdown: Mapped[str] = mapped_column(Text)
    options_markdown: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    is_original: Mapped[bool] = mapped_column()
    translation_origin: Mapped[str] = mapped_column(Text)


class QuestionAsset(IdMixin, AuditMixin, Base):
    __tablename__ = "question_assets"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    question_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    passage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(Text)
    object_key: Mapped[str | None] = mapped_column(Text)
    content_type: Mapped[str | None] = mapped_column(Text)
    table_html: Mapped[str | None] = mapped_column(Text)
    alt_text_en: Mapped[str] = mapped_column(Text)
    alt_text_hi: Mapped[str | None] = mapped_column(Text)
    width_px: Mapped[int | None] = mapped_column()
    height_px: Mapped[int | None] = mapped_column()
    perceptual_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))


class QuestionTopic(Base):
    __tablename__ = "question_topics"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    question_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    node_type: Mapped[str] = mapped_column(Text, primary_key=True)
    node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    weight: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    status: Mapped[str] = mapped_column(Text)
    classification_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    approved_at: Mapped[datetime | None] = mapped_column()


class QuestionSourceLink(Base):
    __tablename__ = "question_source_links"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    question_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    contribution: Mapped[str] = mapped_column(Text, primary_key=True)
    page_reference: Mapped[str | None] = mapped_column(Text)
