"""Staff writes for the exam catalogue: categories, exams, patterns with sections, papers, and coverage recompute.

CONTENT_MANAGER, ADMIN and SUPER_ADMIN may write (roles do not inherit, so each is listed). Every change is
versioned, audited, and creates accept an Idempotency-Key. DELETE is soft. Marking schemes are validated against the
marking schema (data only, never code).
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import delete, select

from examverse_api.catalogue import coverage_recompute
from examverse_api.catalogue.models import Exam, ExamCategory, ExamPattern, ExamSection, QuestionPaper
from examverse_api.core.deps import SessionDep
from examverse_api.core.envelope import Envelope, ok
from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.core.writes import apply, bump, check_version, flush_or_conflict, snapshot
from examverse_api.identity.deps import Principal, require_user
from examverse_api.identity.models import RoleCode
from examverse_api.platform import audit, idempotency
from examverse_api.questions.marking import MarkingScheme

router = APIRouter(tags=["admin-catalogue"])
CONTENT_ROLES = [RoleCode.CONTENT_MANAGER, RoleCode.ADMIN, RoleCode.SUPER_ADMIN]
ContentStaff = Annotated[Principal, Depends(require_user(roles=CONTENT_ROLES))]
SlugStr = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]
Name = Annotated[str, Field(min_length=1, max_length=200)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Created(BaseModel):
    id: uuid.UUID
    version: int


# --- categories ---------------------------------------------------------------------------------------------------


class CategoryIn(_In):
    slug: SlugStr
    name_en: Name
    name_hi: Name | None = None
    parent_id: uuid.UUID | None = None
    sort_order: int = 0


CATEGORY_FIELDS = ("slug", "name_en", "name_hi", "parent_id", "sort_order")


@router.post("/admin/exam-categories", status_code=201, response_model=Envelope[Created])
async def create_category(data: CategoryIn, request: Request, principal: ContentStaff, db: SessionDep) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    cat = ExamCategory(**data.model_dump(), created_by=principal.user_id)
    db.add(cat)
    await flush_or_conflict(db, "A category with this slug already exists.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="catalogue.category_create",
        entity_type="exam_category",
        entity_id=cat.id,
        after=snapshot(cat, CATEGORY_FIELDS),
    )
    out = ok(Created(id=cat.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


# --- exams --------------------------------------------------------------------------------------------------------


Language = Literal["en", "hi"]


def _english() -> list[Language]:
    return ["en"]


class ExamIn(_In):
    category_id: uuid.UUID
    slug: SlugStr
    name_en: Name
    name_hi: Name | None = None
    short_name: Annotated[str, Field(min_length=1, max_length=40)]
    conducting_body: Name
    official_url: Annotated[str, Field(pattern=r"^https://", max_length=500)] | None = None
    support_level: Literal["CATALOGUE_ONLY", "PARTIAL", "FULL"] = "CATALOGUE_ONLY"
    languages: list[Language] = Field(default_factory=_english, min_length=1)
    likely_under_18_audience: bool = False
    description_md: Annotated[str, Field(max_length=5000)] | None = None


class ExamPatch(ExamIn):
    version: int


EXAM_FIELDS = tuple(ExamIn.model_fields)


async def _exam(db: SessionDep, exam_id: uuid.UUID) -> Exam:
    exam = await db.get(Exam, exam_id)
    if exam is None or exam.deleted_at is not None:
        raise Problem(404, "not_found", "No such exam.")
    return exam


@router.post("/admin/exams", status_code=201, response_model=Envelope[Created])
async def create_exam(data: ExamIn, request: Request, principal: ContentStaff, db: SessionDep) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    exam = Exam(**data.model_dump(), created_by=principal.user_id)
    db.add(exam)
    await flush_or_conflict(db, "An exam with this slug already exists, or the category does not exist.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="catalogue.exam_create",
        entity_type="exam",
        entity_id=exam.id,
        after=snapshot(exam, EXAM_FIELDS),
    )
    out = ok(Created(id=exam.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.patch("/admin/exams/{exam_id}", response_model=Envelope[Created])
async def update_exam(exam_id: uuid.UUID, data: ExamPatch, principal: ContentStaff, db: SessionDep) -> Any:
    exam = await _exam(db, exam_id)
    check_version(exam, data.version)
    before = snapshot(exam, EXAM_FIELDS)
    changed = apply(exam, data.model_dump(exclude={"version"}))
    if changed:
        bump(exam)
        await flush_or_conflict(db, "An exam with this slug already exists.")
        await audit.record(
            db,
            actor=principal.actor(),
            action="catalogue.exam_update",
            entity_type="exam",
            entity_id=exam.id,
            before={k: before[k] for k in changed},
            after=changed,
        )
    await db.commit()
    return ok(Created(id=exam.id, version=exam.version))


class DeleteIn(_In):
    version: int
    reason: Annotated[str, Field(min_length=3, max_length=500)]


@router.post("/admin/exams/{exam_id}/delete", response_model=Envelope[Created])
async def delete_exam(exam_id: uuid.UUID, data: DeleteIn, principal: ContentStaff, db: SessionDep) -> Any:
    """Soft delete: the exam leaves public pages at once; rows stay for audit."""
    exam = await _exam(db, exam_id)
    check_version(exam, data.version)
    exam.deleted_at = utcnow()
    bump(exam)
    await audit.record(
        db,
        actor=principal.actor(),
        action="catalogue.exam_delete",
        entity_type="exam",
        entity_id=exam.id,
        after={"reason": data.reason},
    )
    await db.commit()
    return ok(Created(id=exam.id, version=exam.version))


# --- patterns -----------------------------------------------------------------------------------------------------


class SectionIn(_In):
    code: Annotated[str, Field(pattern=r"^[A-Z0-9_-]{1,20}$")]
    name_en: Name
    name_hi: Name | None = None
    sort_order: int = 0
    question_count: Annotated[int, Field(gt=0, le=1000)] | None = None
    marks: Annotated[Decimal, Field(ge=0, max_digits=7, decimal_places=2)] | None = None
    time_limit_minutes: Annotated[int, Field(gt=0, le=1000)] | None = None


class PatternIn(_In):
    exam_id: uuid.UUID
    valid_from_year: Annotated[int, Field(ge=1950, le=2100)]
    valid_to_year: Annotated[int, Field(ge=1950, le=2100)] | None = None
    duration_minutes: Annotated[int, Field(gt=0, le=1000)]
    total_marks: Annotated[Decimal, Field(gt=0, max_digits=7, decimal_places=2)]
    official_marking_scheme: dict[str, Any]
    source_reference: Annotated[str, Field(min_length=1, max_length=500)]
    sections: list[SectionIn] = Field(default_factory=list, max_length=30)

    @field_validator("official_marking_scheme")
    @classmethod
    def _scheme(cls, value: dict[str, Any]) -> dict[str, Any]:
        try:
            return MarkingScheme.model_validate(value).model_dump(mode="json", exclude_defaults=False)
        except ValidationError as exc:
            raise ValueError(f"invalid marking scheme: {exc.error_count()} problem(s)") from exc


class PatternPatch(PatternIn):
    version: int


PATTERN_FIELDS = ("valid_from_year", "valid_to_year", "duration_minutes", "total_marks", "source_reference")


async def _replace_sections(db: SessionDep, pattern_id: uuid.UUID, sections: list[SectionIn]) -> None:
    codes = [s.code for s in sections]
    if len(set(codes)) != len(codes):
        raise Problem(422, "invalid_sections", "Section codes must be unique within a pattern.")
    await db.execute(delete(ExamSection).where(ExamSection.pattern_id == pattern_id))
    db.add_all(ExamSection(pattern_id=pattern_id, **s.model_dump()) for s in sections)


@router.post("/admin/exam-patterns", status_code=201, response_model=Envelope[Created])
async def create_pattern(data: PatternIn, request: Request, principal: ContentStaff, db: SessionDep) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    await _exam(db, data.exam_id)
    pattern = ExamPattern(
        **data.model_dump(exclude={"sections"}),
        marking_scheme_schema_version=data.official_marking_scheme["schema_version"],
        created_by=principal.user_id,
    )
    db.add(pattern)
    await flush_or_conflict(db, "The years overlap another pattern of this exam.")
    await _replace_sections(db, pattern.id, data.sections)
    await flush_or_conflict(db, "The sections are not valid.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="catalogue.pattern_create",
        entity_type="exam_pattern",
        entity_id=pattern.id,
        after={**snapshot(pattern, PATTERN_FIELDS), "sections": codes_of(data.sections)},
    )
    out = ok(Created(id=pattern.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


def codes_of(sections: list[SectionIn]) -> list[str]:
    return [s.code for s in sections]


@router.patch("/admin/exam-patterns/{pattern_id}", response_model=Envelope[Created])
async def update_pattern(pattern_id: uuid.UUID, data: PatternPatch, principal: ContentStaff, db: SessionDep) -> Any:
    pattern = await db.get(ExamPattern, pattern_id)
    if pattern is None or pattern.exam_id != data.exam_id:
        raise Problem(404, "not_found", "No such pattern.")
    check_version(pattern, data.version)
    before = {**snapshot(pattern, PATTERN_FIELDS), "marking_scheme": pattern.official_marking_scheme}
    apply(pattern, data.model_dump(exclude={"version", "sections", "exam_id"}))
    pattern.marking_scheme_schema_version = data.official_marking_scheme["schema_version"]
    bump(pattern)
    await flush_or_conflict(db, "The years overlap another pattern of this exam.")
    await _replace_sections(db, pattern.id, data.sections)
    await flush_or_conflict(db, "The sections are not valid.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="catalogue.pattern_update",
        entity_type="exam_pattern",
        entity_id=pattern.id,
        before=before,
        after={
            **snapshot(pattern, PATTERN_FIELDS),
            "marking_scheme": pattern.official_marking_scheme,
            "sections": codes_of(data.sections),
        },
    )
    await db.commit()
    return ok(Created(id=pattern.id, version=pattern.version))


# --- papers -------------------------------------------------------------------------------------------------------


class PaperIn(_In):
    exam_id: uuid.UUID
    pattern_id: uuid.UUID | None = None
    year: Annotated[int, Field(ge=1950, le=2100)]
    paper_code: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,20}$")]
    shift: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    session: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    set_label: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    exam_date: date | None = None
    language: Literal["en", "hi"] = "en"
    expected_question_count: Annotated[int, Field(gt=0, le=1000)] | None = None
    expected_marks: Annotated[Decimal, Field(gt=0, max_digits=7, decimal_places=2)] | None = None
    official_paper_source_id: uuid.UUID | None = None
    official_key_status: Literal["NONE", "PROVISIONAL", "FINAL"] = "NONE"


class PaperPatch(PaperIn):
    version: int


PAPER_FIELDS = tuple(PaperIn.model_fields)


async def _check_pattern(db: SessionDep, data: PaperIn) -> None:
    if data.pattern_id is None:
        return
    pattern = await db.get(ExamPattern, data.pattern_id)
    if pattern is None or pattern.exam_id != data.exam_id:
        raise Problem(422, "invalid_pattern", "The pattern belongs to another exam.")
    if not (pattern.valid_from_year <= data.year <= (pattern.valid_to_year or 9999)):
        raise Problem(422, "invalid_pattern", "The paper's year is outside the pattern's years.")


@router.post("/admin/papers", status_code=201, response_model=Envelope[Created])
async def create_paper(data: PaperIn, request: Request, principal: ContentStaff, db: SessionDep) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    await _exam(db, data.exam_id)
    await _check_pattern(db, data)
    paper = QuestionPaper(**data.model_dump(), created_by=principal.user_id)
    db.add(paper)
    await flush_or_conflict(db, "This paper (year, code, shift, session, set) already exists.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="catalogue.paper_create",
        entity_type="question_paper",
        entity_id=paper.id,
        after=snapshot(paper, PAPER_FIELDS),
    )
    out = ok(Created(id=paper.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.patch("/admin/papers/{paper_id}", response_model=Envelope[Created])
async def update_paper(paper_id: uuid.UUID, data: PaperPatch, principal: ContentStaff, db: SessionDep) -> Any:
    paper = await db.get(QuestionPaper, paper_id)
    if paper is None or paper.deleted_at is not None or paper.exam_id != data.exam_id:
        raise Problem(404, "not_found", "No such paper.")
    check_version(paper, data.version)
    await _check_pattern(db, data)
    before = snapshot(paper, PAPER_FIELDS)
    changed = apply(paper, data.model_dump(exclude={"version"}))
    if changed:
        bump(paper)
        await flush_or_conflict(db, "This paper (year, code, shift, session, set) already exists.")
        await audit.record(
            db,
            actor=principal.actor(),
            action="catalogue.paper_update",
            entity_type="question_paper",
            entity_id=paper.id,
            before={k: before[k] for k in changed},
            after=changed,
        )
    await db.commit()
    return ok(Created(id=paper.id, version=paper.version))


# --- coverage -----------------------------------------------------------------------------------------------------


class RecomputeIn(_In):
    exam_id: uuid.UUID


class RecomputeOut(BaseModel):
    exam_id: uuid.UUID
    papers: int
    by_status: dict[str, int]


@router.post("/admin/coverage/recompute", response_model=Envelope[RecomputeOut])
async def recompute_coverage(data: RecomputeIn, principal: ContentStaff, db: SessionDep) -> Any:
    """Recount every paper of the exam from the question bank (verified records only). A few aggregate queries per
    exam, so it runs in the request; it moves to a worker if an exam ever has thousands of papers."""
    await _exam(db, data.exam_id)
    result = await coverage_recompute.recompute(db, data.exam_id, actor_id=principal.user_id)
    await audit.record(
        db,
        actor=principal.actor(),
        action="catalogue.coverage_recompute",
        entity_type="exam",
        entity_id=data.exam_id,
        after={"by_status": result},
    )
    await db.commit()
    return ok(RecomputeOut(exam_id=data.exam_id, papers=sum(result.values()), by_status=result))


@router.get("/admin/exams/{exam_id}/papers", response_model=Envelope[list[dict[str, Any]]])
async def admin_papers(exam_id: uuid.UUID, _staff: ContentStaff, db: SessionDep) -> Any:
    """Every paper of an exam for staff screens, including ids and versions needed for edits (max 500)."""
    await _exam(db, exam_id)
    rows = (
        await db.execute(
            select(QuestionPaper)
            .where(QuestionPaper.exam_id == exam_id, QuestionPaper.deleted_at.is_(None))
            .order_by(QuestionPaper.year.desc(), QuestionPaper.paper_code)
            .limit(500)
        )
    ).scalars()
    return ok([{**snapshot(p, PAPER_FIELDS), "id": str(p.id), "version": p.version} for p in rows])
