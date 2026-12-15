"""Versioned syllabus taxonomies (DATABASE_DESIGN §3, migration 0003). Schema `syllabus`."""

from __future__ import annotations

import uuid

from sqlalchemy import SmallInteger, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from examverse_api.core.columns import AuditMixin, IdMixin, VersionMixin
from examverse_api.core.db import Base

SCHEMA = "syllabus"


class SyllabusVersion(IdMixin, AuditMixin, VersionMixin, Base):
    __tablename__ = "syllabus_versions"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    slug: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    effective_from_year: Mapped[int] = mapped_column(SmallInteger)
    effective_to_year: Mapped[int | None] = mapped_column(SmallInteger)
    source_reference: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'DRAFT'"))
    is_demo: Mapped[bool] = mapped_column(server_default=text("false"))


class _Node(IdMixin, AuditMixin, VersionMixin):
    code: Mapped[str] = mapped_column(Text)
    node_key: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)
    name_hi: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))


class Subject(_Node, Base):
    __tablename__ = "subjects"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    syllabus_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class Chapter(_Node, Base):
    __tablename__ = "chapters"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class Topic(_Node, Base):
    __tablename__ = "topics"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    chapter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class Subtopic(_Node, Base):
    __tablename__ = "subtopics"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    topic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class ExamSyllabusMapping(IdMixin, AuditMixin, Base):
    __tablename__ = "exam_syllabus_mappings"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    exam_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    syllabus_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    is_active: Mapped[bool] = mapped_column()


class SyllabusNodeMapping(IdMixin, AuditMixin, Base):
    __tablename__ = "syllabus_node_mappings"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    from_node_type: Mapped[str] = mapped_column(Text)
    from_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    to_node_type: Mapped[str] = mapped_column(Text)
    to_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    relation: Mapped[str] = mapped_column(Text)
