"""Recompute `catalogue.exam_coverage` (whole-paper rows) for one exam from verified records only (spec E2).

Counts come from the question bank through `questions.service_admin.paper_counts`, never from estimates. A paper
whose verified count exceeds its expected count is refused (409): its expected count must be fixed first, rather
than reporting more than 100%.
"""

from __future__ import annotations

import uuid
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.catalogue.coverage import CoverageCounts, coverage_status
from examverse_api.catalogue.models import ExamCoverage, QuestionPaper
from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.questions import service_admin as questions


async def recompute(db: AsyncSession, exam_id: uuid.UUID, *, actor_id: uuid.UUID | None) -> dict[str, int]:
    papers = (
        (
            await db.execute(
                select(QuestionPaper).where(QuestionPaper.exam_id == exam_id, QuestionPaper.deleted_at.is_(None))
            )
        )
        .scalars()
        .all()
    )
    counts = await questions.paper_counts(db, [p.id for p in papers])
    existing = {
        c.paper_id: c
        for c in (
            await db.execute(
                select(ExamCoverage).where(ExamCoverage.exam_id == exam_id, ExamCoverage.subject_id.is_(None))
            )
        ).scalars()
    }
    now = utcnow()
    tally: Counter[str] = Counter()
    for paper in papers:
        c = counts.get(paper.id, questions.PaperCounts())
        try:
            status = coverage_status(
                CoverageCounts(expected=paper.expected_question_count, extracted=c.extracted, verified=c.verified)
            )
        except ValueError:
            raise Problem(
                409,
                "coverage_inconsistent",
                f"Paper {paper.year} {paper.paper_code} has more verified questions than its expected count.",
            ) from None
        row = existing.get(paper.id)
        if row is None:
            row = ExamCoverage(exam_id=exam_id, paper_id=paper.id, subject_id=None, created_by=actor_id)
            db.add(row)
        else:
            row.version += 1
        row.status = status.value
        row.questions_expected = paper.expected_question_count
        row.questions_extracted = c.extracted
        row.questions_verified = c.verified
        row.official_answers_count = c.official_answers
        row.official_solutions_count = 0  # solutions arrive in M4
        row.last_recomputed_at = now
        tally[status.value] += 1
    await db.flush()
    return dict(tally)
