"""SQLAlchemy models. One module per bounded area would be the next step; the
tables are grouped here by the module that owns them (see docs/architecture.md §4)."""

from __future__ import annotations

import enum
import os
import time
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def uuid7() -> uuid.UUID:
    """Time-ordered UUID (RFC 9562 version 7) so inserts stay index-friendly."""
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76
    value |= ((rand >> 62) & 0xFFF) << 64
    value |= 0b10 << 62
    value |= rand & ((1 << 62) - 1)
    return uuid.UUID(int=value)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {dict[str, Any]: JSONB, list[Any]: JSONB}


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def pg_enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


# ---------------------------------------------------------------- identity


class Role(enum.StrEnum):
    STUDENT = "STUDENT"
    REVIEWER = "REVIEWER"
    ADMIN = "ADMIN"


class UserStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    PENDING_GUARDIAN_CONSENT = "PENDING_GUARDIAN_CONSENT"
    DISABLED = "DISABLED"
    ERASED = "ERASED"


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    date_of_birth: Mapped[date] = mapped_column(Date)
    role: Mapped[Role] = mapped_column(pg_enum(Role, "role"), default=Role.STUDENT)
    status: Mapped[UserStatus] = mapped_column(pg_enum(UserStatus, "user_status"), default=UserStatus.ACTIVE)
    created_at: Mapped[datetime] = created()


class RefreshSession(Base):
    """One row per refresh token. Tokens rotate on every use; presenting a
    rotated token again revokes the whole family (reuse detection)."""

    __tablename__ = "refresh_sessions"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()


class ConsentStatus(enum.StrEnum):
    PENDING = "PENDING"
    GRANTED = "GRANTED"
    DECLINED = "DECLINED"


class GuardianConsent(Base):
    __tablename__ = "guardian_consents"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    guardian_name: Mapped[str] = mapped_column(String(120))
    guardian_email: Mapped[str] = mapped_column(String(254))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[ConsentStatus] = mapped_column(
        pg_enum(ConsentStatus, "consent_status"), default=ConsentStatus.PENDING
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()


class ConsentRecord(Base):
    """Notice-and-consent ledger (DPDP Act 2023): what was agreed, when, to which notice version."""

    __tablename__ = "consent_records"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(60))
    notice_version: Mapped[str] = mapped_column(String(20))
    granted_by: Mapped[str] = mapped_column(String(20))  # "self" or "guardian"
    granted_at: Mapped[datetime] = created()
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OutboxEmail(Base):
    """Transactional e-mail, written in the same transaction as the change that
    caused it and delivered by the worker."""

    __tablename__ = "outbox_emails"
    id: Mapped[uuid.UUID] = pk()
    to_address: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    """Append-only: a trigger rejects UPDATE and DELETE (migration 0001)."""

    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = pk()
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict[str, Any]] = mapped_column(default=dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------------------------------------------------------------- catalogue and syllabus


class Exam(Base):
    __tablename__ = "exams"
    id: Mapped[uuid.UUID] = pk()
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(60))
    conducting_body: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    # Official marking scheme, kept apart from any mock's own settings.
    marking: Mapped[dict[str, Any]] = mapped_column(default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    subjects: Mapped[list[Subject]] = relationship(back_populates="exam", order_by="Subject.position")


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[uuid.UUID] = pk()
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer, default=0)
    exam: Mapped[Exam] = relationship(back_populates="subjects")
    chapters: Mapped[list[Chapter]] = relationship(back_populates="subject", order_by="Chapter.position")
    __table_args__ = (UniqueConstraint("exam_id", "name"),)


class Chapter(Base):
    __tablename__ = "chapters"
    id: Mapped[uuid.UUID] = pk()
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer, default=0)
    # Terms that indicate this chapter; used by the rule-based classifier.
    keywords: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list)
    subject: Mapped[Subject] = relationship(back_populates="chapters")
    __table_args__ = (UniqueConstraint("subject_id", "name"),)


