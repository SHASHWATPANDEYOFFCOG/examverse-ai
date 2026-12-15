"""Catalogue reads. Every function takes the session it should use: public routes pass the public (app_public_ro)
session, admin routes the read-write one. Soft-deleted rows are filtered here as well as by row-level security.

Other modules use these functions, never the catalogue tables (backend rules: module boundaries).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import Select, and_, case, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.catalogue.models import Exam, ExamCategory, ExamCoverage, ExamPattern, ExamSection, QuestionPaper
from examverse_api.core.errors import Problem
from examverse_api.questions.marking import MarkingRule, MarkingScheme
from examverse_api.questions.types import QuestionType

ExamSort = Literal["name", "-support_level"]
support_rank = case((Exam.support_level == "FULL", 3), (Exam.support_level == "PARTIAL", 2), else_=1)


def like_pattern(text: str) -> str:
    """ILIKE pattern for user text, with LIKE wildcards escaped (backslash is the default escape character)."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@dataclass(frozen=True)
class ExamRow:
    exam: Exam
    category: ExamCategory


async def list_exams(
    db: AsyncSession,
    *,
    category: str | None,
    support_level: str | None,
    q: str | None,
    sort: ExamSort,
    limit: int,
    after: dict[str, object] | None,
) -> list[ExamRow]:
    stmt: Select[Exam, ExamCategory] = (
        select(Exam, ExamCategory)
        .join(ExamCategory, ExamCategory.id == Exam.category_id)
        .where(Exam.deleted_at.is_(None), ExamCategory.deleted_at.is_(None))
    )
    if category:
        stmt = stmt.where(ExamCategory.slug == category)
    if support_level:
        stmt = stmt.where(Exam.support_level == support_level)
    if q:
        pattern = like_pattern(q)
        stmt = stmt.where(
            or_(
                Exam.name_en.ilike(pattern),
                Exam.short_name.ilike(pattern),
                Exam.name_hi.ilike(pattern),
                Exam.slug.ilike(pattern),
            )
        )
    try:
        if sort == "name":
            stmt = stmt.order_by(Exam.name_en, Exam.id)
            if after is not None:
                stmt = stmt.where(tuple_(Exam.name_en, Exam.id) > (str(after["n"]), uuid.UUID(str(after["id"]))))
        else:
            stmt = stmt.order_by(support_rank.desc(), Exam.name_en, Exam.id)
            if after is not None:
                rank, name, last = int(str(after["r"])), str(after["n"]), uuid.UUID(str(after["id"]))
                stmt = stmt.where(
                    or_(
                        support_rank < rank,
                        and_(support_rank == rank, tuple_(Exam.name_en, Exam.id) > (name, last)),
                    )
                )
    except (KeyError, ValueError):
        raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.") from None
    rows = (await db.execute(stmt.limit(limit + 1))).all()
    return [ExamRow(exam=e, category=c) for e, c in rows]


def exam_cursor(row: ExamRow, sort: ExamSort) -> dict[str, object]:
    position: dict[str, object] = {"n": row.exam.name_en, "id": str(row.exam.id)}
    if sort == "-support_level":
        position["r"] = {"FULL": 3, "PARTIAL": 2}.get(row.exam.support_level, 1)
    return position


async def exam_by_slug(db: AsyncSession, slug: str) -> ExamRow | None:
    row = (
        await db.execute(
            select(Exam, ExamCategory)
            .join(ExamCategory, ExamCategory.id == Exam.category_id)
            .where(Exam.slug == slug, Exam.deleted_at.is_(None))
        )
    ).first()
    return ExamRow(exam=row[0], category=row[1]) if row else None


async def require_exam(db: AsyncSession, slug: str) -> ExamRow:
    row = await exam_by_slug(db, slug)
    if row is None:
        raise Problem(404, "not_found", "No such exam.")
    return row


@dataclass(frozen=True)
class ExamRef:
    id: uuid.UUID
    is_demo: bool


async def exam_ref(db: AsyncSession, exam_id: uuid.UUID) -> ExamRef:
    """A live exam by id for other modules' staff writes; 404 when missing or deleted."""
    exam = await db.get(Exam, exam_id)
    if exam is None or exam.deleted_at is not None:
        raise Problem(404, "not_found", "No such exam.")
    return ExamRef(exam.id, exam.is_demo)


async def exam_ids_for_slugs(db: AsyncSession, slugs: list[str]) -> dict[str, uuid.UUID]:
    rows = await db.execute(select(Exam.slug, Exam.id).where(Exam.slug.in_(slugs), Exam.deleted_at.is_(None)))
    return dict(rows.all())


