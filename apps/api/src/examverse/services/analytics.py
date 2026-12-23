"""Analytics from verified records only, always with their completeness."""

import uuid
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from examverse.models import (
    Attempt,
    AttemptStatus,
    Chapter,
    CoverageStatus,
    Exam,
    LinkStatus,
    Mock,
    Paper,
    Question,
    QuestionChapter,
    Similarity,
    Subject,
)
from examverse.services.bank import publicly_visible

MIN_VERIFIED_PAPERS = 3
MIN_COMPLETENESS = 0.8


async def exam_analytics(session: AsyncSession, exam: Exam) -> dict[str, Any]:
    papers = (await session.scalars(select(Paper).where(Paper.exam_id == exam.id).order_by(Paper.year))).all()
    public = list(publicly_visible())

    rows = (
        await session.execute(
            select(
                Question.id,
                Question.qtype,
                Question.difficulty,
                Question.marks,
                Question.updated_at,
                Paper.year,
                Subject.name.label("subject"),
                Chapter.name.label("chapter"),
                Chapter.id.label("chapter_id"),
                QuestionChapter.weight,
            )
            .join(Paper, Paper.id == Question.paper_id)
            .outerjoin(QuestionChapter, (QuestionChapter.question_id == Question.id) & QuestionChapter.verified)
            .outerjoin(Chapter, Chapter.id == QuestionChapter.chapter_id)
            .outerjoin(Subject, Subject.id == Chapter.subject_id)
            .where(Question.exam_id == exam.id, *public)
        )
    ).all()

    questions: dict[uuid.UUID, Any] = {}
    chapter_count: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    chapter_years: dict[tuple[str, str], set[int]] = defaultdict(set)
    year_subject: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    classified: set[uuid.UUID] = set()
    for r in rows:
        questions[r.id] = r
        if r.chapter is not None:
            classified.add(r.id)
            chapter_count[(r.subject, r.chapter)] += r.weight
            chapter_years[(r.subject, r.chapter)].add(r.year)
            year_subject[r.year][r.subject] += r.weight

    years = sorted({q.year for q in questions.values()})
    per_year = Counter(q.year for q in questions.values())
    marks_per_year: dict[int, Decimal] = defaultdict(Decimal)
    for q in questions.values():
        marks_per_year[q.year] += q.marks

    a, b = aliased(Question), aliased(Question)
    links = (
        await session.execute(
            select(Similarity.category, func.count())
            .join(a, a.id == Similarity.a_id)
            .join(b, b.id == Similarity.b_id)
            .where(
                Similarity.status == LinkStatus.CONFIRMED,
                a.exam_id == exam.id,
                a.id.in_(list(questions)),
                b.id.in_(list(questions)),
            )
            .group_by(Similarity.category)
        )
    ).all()
    repeated_chapters = Counter[str]()
    if questions:
        linked = (
            (
                await session.execute(
                    select(Chapter.name)
                    .join(QuestionChapter, QuestionChapter.chapter_id == Chapter.id)
                    .join(
                        Similarity,
                        or_(
                            Similarity.a_id == QuestionChapter.question_id,
                            Similarity.b_id == QuestionChapter.question_id,
                        ),
                    )
                    .where(
                        Similarity.status == LinkStatus.CONFIRMED,
                        QuestionChapter.verified,
                        QuestionChapter.question_id.in_(list(questions)),
                    )
                )
            )
            .scalars()
            .all()
        )
        repeated_chapters.update(linked)

    expected = sum(p.expected_questions for p in papers if p.coverage != CoverageStatus.NOT_AVAILABLE)
    verified_papers = sum(1 for p in papers if p.coverage == CoverageStatus.VERIFIED)
    completeness = round(len(questions) / expected, 3) if expected else 0.0
    last = max((q.updated_at for q in questions.values()), default=None)
    subject_order = {
        s: i
        for i, s in enumerate(
            (
                await session.scalars(select(Subject.name).where(Subject.exam_id == exam.id).order_by(Subject.position))
            ).all()
        )
    }

    return {
        "exam": {"slug": exam.slug, "name": exam.name, "is_demo": exam.is_demo},
        "completeness": {
            "papers_total": len(papers),
            "papers_verified": verified_papers,
            "years_covered": years,
            "questions": len(questions),
            "questions_expected": expected,
            "questions_classified": len(classified),
            "completeness": completeness,
            "last_updated": last.isoformat() if last else None,
            "insufficient": verified_papers < MIN_VERIFIED_PAPERS or completeness < MIN_COMPLETENESS,
        },
        "chapters": sorted(
            [
                {
                    "subject": s,
                    "chapter": c,
                    "questions": float(n),
                    "years": sorted(chapter_years[(s, c)]),
                    "share": round(float(n) / len(classified), 3) if classified else 0.0,
                }
                for (s, c), n in chapter_count.items()
            ],
            key=lambda x: (-x["questions"], subject_order.get(x["subject"], 99), x["chapter"]),
        ),
        "year_subject": [
            {
                "year": y,
                "subjects": {s: float(n) for s, n in sorted(v.items(), key=lambda kv: subject_order.get(kv[0], 99))},
            }
            for y, v in sorted(year_subject.items())
        ],
        "per_year": [{"year": y, "questions": per_year[y], "marks": float(marks_per_year[y])} for y in years],
        "types": dict(Counter(q.qtype for q in questions.values())),
        "difficulty": dict(Counter(q.difficulty or "unrated" for q in questions.values())),
        "repetition": {c: n for c, n in links},
        "most_repeated_chapters": [{"chapter": c, "links": n} for c, n in repeated_chapters.most_common(8)],
    }


