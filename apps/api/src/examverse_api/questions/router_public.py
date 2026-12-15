"""Public question bank and practice check. Every read uses the public (app_public_ro) pool."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from examverse_api.core.caching import public_cache
from examverse_api.core.deps import PublicSessionDep, public_route
from examverse_api.core.envelope import Envelope, Page, PagedEnvelope, ok
from examverse_api.core.pagination import Cursor, Limit, decode_cursor, encode_cursor
from examverse_api.core.ratelimit import rate_limit
from examverse_api.identity.deps import Principal, require_user
from examverse_api.questions import service_public as service
from examverse_api.questions.schemas import CheckIn, CheckOut, PublicQuestion
from examverse_api.questions.types import QuestionType

router = APIRouter(tags=["questions"])
PUBLIC_READ = [Depends(public_route), Depends(rate_limit("public_read", 300, 60)), Depends(public_cache)]
# Any signed-in user may practise: reviewers answer questions the way students do. Anonymous visitors may not,
# because a check reveals the key and is rate-limited per user.
SignedIn = Annotated[Principal, Depends(require_user())]
# PRIVATE_UPLOAD is never in the bank (CHECK constraint), so it is not a public filter value.
PublicOrigin = Literal["OFFICIAL_PYQ", "LICENSED", "EXPERT_VERIFIED", "AI_GENERATED"]


@router.get("/questions", response_model=PagedEnvelope[PublicQuestion], dependencies=PUBLIC_READ)
async def list_questions(
    db: PublicSessionDep,
    exam: Annotated[str | None, Query(pattern=r"^[a-z0-9-]{1,80}$")] = None,
    paper_id: uuid.UUID | None = None,
    question_type: QuestionType | None = None,
    origin: PublicOrigin | None = None,
    difficulty: Literal["EASY", "MEDIUM", "HARD"] | None = None,
    year_gte: Annotated[int | None, Query(ge=1950, le=2100)] = None,
    year_lte: Annotated[int | None, Query(ge=1950, le=2100)] = None,
    subject_id: uuid.UUID | None = None,
    chapter_id: uuid.UUID | None = None,
    topic_id: uuid.UUID | None = None,
    sort: Literal["-published_at", "number"] = "-published_at",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> PagedEnvelope[PublicQuestion]:
    filters = service.Filters(
        exam=exam,
        paper_id=paper_id,
        question_type=question_type.value if question_type else None,
        origin=origin,
        difficulty=difficulty,
        year_gte=year_gte,
        year_lte=year_lte,
        subject_id=subject_id,
        chapter_id=chapter_id,
        topic_id=topic_id,
    )
    scope = f"questions|{sort}|{filters}"
    items, position = await service.list_public(db, filters, sort=sort, limit=limit, after=decode_cursor(scope, cursor))
    next_cursor = encode_cursor(scope, position) if position else None
    return PagedEnvelope[PublicQuestion](data=items, meta=Page(next_cursor=next_cursor, has_more=position is not None))


@router.get("/questions/{question_id}", response_model=Envelope[PublicQuestion], dependencies=PUBLIC_READ)
async def get_question(question_id: uuid.UUID, db: PublicSessionDep) -> Envelope[PublicQuestion]:
    return ok(await service.get_public(db, question_id))


@router.post("/questions/{question_id}/check", response_model=Envelope[CheckOut])
async def check_answer(
    question_id: uuid.UUID, body: CheckIn, _user: SignedIn, db: PublicSessionDep
) -> Envelope[CheckOut]:
    """Practice mode: score an answer against the authoritative key and reveal it. Not used during live attempts."""
    return ok(await service.check(db, question_id, body.response))
