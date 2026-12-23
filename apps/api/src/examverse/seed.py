"""Load the demo dataset: python -m examverse.seed

Creates three demo accounts, a demo GATE CSE syllabus with four demo papers of
original practice questions, and runs every question through the same
analysis pipeline as real content. A reviewer decision is then recorded for
all but two questions, which stay in the review queue to show that workflow."""

import argparse
import asyncio
import logging
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse import audit, db
from examverse.models import (
    Chapter,
    Classification,
    CoverageStatus,
    Exam,
    LinkStatus,
    Origin,
    Paper,
    Question,
    QuestionStatus,
    RightsStatus,
    Role,
    Similarity,
    Solution,
    SolutionOrigin,
    Source,
    Subject,
    User,
)
from examverse.security import hash_password
from examverse.seed_data import OTHER_EXAMS, QUESTIONS, SYLLABUS
from examverse.services import bank, text

log = logging.getLogger("examverse.seed")

DEMO_PASSWORD = "examverse-demo"  # noqa: S105 - published demo credential, local data only
DEMO_USERS = [
    ("admin@examverse.dev", "Asha Admin", Role.ADMIN),
    ("reviewer@examverse.dev", "Ravi Reviewer", Role.REVIEWER),
    ("student@examverse.dev", "Sana Student", Role.STUDENT),
]


async def seed(session: AsyncSession) -> bool:
    if await session.scalar(select(Exam).where(Exam.slug == "gate-cse")):
        return False
    users = {}
    for email, name, role in DEMO_USERS:
        u = User(
            email=email,
            password_hash=hash_password(DEMO_PASSWORD),
            full_name=name,
            date_of_birth=date(2000, 1, 1),
            role=role,
        )
        session.add(u)
        users[role] = u

    gate = Exam(
        slug="gate-cse",
        name="GATE Computer Science",
        category="Engineering postgraduate",
        conducting_body="Indian Institute of Science and the IITs (organising institute changes each year)",
        description="Graduate Aptitude Test in Engineering, Computer Science and Information Technology paper.",
        duration_minutes=180,
        is_demo=True,
        marking={
            "MCQ": "1 or 2 marks; a wrong answer loses one third of the question's marks",
            "MSQ": "1 or 2 marks; all correct options and no wrong ones; no negative marks",
            "NAT": "1 or 2 marks; answer within the published range; no negative marks",
        },
    )
    session.add(gate)
    await session.flush()
    chapters: dict[str, Chapter] = {}
    for si, (subject, chs) in enumerate(SYLLABUS):
        s = Subject(exam_id=gate.id, name=subject, position=si)
        session.add(s)
        await session.flush()
        for ci, (name, keywords) in enumerate(chs):
            c = Chapter(subject_id=s.id, name=name, position=ci, keywords=keywords)
            session.add(c)
            chapters[name] = c
    for e in OTHER_EXAMS:
        exam = Exam(
            slug=e["slug"],
            name=e["name"],
            category=e["category"],
            conducting_body=e["conducting_body"],
            description=e["description"],
            duration_minutes=e["duration_minutes"],
            marking={},
        )
        session.add(exam)
        await session.flush()
        for i, name in enumerate(e["subjects"]):
            session.add(Subject(exam_id=exam.id, name=name, position=i))

    source = Source(
        name="ExamVerse demo set",
        owner="ExamVerse AI",
        licence="MIT (original questions written for this project)",
        rights_status=RightsStatus.ORIGINAL_CONTENT,
        is_demo=True,
        attribution="Original practice questions written for the ExamVerse AI demo",
        evidence="Written by the project authors; no third-party text.",
    )
    session.add(source)
    papers: dict[int, Paper] = {}
    for year in sorted({q["year"] for q in QUESTIONS}):
        n = sum(1 for q in QUESTIONS if q["year"] == year)
        p = Paper(
            exam_id=gate.id, year=year, session="Demo", title=f"Demo paper {year}", expected_questions=n, is_demo=True
        )
        session.add(p)
        papers[year] = p
    await session.flush()

    reviewer = users[Role.REVIEWER]
    created: list[tuple[Question, dict[str, object]]] = []
    for data in QUESTIONS:
        q = Question(
            exam_id=gate.id,
            paper_id=papers[data["year"]].id,
            number=data["number"],
            qtype=data["qtype"],
            stem=data["stem"],
            options=data["options"],
            answer_spec=data["answer_spec"],
            marks=Decimal(data["marks"]),
            negative_marks=Decimal(str(data["negative"])),
            difficulty=data["difficulty"],
            origin=Origin.EXPERT,
            source_id=source.id,
            status=QuestionStatus.IN_REVIEW,
            is_demo=True,
            norm_hash=text.content_hash(data["stem"], data["options"]),
        )
        q.solutions.append(Solution(origin=SolutionOrigin.EXPERT_VERIFIED, body=data["solution"], verified=True))
        session.add(q)
        await session.flush()
        # Same pipeline as real intake: proposals and repetition links.
        await bank.analyse(session, q.id)
        if not data["review"]:
            q = (await session.execute(bank.with_relations(select(Question)).where(Question.id == q.id))).scalar_one()
            target = chapters[str(data["chapter"])]
            await bank.set_chapters(session, q, [target.id])
            q.status = QuestionStatus.PUBLISHED
            for cl in (await session.scalars(select(Classification).where(Classification.question_id == q.id))).all():
                cl.decision = "ACCEPTED" if cl.chapter_id == target.id else "REJECTED"
            await session.flush()
        created.append((q, data))

    # Reviewer decisions on links between published questions.
    published = {q.id for q, d in created if not d["review"]}
    links = (await session.scalars(select(Similarity))).all()
    for link in links:
        if link.a_id in published and link.b_id in published:
            link.status, link.reviewed_by = LinkStatus.CONFIRMED, reviewer.id
    for p in papers.values():
        await session.flush()
        await bank.recompute_coverage(session, p)
    assert all(p.coverage in (CoverageStatus.VERIFIED, CoverageStatus.PARTIALLY_AVAILABLE) for p in papers.values())
    audit.record(session, None, "seed.loaded", "exam", gate.id, questions=len(QUESTIONS))
    await session.commit()
    return True


async def main_async() -> None:
    async with db.sessions()() as session:
        loaded = await seed(session)
    await db.dispose()
    if loaded:
        print(
            f"Loaded the demo dataset. Sign in with any of {', '.join(e for e, _, _ in DEMO_USERS)} "
            f"and the password '{DEMO_PASSWORD}'."
        )
    else:
        print("Demo dataset already present.")


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