async def student_analytics(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    attempts = (
        await session.execute(
            select(Attempt, Mock.title, Exam.name)
            .join(Mock, Mock.id == Attempt.mock_id)
            .join(Exam, Exam.id == Mock.exam_id)
            .where(Attempt.user_id == user_id, Attempt.status == AttemptStatus.SUBMITTED)
            .order_by(Attempt.submitted_at)
        )
    ).all()
    chapters: dict[str, dict[str, Any]] = {}
    total_q = total_time = 0
    for att, _, _ in attempts:
        res = att.result or {}
        for row in res.get("questions", []):
            if row["status"] != "unattempted":
                total_q += 1
                total_time += row.get("time_ms", 0)
        for c in res.get("chapters", []):
            agg = chapters.setdefault(c["id"], {"name": c["name"], "attempted": 0, "correct": 0, "total": 0})
            agg["attempted"] += c["attempted"]
            agg["correct"] += c["correct"]
            agg["total"] += c["total"]
    chapter_list = [
        {**v, "id": k, "accuracy": round(v["correct"] / v["attempted"], 3) if v["attempted"] else None}
        for k, v in chapters.items()
    ]
    chapter_list.sort(key=lambda c: (c["accuracy"] is None, c["accuracy"] if c["accuracy"] is not None else 0))
    weak = [c for c in chapter_list if c["accuracy"] is not None and c["attempted"] >= 3 and c["accuracy"] < 0.5]
    strong = [c for c in chapter_list if c["accuracy"] is not None and c["attempted"] >= 3 and c["accuracy"] >= 0.8]
    return {
        "attempts": [
            {
                "attempt_id": str(att.id),
                "title": title,
                "exam": exam,
                "submitted_at": att.submitted_at.isoformat() if att.submitted_at else None,
                "score": float(att.score or 0),
                "max_score": float(att.max_score or 0),
                "accuracy": (att.result or {}).get("accuracy"),
            }
            for att, title, exam in attempts
        ],
        "chapters": chapter_list,
        "weak": weak[:6],
        "strong": strong[:6],
        "questions_attempted": total_q,
        "avg_seconds_per_question": round(total_time / total_q / 1000, 1) if total_q else None,
    }
