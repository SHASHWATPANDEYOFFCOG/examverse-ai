"""Staff routes for the rights register. Content staff record sources (always RIGHTS_UNKNOWN on creation); rights
decisions go through POST /admin/sources/{id}/status, where every move to a publicly displayable status needs ADMIN
or SUPER_ADMIN and evidence. Contact details and evidence keys appear only here, never on public routes."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from examverse_api.core.deps import SessionDep
from examverse_api.core.envelope import Envelope, Page, PagedEnvelope, ok
from examverse_api.core.errors import Problem
from examverse_api.core.pagination import Cursor, Limit, cursor_id, decode_cursor, encode_cursor
from examverse_api.core.writes import apply, bump, check_version, flush_or_conflict, snapshot
from examverse_api.identity.deps import Principal, require_user
from examverse_api.identity.models import RoleCode
from examverse_api.identity.schemas import Email
from examverse_api.platform import audit, idempotency
from examverse_api.rights import service_admin as rights
from examverse_api.rights.models import QuestionSource, RightsStatus

router = APIRouter(tags=["admin-rights"])
CONTENT_ROLES = [RoleCode.CONTENT_MANAGER, RoleCode.ADMIN, RoleCode.SUPER_ADMIN]
ADMIN_ROLES = frozenset({RoleCode.ADMIN, RoleCode.SUPER_ADMIN})
ContentStaff = Annotated[Principal, Depends(require_user(roles=CONTENT_ROLES))]
Text300 = Annotated[str, Field(min_length=1, max_length=300)]
Url = Annotated[str, Field(pattern=r"^https?://", max_length=1000)]
Key = Annotated[str, Field(pattern=r"^[a-z0-9/._-]{1,300}$")]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Created(BaseModel):
    id: uuid.UUID
    version: int


class SourceIn(_In):
    source_kind: Literal[
        "EXAM_AUTHORITY", "PUBLISHER_BOOK", "OPEN_LICENSED", "PUBLIC_DOMAIN", "EXAMVERSE_ORIGINAL", "OTHER"
    ]
    name: Text300
    content_owner: Text300 | None = None
    author: Text300 | None = None
    publisher: Text300 | None = None
    owner_contact_name: Text300 | None = None
    owner_contact_email: Email | None = None
    owner_contact_address: Annotated[str, Field(max_length=1000)] | None = None
    official_url: Url | None = None
    isbn: Annotated[str, Field(pattern=r"^[0-9X-]{10,17}$")] | None = None
    publication_date: date | None = None
    copyright_status: Annotated[str, Field(max_length=200)] | None = None
    attribution_text: Annotated[str, Field(max_length=1000)] | None = None
    site_policy_text: Annotated[str, Field(max_length=20000)] | None = None
    site_policy_url: Url | None = None
    site_policy_captured_at: datetime | None = None


class SourcePatch(SourceIn):
    version: int


SOURCE_FIELDS = tuple(SourceIn.model_fields)
DECISION_FIELDS = (
    "rights_status",
    "permission_document_key",
    "licence_name",
    "licence_url",
    "licence_version",
    "legal_signoff_ref",
    "allows_public_display",
    "allows_commercial_use",
    "allows_redistribution",
    "allows_ai_processing",
    "allows_derivatives",
    "geographic_scope",
    "rights_expires_at",
    "approved_by",
    "approved_at",
)


class SourceOut(SourceIn):
    id: uuid.UUID
    version: int
    is_demo: bool
    rights_status: str
    permission_document_key: str | None
    licence_name: str | None
    licence_url: str | None
    licence_version: str | None
    legal_signoff_ref: str | None
    allows_public_display: bool
    allows_commercial_use: bool
    allows_redistribution: bool
    allows_ai_processing: bool
    allows_derivatives: bool
    geographic_scope: list[str]
    rights_expires_at: datetime | None
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    updated_at: datetime


def _out(s: QuestionSource) -> SourceOut:
    return SourceOut.model_validate(
        {f: getattr(s, f) for f in (*SOURCE_FIELDS, *DECISION_FIELDS, "id", "version", "is_demo", "updated_at")}
    )


async def _source(db: SessionDep, source_id: uuid.UUID) -> QuestionSource:
    source = await db.get(QuestionSource, source_id)
    if source is None or source.deleted_at is not None or source.source_kind == "STUDENT_UPLOAD":
        raise Problem(404, "not_found", "No such source.")
    return source


@router.post("/admin/sources", status_code=201, response_model=Envelope[Created])
async def create_source(data: SourceIn, request: Request, principal: ContentStaff, db: SessionDep) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    source = QuestionSource(
        **data.model_dump(), rights_status=RightsStatus.RIGHTS_UNKNOWN, created_by=principal.user_id
    )
    db.add(source)
    await flush_or_conflict(db, "The source could not be saved.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="rights.source_create",
        entity_type="question_source",
        entity_id=source.id,
        after=snapshot(source, (*SOURCE_FIELDS, "rights_status")),
    )
    out = ok(Created(id=source.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.patch("/admin/sources/{source_id}", response_model=Envelope[Created])
async def update_source(source_id: uuid.UUID, data: SourcePatch, principal: ContentStaff, db: SessionDep) -> Any:
    """Descriptive fields only. Status, evidence and permissions change only through the status route."""
    source = await _source(db, source_id)
    check_version(source, data.version)
    before = snapshot(source, SOURCE_FIELDS)
    changed = apply(source, data.model_dump(exclude={"version"}))
    if changed:
        bump(source)
        await flush_or_conflict(db, "The source could not be saved.")
        await audit.record(
            db,
            actor=principal.actor(),
            action="rights.source_update",
            entity_type="question_source",
            entity_id=source.id,
            before={k: before[k] for k in changed},
            after=changed,
        )
    await db.commit()
    return ok(Created(id=source.id, version=source.version))


class GrantIn(_In):
    allows_public_display: bool
    allows_commercial_use: bool = False
    allows_redistribution: bool = False
    allows_ai_processing: bool = False
    allows_derivatives: bool = False
    geographic_scope: list[Annotated[str, Field(pattern=r"^[A-Z]{2}$")]] = Field(min_length=1, max_length=50)
    rights_expires_at: datetime | None = None


class StatusIn(_In):
    version: int
    to: RightsStatus
    reason: Annotated[str, Field(min_length=3, max_length=1000)]
    permission_document_key: Key | None = None
    licence_name: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    licence_url: Url | None = None
    licence_version: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    legal_signoff_ref: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    grant: GrantIn | None = None


@router.post("/admin/sources/{source_id}/status", response_model=Envelope[Created])
async def change_status(source_id: uuid.UUID, data: StatusIn, principal: ContentStaff, db: SessionDep) -> Any:
    source = await _source(db, source_id)
    check_version(source, data.version)
    before = snapshot(source, DECISION_FIELDS)
    rights.transition(
        source,
        data.to,
        actor_id=principal.user_id,
        is_admin=bool(ADMIN_ROLES & set(principal.roles)),
        evidence=rights.Evidence(
            permission_document_key=data.permission_document_key,
            licence_name=data.licence_name,
            licence_url=data.licence_url,
            licence_version=data.licence_version,
            legal_signoff_ref=data.legal_signoff_ref,
            site_policy_url=source.site_policy_url,
        ),
        grant=rights.Grant(**data.grant.model_dump()) if data.grant else None,
    )
    bump(source)
    await flush_or_conflict(db, "The rights decision could not be saved.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="rights.source_status",
        entity_type="question_source",
        entity_id=source.id,
        before=before,
        after={**snapshot(source, DECISION_FIELDS), "reason": data.reason},
    )
    await db.commit()
    return ok(Created(id=source.id, version=source.version))


@router.get("/admin/sources/{source_id}", response_model=Envelope[SourceOut])
async def get_source(source_id: uuid.UUID, _staff: ContentStaff, db: SessionDep) -> Any:
    return ok(_out(await _source(db, source_id)))


@router.get("/admin/sources", response_model=PagedEnvelope[SourceOut])
async def list_sources(
    _staff: ContentStaff,
    db: SessionDep,
    rights_status: RightsStatus | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Any:
    """Newest first (UUIDv7 ids sort by creation time)."""
    position = decode_cursor("admin_sources", cursor)
    stmt = select(QuestionSource).where(
        QuestionSource.deleted_at.is_(None), QuestionSource.source_kind != "STUDENT_UPLOAD"
    )
    if rights_status is not None:
        stmt = stmt.where(QuestionSource.rights_status == rights_status)
    if position is not None:
        stmt = stmt.where(QuestionSource.id < cursor_id(position))
    rows = list((await db.execute(stmt.order_by(QuestionSource.id.desc()).limit(limit + 1))).scalars())
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor("admin_sources", {"id": str(rows[-1].id)}) if more else None
    return PagedEnvelope[SourceOut](data=[_out(s) for s in rows], meta=Page(next_cursor=next_cursor, has_more=more))
