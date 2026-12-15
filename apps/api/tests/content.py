"""Builders for content fixtures: an exam with a paper, sources in every rights state, and questions linked to them.
Rows are written as the migration owner (test setup only). Every builder takes an open connection, so a test can
compose them inside one transaction."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

VERIFIED = "OFFICIAL_PERMISSION_VERIFIED"


@dataclass
class World:
    approver: uuid.UUID
    exam: uuid.UUID
    paper: uuid.UUID
    questions: dict[str, uuid.UUID] = field(default_factory=dict)
    versions: dict[str, list[uuid.UUID]] = field(default_factory=dict)
    sources: dict[str, uuid.UUID] = field(default_factory=dict)


async def one(conn: AsyncConnection, sql: str, **params: Any) -> Any:
    return (await conn.execute(text(sql), params)).scalar_one()


async def new_id(conn: AsyncConnection, sql: str, **params: Any) -> uuid.UUID:
    value = await one(conn, sql, **params)
    assert isinstance(value, uuid.UUID)
    return value


async def make_world(conn: AsyncConnection, *, demo: bool = False) -> World:
    tag = uuid.uuid4().hex[:10]
    approver = await new_id(
        conn,
        "INSERT INTO identity.users (display_name, age_band, account_state) "
        "VALUES ('Rights approver','ADULT','ACTIVE') RETURNING id",
    )
    cat = await new_id(
        conn,
        "INSERT INTO catalogue.exam_categories (slug, name_en, is_demo) VALUES (:s, 'Test category', :d) RETURNING id",
        s=f"cat-{tag}",
        d=demo,
    )
    exam = await new_id(
        conn,
        "INSERT INTO catalogue.exams (category_id, slug, name_en, short_name, conducting_body, is_demo) "
        "VALUES (:c, :s, 'Test exam', 'TEST', 'Test body', :d) RETURNING id",
        c=cat,
        s=f"exam-{tag}",
        d=demo,
    )
    paper = await new_id(
        conn,
        "INSERT INTO catalogue.question_papers (exam_id, year, paper_code, is_demo) VALUES (:e, 2024, 'P1', :d) "
        "RETURNING id",
        e=exam,
        d=demo,
    )
    return World(approver=approver, exam=exam, paper=paper)


async def add_source(
    conn: AsyncConnection,
    w: World,
    name: str,
    *,
    status: str = VERIFIED,
    public: bool = True,
    scope: tuple[str, ...] = ("IN",),
    expires_in: timedelta | None = None,
    deleted: bool = False,
    demo: bool = False,
) -> uuid.UUID:
    verified = status.endswith("_VERIFIED")
    sid = await new_id(
        conn,
        "INSERT INTO rights.question_sources (source_kind, name, rights_status, allows_public_display, "
        "geographic_scope, rights_expires_at, approved_by, approved_at, permission_document_key, attribution_text, "
        "deleted_at, is_demo) VALUES ('EXAM_AUTHORITY', :n, :st, :pub, :scope, :exp, :ap, CASE WHEN :v THEN now() END, "
        ":key, 'Reproduced with permission', CASE WHEN :del THEN now() END, :demo) RETURNING id",
        n=name,
        st=status,
        pub=public,
        scope=list(scope),
        exp=None if expires_in is None else datetime.now(UTC) + expires_in,
        ap=w.approver if verified else None,
        v=verified,
        key="evidence/permission.pdf" if verified else None,
        demo=demo,
        **{"del": deleted},
    )
    w.sources[name] = sid
    return sid


async def add_question(
    conn: AsyncConnection,
    w: World,
    name: str,
    sources: list[uuid.UUID],
    *,
    publish: bool = True,
    deleted: bool = False,
    draft_revision: bool = False,
    demo: bool = False,
) -> uuid.UUID:
    qid = await new_id(
        conn,
        "INSERT INTO questions.questions (exam_id, paper_id, question_number, question_type, origin, "
        "visibility_scope, is_demo) VALUES (:e, :p, :n, 'MCQ', 'OFFICIAL_PYQ', 'BANK', :d) RETURNING id",
        e=w.exam,
        p=w.paper,
        n=str(len(w.questions) + 1),
        d=demo,
    )
    versions = [await add_version(conn, qid, 1, f"Stem of {name}")]
    for sid in sources:
        await conn.execute(
            text(
                "INSERT INTO questions.question_source_links (question_id, source_id, contribution) "
                "VALUES (:q, :s, 'STEM')"
            ),
            {"q": qid, "s": sid},
        )
    if publish:
        await conn.execute(
            text("UPDATE questions.question_versions SET is_locked = true WHERE id = :v"), {"v": versions[0]}
        )
        await conn.execute(
            text(
                "UPDATE questions.questions SET current_version_id = :v, published_version_id = :v, "
                "publication_status = 'PUBLISHED', verification_status = 'VERIFIED', published_at = now() WHERE id = :q"
            ),
            {"v": versions[0], "q": qid},
        )
    if draft_revision:
        versions.append(await add_version(conn, qid, 2, f"Revised stem of {name}"))
        await conn.execute(
            text("UPDATE questions.questions SET current_version_id = :v WHERE id = :q"), {"v": versions[1], "q": qid}
        )
    if deleted:
        await conn.execute(text("UPDATE questions.questions SET deleted_at = now() WHERE id = :q"), {"q": qid})
    w.questions[name] = qid
    w.versions[name] = versions
    return qid


async def add_version(conn: AsyncConnection, qid: uuid.UUID, no: int, stem: str) -> uuid.UUID:
    vid = await new_id(
        conn,
        "INSERT INTO questions.question_versions (question_id, version_no, original_language, stem_markdown, "
        "answer_spec, answer_spec_schema_version, content_hash) VALUES (:q, :no, 'en', :stem, CAST(:spec AS jsonb), 1, "
        "sha256(convert_to(:stem, 'UTF8'))) RETURNING id",
        q=qid,
        no=no,
        stem=stem,
        spec=json.dumps({"type": "MCQ", "option_labels": ["A", "B", "C", "D"]}),
    )
    for i, label in enumerate("ABCD"):
        await conn.execute(
            text(
                "INSERT INTO questions.question_options (question_version_id, label, body_markdown, sort_order) "
                "VALUES (:v, :l, :b, :o)"
            ),
            {"v": vid, "l": label, "b": f"Option {label}", "o": i},
        )
    await conn.execute(
        text(
            "INSERT INTO questions.question_answers (question_version_id, key_kind, answer_value, schema_version, "
            "is_authoritative) VALUES (:v, 'OFFICIAL_FINAL', CAST(:key AS jsonb), 1, true)"
        ),
        {"v": vid, "key": json.dumps({"type": "MCQ", "correct": ["A"]})},
    )
    await conn.execute(
        text(
            "INSERT INTO questions.question_languages (question_version_id, language, stem_markdown, is_original, "
            "translation_origin) VALUES (:v, 'en', :s, true, 'OFFICIAL')"
        ),
        {"v": vid, "s": stem},
    )
    return vid


async def visible_ids(engine: AsyncEngine, exam: uuid.UUID) -> set[uuid.UUID]:
    async with engine.connect() as conn:
        rows = await conn.execute(text("SELECT id FROM questions.questions WHERE exam_id = :e"), {"e": exam})
        return {r[0] for r in rows}


async def rights_world(owner_engine: AsyncEngine) -> World:
    """Eleven questions, two of them public: one per way a question can be kept off public pages."""
    async with owner_engine.begin() as conn:
        w = await make_world(conn)
        ok = await add_source(conn, w, "cleared")
        unknown = await add_source(conn, w, "unknown", status="RIGHTS_UNKNOWN", public=False)
        expired = await add_source(conn, w, "expired", expires_in=timedelta(days=-1))
        abroad = await add_source(conn, w, "abroad", scope=("US",))
        no_display = await add_source(conn, w, "no_display", public=False)
        removed = await add_source(conn, w, "removed", deleted=True)
        future = await add_source(conn, w, "future", expires_in=timedelta(days=30))
        await add_question(conn, w, "public", [ok], draft_revision=True)
        await add_question(conn, w, "public_until_expiry", [future])
        await add_question(conn, w, "unknown_rights", [unknown])
        await add_question(conn, w, "one_source_unknown", [ok, unknown])
        await add_question(conn, w, "expired_rights", [expired])
        await add_question(conn, w, "outside_india", [abroad])
        await add_question(conn, w, "display_not_allowed", [no_display])
        await add_question(conn, w, "source_removed", [removed])
        await add_question(conn, w, "no_source", [])
        await add_question(conn, w, "draft", [ok], publish=False)
        await add_question(conn, w, "deleted", [ok], deleted=True)
    return w