class CoverageStatus(enum.StrEnum):
    NOT_AVAILABLE = "NOT_AVAILABLE"
    NOT_YET_IMPORTED = "NOT_YET_IMPORTED"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"
    UNDER_REVIEW = "UNDER_REVIEW"
    PARTIALLY_AVAILABLE = "PARTIALLY_AVAILABLE"
    VERIFIED = "VERIFIED"


class Paper(Base):
    __tablename__ = "papers"
    id: Mapped[uuid.UUID] = pk()
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    year: Mapped[int] = mapped_column(Integer)
    session: Mapped[str] = mapped_column(String(60), default="")
    title: Mapped[str] = mapped_column(String(160))
    expected_questions: Mapped[int] = mapped_column(Integer)
    coverage: Mapped[CoverageStatus] = mapped_column(
        pg_enum(CoverageStatus, "coverage_status"), default=CoverageStatus.NOT_YET_IMPORTED
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (UniqueConstraint("exam_id", "year", "session"),)


# ---------------------------------------------------------------- sources and rights


class RightsStatus(enum.StrEnum):
    PUBLIC_DOMAIN_VERIFIED = "PUBLIC_DOMAIN_VERIFIED"
    OPEN_LICENSE_VERIFIED = "OPEN_LICENSE_VERIFIED"
    OFFICIAL_PERMISSION_VERIFIED = "OFFICIAL_PERMISSION_VERIFIED"
    COMMERCIAL_LICENSE_VERIFIED = "COMMERCIAL_LICENSE_VERIFIED"
    ORIGINAL_CONTENT = "ORIGINAL_CONTENT"
    PERSONAL_PRIVATE_USE = "PERSONAL_PRIVATE_USE"
    PRIVATE_PROCESSING_ONLY = "PRIVATE_PROCESSING_ONLY"
    RIGHTS_UNKNOWN = "RIGHTS_UNKNOWN"
    RIGHTS_REJECTED = "RIGHTS_REJECTED"
    TAKEDOWN_PENDING = "TAKEDOWN_PENDING"
    REMOVED = "REMOVED"


PUBLISHABLE_RIGHTS = frozenset(
    {
        RightsStatus.PUBLIC_DOMAIN_VERIFIED,
        RightsStatus.OPEN_LICENSE_VERIFIED,
        RightsStatus.OFFICIAL_PERMISSION_VERIFIED,
        RightsStatus.COMMERCIAL_LICENSE_VERIFIED,
        RightsStatus.ORIGINAL_CONTENT,
    }
)


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    owner: Mapped[str] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(String(500))
    licence: Mapped[str | None] = mapped_column(String(200))
    rights_status: Mapped[RightsStatus] = mapped_column(
        pg_enum(RightsStatus, "rights_status"), default=RightsStatus.RIGHTS_UNKNOWN
    )
    evidence: Mapped[str | None] = mapped_column(Text)
    attribution: Mapped[str | None] = mapped_column(String(300))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ComplaintStatus(enum.StrEnum):
    RECEIVED = "RECEIVED"
    UPHELD = "UPHELD"
    DISMISSED = "DISMISSED"


class CopyrightComplaint(Base):
    __tablename__ = "copyright_complaints"
    id: Mapped[uuid.UUID] = pk()
    complainant_name: Mapped[str] = mapped_column(String(120))
    complainant_email: Mapped[str] = mapped_column(String(254))
    content_url: Mapped[str] = mapped_column(String(500))
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("questions.id", ondelete="SET NULL"))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[ComplaintStatus] = mapped_column(
        pg_enum(ComplaintStatus, "complaint_status"), default=ComplaintStatus.RECEIVED
    )
    respond_by: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- question bank


class QuestionType(enum.StrEnum):
    MCQ = "MCQ"  # one correct option
    MSQ = "MSQ"  # one or more correct options
    NAT = "NAT"  # numerical answer, exact or within a range


class Origin(enum.StrEnum):
    OFFICIAL_PYQ = "OFFICIAL_PYQ"
    LICENSED = "LICENSED"
    EXPERT = "EXPERT"
    AI_GENERATED = "AI_GENERATED"
    PRIVATE_UPLOAD = "PRIVATE_UPLOAD"


class QuestionStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    IN_REVIEW = "IN_REVIEW"
    PUBLISHED = "PUBLISHED"
    REJECTED = "REJECTED"
    REMOVED = "REMOVED"


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[uuid.UUID] = pk()
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"))
    paper_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("papers.id", ondelete="SET NULL"))
    number: Mapped[int | None] = mapped_column(Integer)
    qtype: Mapped[QuestionType] = mapped_column(pg_enum(QuestionType, "question_type"))
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[list[Any]] = mapped_column(default=list)  # [{"key": "A", "text": "..."}]
    answer_spec: Mapped[dict[str, Any]] = mapped_column()  # validated by schemas.AnswerSpec
    marks: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(1))
    negative_marks: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0))
    difficulty: Mapped[str | None] = mapped_column(String(10))
    origin: Mapped[Origin] = mapped_column(pg_enum(Origin, "origin"))
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    status: Mapped[QuestionStatus] = mapped_column(
        pg_enum(QuestionStatus, "question_status"), default=QuestionStatus.DRAFT
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    norm_hash: Mapped[str] = mapped_column(String(64))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    paper: Mapped[Paper | None] = relationship()
    source: Mapped[Source | None] = relationship()
    topics: Mapped[list[QuestionChapter]] = relationship(cascade="all, delete-orphan")
    solutions: Mapped[list[Solution]] = relationship(cascade="all, delete-orphan", order_by="Solution.created_at")

    __table_args__ = (
        Index("questions_public", "exam_id", "status"),
        Index("questions_hash", "exam_id", "norm_hash"),
        Index("questions_owner", "owner_id"),
        CheckConstraint("origin <> 'PRIVATE_UPLOAD' OR owner_id IS NOT NULL", name="private_has_owner"),
        CheckConstraint("origin <> 'PRIVATE_UPLOAD' OR status <> 'PUBLISHED'", name="private_never_published"),
    )


class QuestionChapter(Base):
    """A question can map to several chapters with weights."""

    __tablename__ = "question_chapters"
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True)
    chapter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chapters.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    weight: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=Decimal(1))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    chapter: Mapped[Chapter] = relationship()


class Classification(Base):
    """History of every classification attempt, by any method."""

    __tablename__ = "classifications"
    id: Mapped[uuid.UUID] = pk()
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"))
    suggestion: Mapped[str | None] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(30))  # rules, neighbours, llm, reviewer
    provider: Mapped[str | None] = mapped_column(String(30))
    model: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    input_hash: Mapped[str] = mapped_column(String(64))
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    rationale: Mapped[str | None] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(String(20), default="PROPOSED")  # PROPOSED, ACCEPTED, REJECTED
    created_at: Mapped[datetime] = created()
    chapter: Mapped[Chapter | None] = relationship()


class SolutionOrigin(enum.StrEnum):
    OFFICIAL = "OFFICIAL"
    LICENSED = "LICENSED"
    EXPERT_VERIFIED = "EXPERT_VERIFIED"
    AI_GENERATED = "AI_GENERATED"


class Solution(Base):
    __tablename__ = "solutions"
    id: Mapped[uuid.UUID] = pk()
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    origin: Mapped[SolutionOrigin] = mapped_column(pg_enum(SolutionOrigin, "solution_origin"))
    body: Mapped[str] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(30))
    model: Mapped[str | None] = mapped_column(String(80))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()


class SimilarityCategory(enum.StrEnum):
    EXACT = "EXACT"
    NEAR = "NEAR"
    CONCEPT = "CONCEPT"
    RELATED = "RELATED"
    NO_MATCH = "NO_MATCH"


class LinkStatus(enum.StrEnum):
    PROPOSED = "PROPOSED"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"


