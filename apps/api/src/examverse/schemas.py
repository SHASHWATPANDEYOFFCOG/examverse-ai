"""Request and response models."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

# ---------------------------------------------------------------- answer specs


class MCQSpec(BaseModel):
    type: Literal["MCQ"]
    correct: str = Field(min_length=1, max_length=1)


class MSQSpec(BaseModel):
    type: Literal["MSQ"]
    correct: list[str] = Field(min_length=1)


class NATSpec(BaseModel):
    type: Literal["NAT"]
    min: Decimal
    max: Decimal

    @model_validator(mode="after")
    def ordered(self) -> "NATSpec":
        if self.min > self.max:
            raise ValueError("min must not exceed max")
        return self


AnswerSpec = Annotated[MCQSpec | MSQSpec | NATSpec, Field(discriminator="type")]


class Option(BaseModel):
    key: str = Field(pattern=r"^[A-H]$")
    text: str = Field(min_length=1, max_length=2000)


# ---------------------------------------------------------------- auth


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    date_of_birth: date
    accept_notice: bool
    guardian_name: str | None = Field(default=None, max_length=120)
    guardian_email: EmailStr | None = None

    @field_validator("date_of_birth")
    @classmethod
    def plausible(cls, v: date) -> date:
        today = date.today()
        if v >= today or v.year < today.year - 100:
            raise ValueError("enter a valid date of birth")
        return v


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    status: str


class TokenOut(BaseModel):
    access_token: str
    user: UserOut


class RegisterOut(BaseModel):
    status: str
    message: str
    access_token: str | None = None
    user: UserOut | None = None


class GuardianDecision(BaseModel):
    approve: bool


# ---------------------------------------------------------------- catalogue


class ChapterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    chapters: list[ChapterOut]


class PaperOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    year: int
    session: str
    title: str
    expected_questions: int
    coverage: str
    is_demo: bool
    published_questions: int = 0


class ExamSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    slug: str
    name: str
    category: str
    conducting_body: str
    description: str
    duration_minutes: int
    is_demo: bool
    published_questions: int = 0
    papers: int = 0


class ExamDetail(ExamSummary):
    marking: dict[str, Any]
    subjects: list[SubjectOut]
    paper_list: list[PaperOut]


# ---------------------------------------------------------------- questions


class SolutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    origin: str
    body: str
    provider: str | None
    model: str | None
    verified: bool


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    owner: str
    url: str | None
    licence: str | None
    rights_status: str
    attribution: str | None
    expires_at: datetime | None
    is_demo: bool


class QuestionCard(BaseModel):
    """What anyone may see before answering: no key, no solutions."""

    id: uuid.UUID
    exam_slug: str
    qtype: str
    stem: str
    options: list[Option]
    marks: Decimal
    negative_marks: Decimal
    difficulty: str | None
    origin: str
    status: str
    year: int | None
    paper_title: str | None
    number: int | None
    chapters: list[str]
    subject: str | None
    source: str | None
    attribution: str | None
    is_demo: bool
    repeats: int = 0
    bookmarked: bool = False


class SimilarOut(BaseModel):
    id: uuid.UUID
    category: str
    score: Decimal
    year: int | None
    paper_title: str | None
    stem: str


class QuestionDetail(QuestionCard):
    answer_spec: dict[str, Any] | None = None
    solutions: list[SolutionOut] = []
    similar: list[SimilarOut] = []


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None
    total: int


class CheckAnswer(BaseModel):
    answer: dict[str, Any]


class CheckResult(BaseModel):
    correct: bool
    answer_spec: dict[str, Any]
    solutions: list[SolutionOut]


class QuestionIn(BaseModel):
    exam_id: uuid.UUID
    paper_id: uuid.UUID | None = None
    number: int | None = Field(default=None, ge=1, le=500)
    qtype: Literal["MCQ", "MSQ", "NAT"]
    stem: str = Field(min_length=10, max_length=8000)
    options: list[Option] = []
    answer_spec: AnswerSpec
    marks: Decimal = Field(default=Decimal(1), gt=0, le=10)
    negative_marks: Decimal = Field(default=Decimal(0), ge=0, le=10)
    difficulty: Literal["easy", "medium", "hard"] | None = None
    origin: Literal["OFFICIAL_PYQ", "LICENSED", "EXPERT"]
    source_id: uuid.UUID
    solution: str | None = Field(default=None, max_length=8000)

    @model_validator(mode="after")
    def consistent(self) -> "QuestionIn":
        if self.answer_spec.type != self.qtype:
            raise ValueError("answer_spec type must match qtype")
        keys = [o.key for o in self.options]
        if len(set(keys)) != len(keys):
            raise ValueError("option keys must be unique")
        if self.qtype == "NAT":
            if self.options:
                raise ValueError("numerical questions have no options")
        else:
            if len(self.options) < 2:
                raise ValueError("choice questions need at least two options")
            correct = (
                [self.answer_spec.correct]
                if isinstance(self.answer_spec, MCQSpec)
                else (self.answer_spec.correct if isinstance(self.answer_spec, MSQSpec) else [])
            )
            if not set(correct) <= set(keys):
                raise ValueError("every correct key must be one of the options")
        return self


# ---------------------------------------------------------------- review


class ClassificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    chapter_id: uuid.UUID | None
    chapter_name: str | None = None
    suggestion: str | None
    method: str
    provider: str | None
    model: str | None
    confidence: Decimal
    rationale: str | None
    decision: str
    created_at: datetime


class ReviewItem(BaseModel):
    question: QuestionDetail
    version: int
    syllabus: list[SubjectOut]
    classifications: list[ClassificationOut]
    links: list[SimilarOut]
    priority: str


class Approve(BaseModel):
    chapter_ids: list[uuid.UUID] = Field(min_length=1, max_length=3)
    version: int


class Reject(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    version: int


class LinkOut(BaseModel):
    id: uuid.UUID
    category: str
    score: Decimal
    method: str
    status: str
    a: SimilarOut
    b: SimilarOut


class LinkDecision(BaseModel):
    status: Literal["CONFIRMED", "REJECTED"]
    category: Literal["EXACT", "NEAR", "CONCEPT"] | None = None


class SourceIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    owner: str = Field(min_length=2, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    licence: str | None = Field(default=None, max_length=200)
    rights_status: str
    evidence: str | None = Field(default=None, max_length=5000)
    attribution: str | None = Field(default=None, max_length=300)
    expires_at: datetime | None = None


class SourceAdminOut(SourceOut):
    evidence: str | None
    questions: int = 0


class ComplaintIn(BaseModel):
    complainant_name: str = Field(min_length=2, max_length=120)
    complainant_email: EmailStr
    content_url: str = Field(min_length=5, max_length=500)
    description: str = Field(min_length=20, max_length=5000)
    good_faith: bool


class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    complainant_name: str
    complainant_email: str
    content_url: str
    question_id: uuid.UUID | None
    description: str
    status: str
    respond_by: datetime
    resolution: str | None
    created_at: datetime


class ComplaintDecision(BaseModel):
    uphold: bool
    resolution: str = Field(min_length=3, max_length=2000)


# ---------------------------------------------------------------- documents


class ExtractedOut(BaseModel):
    id: uuid.UUID
    number: int
    page: int
    stem: str
    options: list[Option]
    has_key: bool
    match_category: str
    match_score: Decimal
    match: SimilarOut | None
    shared_chapters: list[str]


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    size_bytes: int
    status: str
    error: str | None
    pages: int | None
    created_at: datetime
    exam_slug: str
    counts: dict[str, int] = {}
    questions: list[ExtractedOut] | None = None


# ---------------------------------------------------------------- mocks and attempts


class MockIn(BaseModel):
    exam_id: uuid.UUID
    title: str | None = Field(default=None, max_length=160)
    paper_id: uuid.UUID | None = None
    chapter_ids: list[uuid.UUID] = Field(default=[], max_length=50)
    year_from: int | None = None
    year_to: int | None = None
    qtypes: list[Literal["MCQ", "MSQ", "NAT"]] = []
    repeats_only: bool = False
    count: int = Field(default=20, ge=1, le=100)
    duration_minutes: int = Field(default=30, ge=1, le=300)
    negative_marking: bool = True


class DocumentMockIn(BaseModel):
    document_id: uuid.UUID
    include: list[Literal["EXACT", "NEAR", "CONCEPT", "UNMATCHED"]] = Field(min_length=1)
    duration_minutes: int = Field(default=30, ge=1, le=300)
    negative_marking: bool = True


class MockOut(BaseModel):
    id: uuid.UUID
    title: str
    exam_slug: str
    exam_name: str
    duration_seconds: int
    question_count: int
    negative_marking: bool
    created_at: datetime
    config: dict[str, Any]
    live_attempt_id: uuid.UUID | None = None
    attempts: int = 0


class AttemptQuestion(BaseModel):
    position: int
    id: uuid.UUID
    qtype: str
    stem: str
    options: list[Option]
    marks: Decimal
    negative_marks: Decimal
    subject: str | None
    origin: str
    is_demo: bool


class ResponseState(BaseModel):
    question_id: uuid.UUID
    answer: dict[str, Any] | None
    marked: bool
    visited: bool
    time_spent_ms: int


class AttemptState(BaseModel):
    id: uuid.UUID
    mock_id: uuid.UUID
    title: str
    status: str
    started_at: datetime
    deadline: datetime
    server_now: datetime
    version: int
    negative_marking: bool
    questions: list[AttemptQuestion]
    responses: list[ResponseState]
    device_token: str | None = None
    write_access: bool


class SaveResponse(BaseModel):
    answer: dict[str, Any] | None = None
    marked: bool = False
    time_spent_ms: int = Field(default=0, ge=0, le=24 * 3600 * 1000)
    base_version: int
    client_saved_at: datetime | None = None


class SaveAck(BaseModel):
    version: int
    saved_at: datetime


class QuestionResult(BaseModel):
    position: int
    question: QuestionDetail
    answer: dict[str, Any] | None
    status: str
    marks: Decimal
    time_spent_ms: int


class GroupStat(BaseModel):
    name: str
    attempted: int
    correct: int
    total: int
    accuracy: float | None


class ResultOut(BaseModel):
    attempt_id: uuid.UUID
    mock_id: uuid.UUID
    title: str
    submitted_at: datetime
    auto_submitted: bool
    score: Decimal
    max_score: Decimal
    correct: int
    incorrect: int
    unattempted: int
    negative: Decimal
    accuracy: float | None
    time_spent_ms: int
    subjects: list[GroupStat]
    chapters: list[GroupStat]
    questions: list[QuestionResult]
    revise: list[str]
