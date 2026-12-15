"""Public syllabus tree. Draft syllabi are not served."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from examverse_api.core.caching import public_cache
from examverse_api.core.deps import PublicSessionDep, public_route
from examverse_api.core.envelope import Envelope, ok
from examverse_api.core.ratelimit import rate_limit
from examverse_api.syllabus import service

router = APIRouter(tags=["syllabus"])


class NodeOut(BaseModel):
    id: uuid.UUID
    type: str
    code: str
    name_en: str
    name_hi: str | None
    children: list[NodeOut]


class SyllabusOut(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    effective_from_year: int
    effective_to_year: int | None
    source_reference: str
    status: str
    is_demo: bool
    updated_at: datetime
    subjects: list[NodeOut]


def _node(n: service.Node) -> NodeOut:
    return NodeOut(
        id=n.id, type=n.type, code=n.code, name_en=n.name_en, name_hi=n.name_hi, children=[_node(c) for c in n.children]
    )


@router.get(
    "/syllabi/{syllabus_id}",
    response_model=Envelope[SyllabusOut],
    dependencies=[Depends(public_route), Depends(rate_limit("public_read", 300, 60)), Depends(public_cache)],
)
async def get_syllabus(syllabus_id: uuid.UUID, db: PublicSessionDep) -> Envelope[SyllabusOut]:
    t = await service.tree(db, syllabus_id)
    v = t.version
    return ok(
        SyllabusOut(
            id=v.id,
            slug=v.slug,
            title=v.title,
            effective_from_year=v.effective_from_year,
            effective_to_year=v.effective_to_year,
            source_reference=v.source_reference,
            status=v.status,
            is_demo=v.is_demo,
            updated_at=v.updated_at,
            subjects=[_node(n) for n in t.subjects],
        )
    )
