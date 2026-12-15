"""Staff routes for syllabus versions (spec E3). A version is built while DRAFT, then made ACTIVE (frozen: its nodes
no longer change, because question tags and analytics point at them) and later RETIRED. Changes to a syllabus are a
new version plus node mappings, never edits to an active tree. An exam uses one ACTIVE version at a time.

Node names come from the official syllabus document named in `source_reference`; nothing here generates topics.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update

from examverse_api.catalogue import service as catalogue
from examverse_api.core.deps import SessionDep
from examverse_api.core.envelope import Envelope, ok
from examverse_api.core.errors import Problem
from examverse_api.core.writes import apply, bump, check_version, flush_or_conflict, snapshot
from examverse_api.identity.deps import Principal, require_user
from examverse_api.identity.models import RoleCode
from examverse_api.platform import audit, idempotency
from examverse_api.syllabus import service
from examverse_api.syllabus.models import (
    Chapter,
    ExamSyllabusMapping,
    Subject,
    Subtopic,
    SyllabusNodeMapping,
    SyllabusVersion,
    Topic,
)

router = APIRouter(tags=["admin-syllabus"])
CONTENT_ROLES = [RoleCode.CONTENT_MANAGER, RoleCode.ADMIN, RoleCode.SUPER_ADMIN]
ContentStaff = Annotated[Principal, Depends(require_user(roles=CONTENT_ROLES))]
Code = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=60)]
Name = Annotated[str, Field(min_length=1, max_length=200)]
Year = Annotated[int, Field(ge=1950, le=2100)]

AnyNode = Subject | Chapter | Topic | Subtopic
NODE_MODELS: dict[str, type[AnyNode]] = {
    "SUBJECT": Subject,
    "CHAPTER": Chapter,
    "TOPIC": Topic,
    "SUBTOPIC": Subtopic,
}
PARENT: dict[str, tuple[service.NodeType, str] | None] = {
    "SUBJECT": None,
    "CHAPTER": ("SUBJECT", "subject_id"),
    "TOPIC": ("CHAPTER", "chapter_id"),
    "SUBTOPIC": ("TOPIC", "topic_id"),
}


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Created(BaseModel):
    id: uuid.UUID
    version: int


class VersionIn(_In):
    slug: Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]
    title: Name
    effective_from_year: Year
    effective_to_year: Year | None = None
    source_reference: Annotated[str, Field(min_length=1, max_length=500)]


class VersionPatch(_In):
    version: int
    title: Name
    effective_from_year: Year
    effective_to_year: Year | None = None
    source_reference: Annotated[str, Field(min_length=1, max_length=500)]


VERSION_FIELDS = ("slug", "title", "effective_from_year", "effective_to_year", "source_reference", "status")


async def _version(db: SessionDep, syllabus_id: uuid.UUID, *, draft: bool = False) -> SyllabusVersion:
    version = await db.get(SyllabusVersion, syllabus_id)
    if version is None:
        raise Problem(404, "not_found", "No such syllabus.")
    if draft and version.status != "DRAFT":
        raise Problem(409, "syllabus_frozen", "An active or retired syllabus cannot change. Create a new version.")
    return version


async def _get_node(db: SessionDep, node_type: str, node_id: uuid.UUID) -> AnyNode | None:
    node: AnyNode | None = await db.get(NODE_MODELS[node_type], node_id)
    return node


def _years(start: int, end: int | None) -> None:
    if end is not None and end < start:
        raise Problem(422, "invalid_years", "The end year is before the start year.")


@router.post("/admin/syllabi", status_code=201, response_model=Envelope[Created])
async def create_version(data: VersionIn, request: Request, principal: ContentStaff, db: SessionDep) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    _years(data.effective_from_year, data.effective_to_year)
    version = SyllabusVersion(**data.model_dump(), status="DRAFT", created_by=principal.user_id)
    db.add(version)
    await flush_or_conflict(db, "A syllabus with this slug already exists.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="syllabus.version_create",
        entity_type="syllabus_version",
        entity_id=version.id,
        after=snapshot(version, VERSION_FIELDS),
    )
    out = ok(Created(id=version.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.patch("/admin/syllabi/{syllabus_id}", response_model=Envelope[Created])
async def update_version(syllabus_id: uuid.UUID, data: VersionPatch, principal: ContentStaff, db: SessionDep) -> Any:
    version = await _version(db, syllabus_id, draft=True)
    check_version(version, data.version)
    _years(data.effective_from_year, data.effective_to_year)
    before = snapshot(version, VERSION_FIELDS)
    changed = apply(version, data.model_dump(exclude={"version"}))
    if changed:
        bump(version)
        await flush_or_conflict(db, "The syllabus could not be saved.")
        await audit.record(
            db,
            actor=principal.actor(),
            action="syllabus.version_update",
            entity_type="syllabus_version",
            entity_id=version.id,
            before={k: before[k] for k in changed},
            after=changed,
        )
    await db.commit()
    return ok(Created(id=version.id, version=version.version))


class StatusIn(_In):
    version: int
    to: Literal["ACTIVE", "RETIRED"]


@router.post("/admin/syllabi/{syllabus_id}/status", response_model=Envelope[Created])
async def change_status(syllabus_id: uuid.UUID, data: StatusIn, principal: ContentStaff, db: SessionDep) -> Any:
    version = await _version(db, syllabus_id)
    check_version(version, data.version)
    allowed = {"DRAFT": "ACTIVE", "ACTIVE": "RETIRED"}
    if allowed.get(version.status) != data.to:
        raise Problem(409, "invalid_transition", f"A {version.status} syllabus cannot become {data.to}.")
    if data.to == "ACTIVE":
        subjects = (
            await db.execute(select(func.count()).where(Subject.syllabus_version_id == version.id))
        ).scalar_one()
        if not subjects:
            raise Problem(409, "syllabus_empty", "Add the subjects before activating the syllabus.")
    else:
        in_use = (
            await db.execute(
                select(func.count()).where(
                    ExamSyllabusMapping.syllabus_version_id == version.id, ExamSyllabusMapping.is_active.is_(True)
                )
            )
        ).scalar_one()
        if in_use:
            raise Problem(409, "syllabus_in_use", "An exam still uses this syllabus. Switch the exam first.")
    before = version.status
    version.status = data.to
    bump(version)
    await audit.record(
        db,
        actor=principal.actor(),
        action="syllabus.version_status",
        entity_type="syllabus_version",
        entity_id=version.id,
        before={"status": before},
        after={"status": data.to},
    )
    await db.commit()
    return ok(Created(id=version.id, version=version.version))


class NodeIn(_In):
    node_type: Literal["SUBJECT", "CHAPTER", "TOPIC", "SUBTOPIC"]
    parent_id: uuid.UUID | None = None
    code: Code
    name_en: Name
    name_hi: Name | None = None
    sort_order: int = 0


class NodePatch(_In):
    version: int
    name_en: Name
    name_hi: Name | None = None
    sort_order: int = 0


@router.post("/admin/syllabi/{syllabus_id}/nodes", status_code=201, response_model=Envelope[Created])
async def create_node(
    syllabus_id: uuid.UUID, data: NodeIn, request: Request, principal: ContentStaff, db: SessionDep
) -> Any:
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    version = await _version(db, syllabus_id, draft=True)
    parent = PARENT[data.node_type]
    fields: dict[str, Any] = {"code": data.code, "name_en": data.name_en, "name_hi": data.name_hi}
    if parent is None:
        if data.parent_id is not None:
            raise Problem(422, "invalid_parent", "A subject has no parent.")
        fields["syllabus_version_id"] = version.id
        node_key = data.code
    else:
        parent_type, parent_field = parent
        parent_row = await _get_node(db, parent_type, data.parent_id) if data.parent_id else None
        if (
            parent_row is None
            or data.parent_id is None
            or not await service.node_in_version(db, parent_type, data.parent_id, version.id)
        ):
            raise Problem(
                422, "invalid_parent", f"A {data.node_type.lower()} needs a {parent_type.lower()} of this syllabus."
            )
        fields[parent_field] = data.parent_id
        node_key = f"{parent_row.node_key}/{data.code}"
    node = NODE_MODELS[data.node_type](
        **fields, node_key=node_key, sort_order=data.sort_order, created_by=principal.user_id
    )
    db.add(node)
    await flush_or_conflict(db, "A sibling already uses this code.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="syllabus.node_create",
        entity_type=f"syllabus_{data.node_type.lower()}",
        entity_id=node.id,
        after={"syllabus_version_id": str(version.id), "node_key": node_key, "name_en": data.name_en},
    )
    out = ok(Created(id=node.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out


@router.patch("/admin/syllabus-nodes/{node_type}/{node_id}", response_model=Envelope[Created])
async def update_node(
    node_type: Literal["SUBJECT", "CHAPTER", "TOPIC", "SUBTOPIC"],
    node_id: uuid.UUID,
    data: NodePatch,
    principal: ContentStaff,
    db: SessionDep,
) -> Any:
    """Names and order only: the code and key stay, because tags refer to them."""
    version_id = await service.node_version_id(db, node_type, node_id)
    if version_id is None:
        raise Problem(404, "not_found", "No such node.")
    await _version(db, version_id, draft=True)
    node = await _get_node(db, node_type, node_id)
    if node is None:
        raise Problem(404, "not_found", "No such node.")
    check_version(node, data.version)
    before = snapshot(node, ("name_en", "name_hi", "sort_order"))
    changed = apply(node, data.model_dump(exclude={"version"}))
    if changed:
        bump(node)
        await audit.record(
            db,
            actor=principal.actor(),
            action="syllabus.node_update",
            entity_type=f"syllabus_{node_type.lower()}",
            entity_id=node.id,
            before={k: before[k] for k in changed},
            after=changed,
        )
    await db.commit()
    return ok(Created(id=node.id, version=node.version))


class ExamSyllabusIn(_In):
    syllabus_version_id: uuid.UUID


@router.put("/admin/exams/{exam_id}/syllabus", response_model=Envelope[Created])
async def set_exam_syllabus(exam_id: uuid.UUID, data: ExamSyllabusIn, principal: ContentStaff, db: SessionDep) -> Any:
    """Point an exam at an ACTIVE syllabus version. The previous mapping stays, inactive, for history."""
    exam = await catalogue.exam_ref(db, exam_id)
    version = await _version(db, data.syllabus_version_id)
    if version.status != "ACTIVE":
        raise Problem(409, "syllabus_not_active", "Activate the syllabus before assigning it to an exam.")
    if version.is_demo and not exam.is_demo:
        raise Problem(409, "demo_mismatch", "A demo syllabus cannot be assigned to a real exam.")
    previous = await service.active_syllabus_id(db, exam_id)
    await db.execute(
        update(ExamSyllabusMapping)
        .where(ExamSyllabusMapping.exam_id == exam_id, ExamSyllabusMapping.is_active.is_(True))
        .values(is_active=False)
    )
    mapping = (
        await db.execute(
            select(ExamSyllabusMapping).where(
                ExamSyllabusMapping.exam_id == exam_id, ExamSyllabusMapping.syllabus_version_id == version.id
            )
        )
    ).scalar_one_or_none()
    if mapping is None:
        mapping = ExamSyllabusMapping(
            exam_id=exam_id, syllabus_version_id=version.id, is_active=True, created_by=principal.user_id
        )
        db.add(mapping)
    else:
        mapping.is_active = True
    await flush_or_conflict(db, "The syllabus could not be assigned.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="syllabus.exam_assign",
        entity_type="exam",
        entity_id=exam_id,
        before={"syllabus_version_id": str(previous) if previous else None},
        after={"syllabus_version_id": str(version.id)},
    )
    await db.commit()
    return ok(Created(id=mapping.id, version=1))


class NodeMappingIn(_In):
    from_node_type: Literal["SUBJECT", "CHAPTER", "TOPIC", "SUBTOPIC"]
    from_node_id: uuid.UUID
    to_node_type: Literal["SUBJECT", "CHAPTER", "TOPIC", "SUBTOPIC"]
    to_node_id: uuid.UUID
    relation: Literal["SAME", "RENAMED", "SPLIT_INTO", "MERGED_INTO", "REMOVED"]


@router.post("/admin/syllabus-node-mappings", status_code=201, response_model=Envelope[Created])
async def create_node_mapping(data: NodeMappingIn, request: Request, principal: ContentStaff, db: SessionDep) -> Any:
    """How a node of an older version relates to one of a newer version, so trends can span syllabus changes."""
    claim = await idempotency.begin(db, request, scope=f"user:{principal.user_id}", payload=data)
    if isinstance(claim, Response):
        return claim
    from_version = await service.node_version_id(db, data.from_node_type, data.from_node_id)
    to_version = await service.node_version_id(db, data.to_node_type, data.to_node_id)
    if from_version is None or to_version is None:
        raise Problem(422, "invalid_node", "Both nodes must exist.")
    if from_version == to_version:
        raise Problem(422, "invalid_node", "A mapping links nodes of two different syllabus versions.")
    mapping = SyllabusNodeMapping(**data.model_dump(), created_by=principal.user_id)
    db.add(mapping)
    await flush_or_conflict(db, "These nodes are already mapped.")
    await audit.record(
        db,
        actor=principal.actor(),
        action="syllabus.node_mapping_create",
        entity_type="syllabus_node_mapping",
        entity_id=mapping.id,
        after=data.model_dump(mode="json"),
    )
    out = ok(Created(id=mapping.id, version=1))
    await idempotency.complete(db, claim, 201, out)
    await db.commit()
    return out
