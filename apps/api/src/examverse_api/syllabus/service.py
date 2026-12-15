"""Syllabus reads: the active version for an exam, a whole tree, and the ids under a node (for topic filters).
Syllabus tables hold no rights-bearing content, so public and staff reads share these functions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.errors import Problem
from examverse_api.syllabus.models import Chapter, ExamSyllabusMapping, Subject, Subtopic, SyllabusVersion, Topic

NodeType = Literal["SUBJECT", "CHAPTER", "TOPIC", "SUBTOPIC"]


async def active_syllabus_id(db: AsyncSession, exam_id: uuid.UUID) -> uuid.UUID | None:
    return (
        await db.execute(
            select(ExamSyllabusMapping.syllabus_version_id).where(
                ExamSyllabusMapping.exam_id == exam_id, ExamSyllabusMapping.is_active.is_(True)
            )
        )
    ).scalar_one_or_none()


@dataclass
class Node:
    id: uuid.UUID
    type: NodeType
    code: str
    name_en: str
    name_hi: str | None
    children: list[Node] = field(default_factory=list)


@dataclass
class Tree:
    version: SyllabusVersion
    subjects: list[Node]


async def tree(db: AsyncSession, syllabus_id: uuid.UUID) -> Tree:
    version = await db.get(SyllabusVersion, syllabus_id)
    if version is None or version.status == "DRAFT":
        raise Problem(404, "not_found", "No such syllabus.")
    subjects = (
        (
            await db.execute(
                select(Subject)
                .where(Subject.syllabus_version_id == syllabus_id)
                .order_by(Subject.sort_order, Subject.code)
            )
        )
        .scalars()
        .all()
    )
    subject_ids = [s.id for s in subjects]
    chapters = (
        (
            await db.execute(
                select(Chapter).where(Chapter.subject_id.in_(subject_ids)).order_by(Chapter.sort_order, Chapter.code)
            )
        )
        .scalars()
        .all()
        if subject_ids
        else []
    )
    chapter_ids = [c.id for c in chapters]
    topics = (
        (
            await db.execute(
                select(Topic).where(Topic.chapter_id.in_(chapter_ids)).order_by(Topic.sort_order, Topic.code)
            )
        )
        .scalars()
        .all()
        if chapter_ids
        else []
    )
    topic_ids = [t.id for t in topics]
    subtopics = (
        (
            await db.execute(
                select(Subtopic).where(Subtopic.topic_id.in_(topic_ids)).order_by(Subtopic.sort_order, Subtopic.code)
            )
        )
        .scalars()
        .all()
        if topic_ids
        else []
    )

    topic_nodes = {t.id: Node(t.id, "TOPIC", t.code, t.name_en, t.name_hi) for t in topics}
    for st in subtopics:
        topic_nodes[st.topic_id].children.append(Node(st.id, "SUBTOPIC", st.code, st.name_en, st.name_hi))
    chapter_nodes = {c.id: Node(c.id, "CHAPTER", c.code, c.name_en, c.name_hi) for c in chapters}
    for t in topics:
        chapter_nodes[t.chapter_id].children.append(topic_nodes[t.id])
    subject_nodes = [Node(s.id, "SUBJECT", s.code, s.name_en, s.name_hi) for s in subjects]
    by_subject = {n.id: n for n in subject_nodes}
    for c in chapters:
        by_subject[c.subject_id].children.append(chapter_nodes[c.id])
    return Tree(version=version, subjects=subject_nodes)


async def node_and_descendants(db: AsyncSession, node_type: NodeType, node_id: uuid.UUID) -> list[uuid.UUID]:
    """The node itself and every node below it, so a subject filter also finds questions tagged to its topics."""
    ids = [node_id]
    if node_type == "SUBJECT":
        chapters = list((await db.execute(select(Chapter.id).where(Chapter.subject_id == node_id))).scalars())
        ids += chapters
        node_type, parents = "CHAPTER", chapters
    else:
        parents = [node_id]
    if node_type == "CHAPTER" and parents:
        topics = list((await db.execute(select(Topic.id).where(Topic.chapter_id.in_(parents)))).scalars())
        ids += topics
        node_type, parents = "TOPIC", topics
    if node_type == "TOPIC" and parents:
        ids += list((await db.execute(select(Subtopic.id).where(Subtopic.topic_id.in_(parents)))).scalars())
    return ids


async def node_version_id(db: AsyncSession, node_type: NodeType, node_id: uuid.UUID) -> uuid.UUID | None:
    """The syllabus version a node belongs to, or None if there is no such node."""
    stmt: Select[uuid.UUID]
    if node_type == "SUBJECT":
        stmt = select(Subject.syllabus_version_id).where(Subject.id == node_id)
    elif node_type == "CHAPTER":
        stmt = (
            select(Subject.syllabus_version_id)
            .join(Chapter, Chapter.subject_id == Subject.id)
            .where(Chapter.id == node_id)
        )
    elif node_type == "TOPIC":
        stmt = (
            select(Subject.syllabus_version_id)
            .join(Chapter, Chapter.subject_id == Subject.id)
            .join(Topic, Topic.chapter_id == Chapter.id)
            .where(Topic.id == node_id)
        )
    else:
        stmt = (
            select(Subject.syllabus_version_id)
            .join(Chapter, Chapter.subject_id == Subject.id)
            .join(Topic, Topic.chapter_id == Chapter.id)
            .join(Subtopic, Subtopic.topic_id == Topic.id)
            .where(Subtopic.id == node_id)
        )
    return (await db.execute(stmt)).scalar_one_or_none()


async def node_in_version(db: AsyncSession, node_type: NodeType, node_id: uuid.UUID, version_id: uuid.UUID) -> bool:
    return await node_version_id(db, node_type, node_id) == version_id