class Similarity(Base):
    """A repetition link between two bank questions. a_id is always the older question."""

    __tablename__ = "similarities"
    id: Mapped[uuid.UUID] = pk()
    a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    score: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    category: Mapped[SimilarityCategory] = mapped_column(pg_enum(SimilarityCategory, "similarity_category"))
    method: Mapped[str] = mapped_column(String(40))
    status: Mapped[LinkStatus] = mapped_column(pg_enum(LinkStatus, "link_status"), default=LinkStatus.PROPOSED)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("a_id", "b_id"), CheckConstraint("a_id <> b_id"))


class Bookmark(Base):
    __tablename__ = "bookmarks"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- private documents


class DocumentStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    DONE = "DONE"
    FAILED = "FAILED"


class Document(Base):
    """A student's private upload (processing mode A). Never public, never shared,
    never used to seed the bank."""

    __tablename__ = "documents"
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[DocumentStatus] = mapped_column(
        pg_enum(DocumentStatus, "document_status"), default=DocumentStatus.QUEUED
    )
    error: Mapped[str | None] = mapped_column(Text)
    pages: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column()
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("owner_id", "sha256"),)


class ExtractedQuestion(Base):
    __tablename__ = "extracted_questions"
    id: Mapped[uuid.UUID] = pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    page: Mapped[int] = mapped_column(Integer)
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[list[Any]] = mapped_column(default=list)
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("questions.id", ondelete="SET NULL"))
    match_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("questions.id", ondelete="SET NULL"))
    match_category: Mapped[SimilarityCategory] = mapped_column(
        pg_enum(SimilarityCategory, "similarity_category"), default=SimilarityCategory.NO_MATCH
    )
    match_score: Mapped[Decimal] = mapped_column(Numeric(4, 3), default=Decimal(0))
    shared_chapters: Mapped[list[Any]] = mapped_column(default=list)
    match: Mapped[Question | None] = relationship(foreign_keys=[match_id])


# ---------------------------------------------------------------- background jobs


class Job(Base):
    """Postgres-backed work queue. Workers claim rows with FOR UPDATE SKIP LOCKED."""

    __tablename__ = "jobs"
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(12), default="READY")  # READY, RUNNING, DONE, DEAD
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    dedupe_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    created_at: Mapped[datetime] = created()
    __table_args__ = (Index("jobs_ready", "status", "run_after"),)


class AIUsage(Base):
    __tablename__ = "ai_usage"
    id: Mapped[uuid.UUID] = pk()
    task: Mapped[str] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(80))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class AICache(Base):
    __tablename__ = "ai_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    response: Mapped[dict[str, Any]] = mapped_column()
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- mocks and attempts


class Mock(Base):
    __tablename__ = "mocks"
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(160))
    duration_seconds: Mapped[int] = mapped_column(Integer)
    negative_marking: Mapped[bool] = mapped_column(Boolean, default=True)
    is_private: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = created()
    questions: Mapped[list[MockQuestion]] = relationship(order_by="MockQuestion.position", cascade="all, delete-orphan")


class MockQuestion(Base):
    __tablename__ = "mock_questions"
    mock_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mocks.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    question: Mapped[Question] = relationship()


class AttemptStatus(enum.StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"


class Attempt(Base):
    __tablename__ = "attempts"
    id: Mapped[uuid.UUID] = pk()
    mock_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mocks.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[AttemptStatus] = mapped_column(
        pg_enum(AttemptStatus, "attempt_status"), default=AttemptStatus.IN_PROGRESS
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auto_submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=0)
    device_token_hash: Mapped[str] = mapped_column(String(64))
    score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    max_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    mock: Mapped[Mock] = relationship()
    __table_args__ = (
        Index(
            "one_live_attempt_per_mock", "mock_id", "user_id", unique=True, postgresql_where="status = 'IN_PROGRESS'"
        ),
    )


class Response(Base):
    __tablename__ = "responses"
    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True)
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    marked: Mapped[bool] = mapped_column(Boolean, default=False)
    visited: Mapped[bool] = mapped_column(Boolean, default=True)
    time_spent_ms: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    route: Mapped[str] = mapped_column(String(80))
    status_code: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict[str, Any]] = mapped_column()
    created_at: Mapped[datetime] = created()