async def exam_slugs(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = await db.execute(select(Exam.id, Exam.slug).where(Exam.id.in_(ids)))
    return dict(rows.all())


async def patterns(db: AsyncSession, exam_id: uuid.UUID) -> list[tuple[ExamPattern, list[ExamSection]]]:
    found = (
        (
            await db.execute(
                select(ExamPattern).where(ExamPattern.exam_id == exam_id).order_by(ExamPattern.valid_from_year.desc())
            )
        )
        .scalars()
        .all()
    )
    if not found:
        return []
    sections = (
        (
            await db.execute(
                select(ExamSection)
                .where(ExamSection.pattern_id.in_([p.id for p in found]))
                .order_by(ExamSection.sort_order, ExamSection.code)
            )
        )
        .scalars()
        .all()
    )
    by_pattern: dict[uuid.UUID, list[ExamSection]] = {p.id: [] for p in found}
    for s in sections:
        by_pattern[s.pattern_id].append(s)
    return [(p, by_pattern[p.id]) for p in found]


@dataclass(frozen=True)
class PaperRow:
    paper: QuestionPaper
    coverage: ExamCoverage | None


async def papers(
    db: AsyncSession, exam_id: uuid.UUID, *, limit: int, after: dict[str, object] | None
) -> list[PaperRow]:
    """Papers newest first, each with its whole-paper coverage row (subject_id IS NULL) when one has been computed."""
    stmt = (
        select(QuestionPaper, ExamCoverage)
        .outerjoin(ExamCoverage, and_(ExamCoverage.paper_id == QuestionPaper.id, ExamCoverage.subject_id.is_(None)))
        .where(QuestionPaper.exam_id == exam_id, QuestionPaper.deleted_at.is_(None))
        .order_by(QuestionPaper.year.desc(), QuestionPaper.paper_code, QuestionPaper.id)
    )
    if after is not None:
        try:
            year, code, last = int(str(after["y"])), str(after["c"]), uuid.UUID(str(after["id"]))
        except (KeyError, ValueError):
            raise Problem(400, "invalid_cursor", "The page cursor is invalid. Start from the first page.") from None
        stmt = stmt.where(
            or_(
                QuestionPaper.year < year,
                and_(QuestionPaper.year == year, tuple_(QuestionPaper.paper_code, QuestionPaper.id) > (code, last)),
            )
        )
    rows = (await db.execute(stmt.limit(limit + 1))).all()
    return [PaperRow(paper=p, coverage=c) for p, c in rows]


def paper_cursor(row: PaperRow) -> dict[str, object]:
    return {"y": row.paper.year, "c": row.paper.paper_code, "id": str(row.paper.id)}


async def coverage_summary(db: AsyncSession, exam_id: uuid.UUID) -> dict[str, object]:
    """Counts of papers by coverage status, from computed rows only. Papers with no computed row are reported as
    such, never guessed."""
    total = (
        await db.execute(
            select(func.count())
            .select_from(QuestionPaper)
            .where(QuestionPaper.exam_id == exam_id, QuestionPaper.deleted_at.is_(None))
        )
    ).scalar_one()
    rows = await db.execute(
        select(ExamCoverage.status, func.count(), func.max(ExamCoverage.last_recomputed_at))
        .join(QuestionPaper, QuestionPaper.id == ExamCoverage.paper_id)
        .where(ExamCoverage.exam_id == exam_id, ExamCoverage.subject_id.is_(None), QuestionPaper.deleted_at.is_(None))
        .group_by(ExamCoverage.status)
    )
    by_status: dict[str, int] = {}
    last_updated = None
    for status, count, updated in rows.all():
        by_status[status] = count
        last_updated = max(last_updated, updated) if last_updated and updated else (updated or last_updated)
    return {
        "papers": total,
        "papers_not_computed": total - sum(by_status.values()),
        "by_status": by_status,
        "last_updated": last_updated,
    }


@dataclass(frozen=True)
class PaperInfo:
    id: uuid.UUID
    exam_id: uuid.UUID
    year: int
    paper_code: str
    shift: str | None
    session: str | None
    set_label: str | None
    is_demo: bool


async def paper_info(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, PaperInfo]:
    if not ids:
        return {}
    rows = (
        await db.execute(select(QuestionPaper).where(QuestionPaper.id.in_(ids), QuestionPaper.deleted_at.is_(None)))
    ).scalars()
    return {
        p.id: PaperInfo(p.id, p.exam_id, p.year, p.paper_code, p.shift, p.session, p.set_label, p.is_demo) for p in rows
    }


async def paper_ids_in_years(
    db: AsyncSession, exam_ids: list[uuid.UUID] | None, year_gte: int | None, year_lte: int | None
) -> list[uuid.UUID]:
    stmt = select(QuestionPaper.id).where(QuestionPaper.deleted_at.is_(None))
    if exam_ids is not None:
        stmt = stmt.where(QuestionPaper.exam_id.in_(exam_ids))
    if year_gte is not None:
        stmt = stmt.where(QuestionPaper.year >= year_gte)
    if year_lte is not None:
        stmt = stmt.where(QuestionPaper.year <= year_lte)
    return list((await db.execute(stmt.limit(5000))).scalars())


async def marking_rule(
    db: AsyncSession, paper_id: uuid.UUID | None, section_id: uuid.UUID | None, question_type: QuestionType
) -> MarkingRule | None:
    """The official rule for a question from its paper's pattern. None when the paper has no recorded pattern:
    the caller then shows no marks rather than inventing a scheme."""
    if paper_id is None:
        return None
    pattern = (
        await db.execute(
            select(ExamPattern)
            .join(QuestionPaper, QuestionPaper.pattern_id == ExamPattern.id)
            .where(QuestionPaper.id == paper_id)
        )
    ).scalar_one_or_none()
    if pattern is None:
        return None
    section_code = None
    if section_id is not None:
        section_code = (
            await db.execute(select(ExamSection.code).where(ExamSection.id == section_id))
        ).scalar_one_or_none()
    scheme = MarkingScheme.model_validate(pattern.official_marking_scheme)
    return scheme.rule_for(question_type, section_code)
