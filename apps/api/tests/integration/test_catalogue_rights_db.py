"""Rights enforcement in the database (migration 0003): what the public read role can and cannot see.

Rows are written as the migration owner (test setup only) and read back as the real login roles: `examverse_public`
(app_public_ro, every public read path) and `examverse_app` (app_rw, the application). The public role must see only
the published version of a question whose every source allows public display in India, is approved and unexpired.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from tests.pgcluster import TestDatabase

pytestmark = pytest.mark.integration

VERIFIED = "OFFICIAL_PERMISSION_VERIFIED"


@pytest.fixture
async def public_engine(pg: TestDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(pg.public_url, connect_args={"statement_cache_size": 0})
    yield engine
    await engine.dispose()


@pytest.fixture
async def app_engine(pg: TestDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(pg.app_url, connect_args={"statement_cache_size": 0})
    yield engine
    await engine.dispose()


@dataclass
class World:
    approver: uuid.UUID
    exam: uuid.UUID
    paper: uuid.UUID
    questions: dict[str, uuid.UUID] = field(default_factory=dict)
    versions: dict[str, list[uuid.UUID]] = field(default_factory=dict)
    sources: dict[str, uuid.UUID] = field(default_factory=dict)


async def _one(conn: AsyncConnection, sql: str, **params: Any) -> Any:
    return (await conn.execute(text(sql), params)).scalar_one()


async def _new_id(conn: AsyncConnection, sql: str, **params: Any) -> uuid.UUID:
    value = await _one(conn, sql, **params)
    assert isinstance(value, uuid.UUID)
    return value


async def _world(conn: AsyncConnection, *, demo: bool = False) -> World:
    tag = uuid.uuid4().hex[:10]
    approver = await _new_id(
        conn,
        "INSERT INTO identity.users (display_name, age_band, account_state) "
        "VALUES ('Rights approver','ADULT','ACTIVE') RETURNING id",
    )
    cat = await _new_id(
        conn,
        "INSERT INTO catalogue.exam_categories (slug, name_en, is_demo) VALUES (:s, 'Test category', :d) RETURNING id",
        s=f"cat-{tag}",
        d=demo,
    )
    exam = await _new_id(
        conn,
        "INSERT INTO catalogue.exams (category_id, slug, name_en, short_name, conducting_body, is_demo) "
        "VALUES (:c, :s, 'Test exam', 'TEST', 'Test body', :d) RETURNING id",
        c=cat,
        s=f"exam-{tag}",
        d=demo,
    )
    paper = await _new_id(
        conn,
        "INSERT INTO catalogue.question_papers (exam_id, year, paper_code, is_demo) VALUES (:e, 2024, 'P1', :d) "
        "RETURNING id",
        e=exam,
        d=demo,
    )
    return World(approver=approver, exam=exam, paper=paper)


async def _source(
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
    sid = await _new_id(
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


async def _question(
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
    qid = await _new_id(
        conn,
        "INSERT INTO questions.questions (exam_id, paper_id, question_number, question_type, origin, "
        "visibility_scope, is_demo) VALUES (:e, :p, :n, 'MCQ', 'OFFICIAL_PYQ', 'BANK', :d) RETURNING id",
        e=w.exam,
        p=w.paper,
        n=str(len(w.questions) + 1),
        d=demo,
    )
    versions = [await _version(conn, qid, 1, f"Stem of {name}")]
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
        versions.append(await _version(conn, qid, 2, f"Revised stem of {name}"))
        await conn.execute(
            text("UPDATE questions.questions SET current_version_id = :v WHERE id = :q"), {"v": versions[1], "q": qid}
        )
    if deleted:
        await conn.execute(text("UPDATE questions.questions SET deleted_at = now() WHERE id = :q"), {"q": qid})
    w.questions[name] = qid
    w.versions[name] = versions
    return qid


async def _version(conn: AsyncConnection, qid: uuid.UUID, no: int, stem: str) -> uuid.UUID:
    vid = await _new_id(
        conn,
        "INSERT INTO questions.question_versions (question_id, version_no, original_language, stem_markdown, "
        "answer_spec, answer_spec_schema_version, content_hash) VALUES (:q, :no, 'en', :stem, CAST(:spec AS jsonb), 1, "
        "sha256(convert_to(:stem, 'UTF8'))) RETURNING id",
        q=qid,
        no=no,
        stem=stem,
        spec=json.dumps({"type": "MCQ", "correct": ["A"]}),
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
            "is_authoritative) VALUES (:v, 'OFFICIAL_FINAL', CAST('{\"correct\": [\"A\"]}' AS jsonb), 1, true)"
        ),
        {"v": vid},
    )
    await conn.execute(
        text(
            "INSERT INTO questions.question_languages (question_version_id, language, stem_markdown, is_original, "
            "translation_origin) VALUES (:v, 'en', :s, true, 'OFFICIAL')"
        ),
        {"v": vid, "s": stem},
    )
    return vid


async def _visible_ids(engine: AsyncEngine, exam: uuid.UUID) -> set[uuid.UUID]:
    async with engine.connect() as conn:
        rows = await conn.execute(text("SELECT id FROM questions.questions WHERE exam_id = :e"), {"e": exam})
        return {r[0] for r in rows}


@pytest.fixture
async def world(owner_engine: AsyncEngine) -> World:
    async with owner_engine.begin() as conn:
        w = await _world(conn)
        ok = await _source(conn, w, "cleared")
        unknown = await _source(conn, w, "unknown", status="RIGHTS_UNKNOWN", public=False)
        expired = await _source(conn, w, "expired", expires_in=timedelta(days=-1))
        abroad = await _source(conn, w, "abroad", scope=("US",))
        no_display = await _source(conn, w, "no_display", public=False)
        removed = await _source(conn, w, "removed", deleted=True)
        future = await _source(conn, w, "future", expires_in=timedelta(days=30))
        await _question(conn, w, "public", [ok], draft_revision=True)
        await _question(conn, w, "public_until_expiry", [future])
        await _question(conn, w, "unknown_rights", [unknown])
        await _question(conn, w, "one_source_unknown", [ok, unknown])
        await _question(conn, w, "expired_rights", [expired])
        await _question(conn, w, "outside_india", [abroad])
        await _question(conn, w, "display_not_allowed", [no_display])
        await _question(conn, w, "source_removed", [removed])
        await _question(conn, w, "no_source", [])
        await _question(conn, w, "draft", [ok], publish=False)
        await _question(conn, w, "deleted", [ok], deleted=True)
    return w


async def test_public_role_sees_only_rights_cleared_published_questions(
    world: World, public_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    visible = await _visible_ids(public_engine, world.exam)
    assert visible == {world.questions["public"], world.questions["public_until_expiry"]}, {
        name for name, qid in world.questions.items() if qid in visible
    }
    # The application role is not filtered: staff screens see drafts and blocked questions.
    assert await _visible_ids(app_engine, world.exam) == set(world.questions.values())


async def test_public_role_sees_only_the_published_version_and_its_parts(
    world: World, public_engine: AsyncEngine
) -> None:
    published, revision = world.versions["public"]
    hidden = world.versions["unknown_rights"][0]
    async with public_engine.connect() as conn:
        for table, column in (
            ("question_versions", "id"),
            ("question_options", "question_version_id"),
            ("question_answers", "question_version_id"),
            ("question_languages", "question_version_id"),
        ):
            counts = {
                vid: await _one(conn, f"SELECT count(*) FROM questions.{table} WHERE {column} = :v", v=vid)  # noqa: S608 - constant table names
                for vid in (published, revision, hidden)
            }
            expected_published = 4 if table == "question_options" else 1
            assert counts == {published: expected_published, revision: 0, hidden: 0}, table
        links = await _one(
            conn,
            "SELECT count(*) FROM questions.question_source_links WHERE question_id = ANY(:q)",
            q=[world.questions["public"], world.questions["one_source_unknown"]],
        )
        assert links == 1


async def test_a_takedown_hides_the_question_at_once(
    world: World, owner_engine: AsyncEngine, public_engine: AsyncEngine
) -> None:
    assert world.questions["public"] in await _visible_ids(public_engine, world.exam)
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE rights.question_sources SET rights_status = 'TAKEDOWN_PENDING' WHERE id = :s"),
            {"s": world.sources["cleared"]},
        )
    assert world.questions["public"] not in await _visible_ids(public_engine, world.exam)


async def test_public_role_reads_only_cleared_source_attribution(world: World, public_engine: AsyncEngine) -> None:
    async with public_engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT id FROM rights.v_public_sources WHERE id = ANY(:ids)"), {"ids": list(world.sources.values())}
        )
        assert {r[0] for r in rows} == {world.sources["cleared"], world.sources["future"]}
    with pytest.raises(DBAPIError, match="permission denied"):
        async with public_engine.connect() as conn:
            await conn.execute(text("SELECT owner_contact_email, permission_document_key FROM rights.question_sources"))


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE questions.questions SET publication_status = 'PUBLISHED'",
        "DELETE FROM questions.question_versions",
        "INSERT INTO rights.question_sources (source_kind, name) VALUES ('OTHER', 'x')",
        "UPDATE rights.question_sources SET rights_status = 'COMMERCIAL_LICENSE_VERIFIED'",
        "SELECT rights.question_is_displayable(uuidv7())",
    ],
)
async def test_public_role_cannot_write_or_reach_staff_functions(sql: str, public_engine: AsyncEngine) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        async with public_engine.begin() as conn:
            await conn.execute(text(sql))


async def test_published_versions_are_immutable(world: World, owner_engine: AsyncEngine) -> None:
    published = world.versions["public"][0]
    for sql in (
        "UPDATE questions.question_versions SET stem_markdown = 'changed' WHERE id = :v",
        "DELETE FROM questions.question_versions WHERE id = :v",
        "INSERT INTO questions.question_options (question_version_id, label, body_markdown, sort_order) "
        "VALUES (:v, 'E', 'Extra', 9)",
        'UPDATE questions.question_answers SET answer_value = \'{"correct": ["B"]}\' WHERE question_version_id = :v',
        "DELETE FROM questions.question_languages WHERE question_version_id = :v",
    ):
        with pytest.raises(DBAPIError, match="is locked"):
            async with owner_engine.begin() as conn:
                await conn.execute(text(sql), {"v": published})
    # A draft revision stays editable.
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE questions.question_versions SET stem_markdown = 'edited draft' WHERE id = :v"),
            {"v": world.versions["public"][1]},
        )


async def test_demo_and_real_content_cannot_be_linked(world: World, owner_engine: AsyncEngine) -> None:
    async with owner_engine.begin() as conn:
        demo_source = await _source(conn, world, "demo", demo=True)
    with pytest.raises(DBAPIError, match="demo questions and real sources"):
        async with owner_engine.begin() as conn:
            await _question(conn, world, "real_question_demo_source", [demo_source])
    with pytest.raises(DBAPIError, match="demo questions and real sources"):
        async with owner_engine.begin() as conn:
            await _question(conn, world, "demo_question_real_source", [world.sources["cleared"]], demo=True)


@pytest.mark.parametrize(
    ("sql", "constraint"),
    [
        (  # verified rights need an approver and evidence
            "INSERT INTO rights.question_sources (source_kind, name, rights_status) "
            "VALUES ('EXAM_AUTHORITY', 'x', 'OFFICIAL_PERMISSION_VERIFIED')",
            "question_sources_check",
        ),
        (  # a student's upload is never anything but private
            "INSERT INTO rights.question_sources (source_kind, name, rights_status) "
            "VALUES ('STUDENT_UPLOAD', 'x', 'OPEN_LICENSE_VERIFIED')",
            "question_sources_check",
        ),
        (  # private uploads never enter the bank
            "INSERT INTO questions.questions (exam_id, question_type, origin, visibility_scope) "
            "SELECT id, 'MCQ', 'PRIVATE_UPLOAD', 'BANK' FROM catalogue.exams LIMIT 1",
            "questions_check",
        ),
        (  # nothing is published before it is verified
            "UPDATE questions.questions SET publication_status = 'PUBLISHED', published_at = now(), "
            "published_version_id = current_version_id, verification_status = 'UNVERIFIED' "
            "WHERE publication_status = 'DRAFT' AND current_version_id IS NOT NULL",
            "questions_check",
        ),
        (  # a paper is VERIFIED only when every expected question is verified
            "INSERT INTO catalogue.exam_coverage (exam_id, paper_id, status, questions_expected, questions_verified, "
            "last_recomputed_at) SELECT exam_id, id, 'VERIFIED', 10, 9, now() FROM catalogue.question_papers LIMIT 1",
            "exam_coverage_check",
        ),
        (  # an official PYQ always names its paper
            "INSERT INTO questions.questions (exam_id, question_type, origin, visibility_scope) "
            "SELECT id, 'MCQ', 'OFFICIAL_PYQ', 'BANK' FROM catalogue.exams LIMIT 1",
            "questions_check",
        ),
    ],
)
async def test_rights_and_publication_invariants(
    sql: str, constraint: str, world: World, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.begin() as conn:  # a draft with a current version, for the publish case
        qid = await _question(conn, world, "unpublished_draft", [world.sources["cleared"]], publish=False)
        await conn.execute(
            text("UPDATE questions.questions SET current_version_id = :v WHERE id = :q"),
            {"v": world.versions["unpublished_draft"][0], "q": qid},
        )
    with pytest.raises(DBAPIError, match=constraint):
        async with owner_engine.begin() as conn:
            await conn.execute(text(sql))
