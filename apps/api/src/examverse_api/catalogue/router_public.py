"""Public exam catalogue: exams, exam detail, papers with coverage. Reads use the public (app_public_ro) pool."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query

from examverse_api.catalogue import service
from examverse_api.catalogue.models import Exam
from examverse_api.catalogue.schemas import (
    CategoryOut,
    CoverageOut,
    CoverageSummaryOut,
    ExamDetailOut,
    ExamOut,
    PaperOut,
    PatternOut,
    SectionOut,
)
from examverse_api.core.caching import public_cache
from examverse_api.core.deps import PublicSessionDep, public_route
from examverse_api.core.envelope import Envelope, Page, PagedEnvelope, ok
from examverse_api.core.pagination import Cursor, Limit, decode_cursor, encode_cursor
from examverse_api.core.ratelimit import rate_limit
from examverse_api.questions import service_public as questions
from examverse_api.syllabus import service as syllabus

router = APIRouter(tags=["exams"])
PUBLIC_READ = [Depends(public_route), Depends(rate_limit("public_read", 300, 60)), Depends(public_cache)]
Slug = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,80}$")]


def _exam_out(row: service.ExamRow) -> ExamOut:
    e, c = row.exam, row.category
    return ExamOut(
        id=e.id,
        slug=e.slug,
        name_en=e.name_en,
        name_hi=e.name_hi,
        short_name=e.short_name,
        conducting_body=e.conducting_body,
        official_url=e.official_url,
        support_level=e.support_level,
        languages=e.languages,
        category=CategoryOut(slug=c.slug, name_en=c.name_en, name_hi=c.name_hi),
        is_demo=e.is_demo,
    )


@router.get("/exams", response_model=PagedEnvelope[ExamOut], dependencies=PUBLIC_READ)
async def list_exams(
    db: PublicSessionDep,
    category: Annotated[str | None, Query(pattern=r"^[a-z0-9-]{1,80}$")] = None,
    support_level: Literal["CATALOGUE_ONLY", "PARTIAL", "FULL"] | None = None,
    q: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
    sort: service.ExamSort = "name",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> PagedEnvelope[ExamOut]:
    scope = f"exams|{sort}|{category}|{support_level}|{q}"
    rows = await service.list_exams(
        db,
        category=category,
        support_level=support_level,
        q=q,
        sort=sort,
        limit=limit,
        after=decode_cursor(scope, cursor),
    )
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor(scope, service.exam_cursor(rows[-1], sort)) if more and rows else None
    return PagedEnvelope[ExamOut](data=[_exam_out(r) for r in rows], meta=Page(next_cursor=next_cursor, has_more=more))


@router.get("/exams/{slug}", response_model=Envelope[ExamDetailOut], dependencies=PUBLIC_READ)
async def get_exam(slug: Slug, db: PublicSessionDep) -> Envelope[ExamDetailOut]:
    row = await service.require_exam(db, slug)
    exam: Exam = row.exam
    patterns = [
        PatternOut(
            id=p.id,
            valid_from_year=p.valid_from_year,
            valid_to_year=p.valid_to_year,
            duration_minutes=p.duration_minutes,
            total_marks=p.total_marks,
            marking_scheme=p.official_marking_scheme,
            source_reference=p.source_reference,
            sections=[
                SectionOut(
                    code=s.code,
                    name_en=s.name_en,
                    name_hi=s.name_hi,
                    question_count=s.question_count,
                    marks=s.marks,
                    time_limit_minutes=s.time_limit_minutes,
                )
                for s in sections
            ],
        )
        for p, sections in await service.patterns(db, exam.id)
    ]
    summary = await service.coverage_summary(db, exam.id)
    return ok(
        ExamDetailOut(
            **_exam_out(row).model_dump(),
            description_md=exam.description_md,
            patterns=patterns,
            active_syllabus_id=await syllabus.active_syllabus_id(db, exam.id),
            published_questions=await questions.public_count(db, exam.id),
            coverage=CoverageSummaryOut.model_validate(summary),
        )
    )


@router.get("/exams/{slug}/papers", response_model=PagedEnvelope[PaperOut], dependencies=PUBLIC_READ)
async def list_papers(
    slug: Slug, db: PublicSessionDep, limit: Limit = 50, cursor: Cursor = None
) -> PagedEnvelope[PaperOut]:
    row = await service.require_exam(db, slug)
    scope = f"papers|{row.exam.id}"
    rows = await service.papers(db, row.exam.id, limit=limit, after=decode_cursor(scope, cursor))
    more = len(rows) > limit
    rows = rows[:limit]
    out = [
        PaperOut(
            id=r.paper.id,
            year=r.paper.year,
            paper_code=r.paper.paper_code,
            shift=r.paper.shift,
            session=r.paper.session,
            set_label=r.paper.set_label,
            exam_date=r.paper.exam_date,
            language=r.paper.language,
            expected_question_count=r.paper.expected_question_count,
            official_key_status=r.paper.official_key_status,
            is_demo=r.paper.is_demo,
            coverage=CoverageOut(
                status=r.coverage.status,
                questions_expected=r.coverage.questions_expected,
                questions_extracted=r.coverage.questions_extracted,
                questions_verified=r.coverage.questions_verified,
                official_answers_count=r.coverage.official_answers_count,
                official_solutions_count=r.coverage.official_solutions_count,
                missing_notes=r.coverage.missing_notes,
                last_recomputed_at=r.coverage.last_recomputed_at,
            )
            if r.coverage
            else None,
        )
        for r in rows
    ]
    next_cursor = encode_cursor(scope, service.paper_cursor(rows[-1])) if more and rows else None
    return PagedEnvelope[PaperOut](data=out, meta=Page(next_cursor=next_cursor, has_more=more))
