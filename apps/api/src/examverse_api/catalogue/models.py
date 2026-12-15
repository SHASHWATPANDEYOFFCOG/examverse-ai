"""Exam catalogue tables (DATABASE_DESIGN §3, migration 0003). Schema `catalogue`."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Numeric, SmallInteger, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from examverse_api.core.columns import AuditMixin, IdMixin, SoftDeleteMixin, VersionMixin
from examverse_api.core.db import Base

SCHEMA = "catalogue"


class ExamCategory(IdMixin, AuditMixin, SoftDeleteMixin, VersionMixin, Base):
    __tablename__ = "exam_categories"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    slug: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)
    name_hi: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))
    is_demo: Mapped[bool] = mapped_column(server_default=text("false"))


class Exam(IdMixin, AuditMixin, SoftDeleteMixin, VersionMixin, Base):
    __tablename__ = "exams"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    slug: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)
    name_hi: Mapped[str | None] = mapped_column(Text)
    short_name: Mapped[str] = mapped_column(Text)
    conducting_body: Mapped[str] = mapped_column(Text)
    official_url: Mapped[str | None] = mapped_column(Text)
    support_level: Mapped[str] = mapped_column(Text, server_default=text("'CATALOGUE_ONLY'"))
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{en}'"))
    likely_under_18_audience: Mapped[bool] = mapped_column(server_default=text("false"))
    description_md: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(server_default=text("false"))


class ExamPattern(IdMixin, AuditMixin, VersionMixin, Base):
    __tablename__ = "exam_patterns"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    exam_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    valid_from_year: Mapped[int] = mapped_column(SmallInteger)
    valid_to_year: Mapped[int | None] = mapped_column(SmallInteger)
    duration_minutes: Mapped[int] = mapped_column(SmallInteger)
    total_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    official_marking_scheme: Mapped[dict[str, Any]] = mapped_column(JSONB)
    marking_scheme_schema_version: Mapped[int] = mapped_column(SmallInteger)
    source_reference: Mapped[str] = mapped_column(Text)


class ExamSection(IdMixin, Base):
    __tablename__ = "exam_sections"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    pattern_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    code: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)
    name_hi: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))
    question_count: Mapped[int | None] = mapped_column(SmallInteger)
    marks: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    time_limit_minutes: Mapped[int | None] = mapped_column(SmallInteger)


class QuestionPaper(IdMixin, AuditMixin, SoftDeleteMixin, VersionMixin, Base):
    __tablename__ = "question_papers"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    exam_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    pattern_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    year: Mapped[int] = mapped_column(SmallInteger)
    paper_code: Mapped[str] = mapped_column(Text)
    shift: Mapped[str | None] = mapped_column(Text)
    session: Mapped[str | None] = mapped_column(Text)
    set_label: Mapped[str | None] = mapped_column(Text)
    exam_date: Mapped[date | None] = mapped_column()
    language: Mapped[str] = mapped_column(Text, server_default=text("'en'"))
    expected_question_count: Mapped[int | None] = mapped_column(SmallInteger)
    expected_marks: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    official_paper_source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    official_key_status: Mapped[str] = mapped_column(Text, server_default=text("'NONE'"))
    is_demo: Mapped[bool] = mapped_column(server_default=text("false"))


class ExamCoverage(IdMixin, AuditMixin, VersionMixin, Base):
    __tablename__ = "exam_coverage"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    exam_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    paper_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    subject_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(Text)
    questions_expected: Mapped[int | None] = mapped_column(SmallInteger)
    questions_extracted: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    questions_verified: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    official_answers_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    official_solutions_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    missing_notes: Mapped[str | None] = mapped_column(Text)
    last_recomputed_at: Mapped[datetime] = mapped_column()
