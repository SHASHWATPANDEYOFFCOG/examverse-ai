"""Rights enforcement in the database (migration 0003): what the public read role can and cannot see.

Rows are written as the migration owner (test setup only) and read back as the real login roles: `examverse_public`
(app_public_ro, every public read path) and `examverse_app` (app_rw, the application). The public role must see only
the published version of a question whose every source allows public display in India, is approved and unexpired.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.content import World, add_question, add_source, one, visible_ids

pytestmark = pytest.mark.integration


async def test_public_role_sees_only_rights_cleared_published_questions(
    world: World, public_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    visible = await visible_ids(public_engine, world.exam)
    assert visible == {world.questions["public"], world.questions["public_until_expiry"]}, {
        name for name, qid in world.questions.items() if qid in visible
    }
    # The application role is not filtered: staff screens see drafts and blocked questions.
    assert await visible_ids(app_engine, world.exam) == set(world.questions.values())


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
                vid: await one(conn, f"SELECT count(*) FROM questions.{table} WHERE {column} = :v", v=vid)  # noqa: S608 - constant table names
                for vid in (published, revision, hidden)
            }
            expected_published = 4 if table == "question_options" else 1
            assert counts == {published: expected_published, revision: 0, hidden: 0}, table
        links = await one(
            conn,
            "SELECT count(*) FROM questions.question_source_links WHERE question_id = ANY(:q)",
            q=[world.questions["public"], world.questions["one_source_unknown"]],
        )
        assert links == 1


async def test_a_takedown_hides_the_question_at_once(
    world: World, owner_engine: AsyncEngine, public_engine: AsyncEngine
) -> None:
    assert world.questions["public"] in await visible_ids(public_engine, world.exam)
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE rights.question_sources SET rights_status = 'TAKEDOWN_PENDING' WHERE id = :s"),
            {"s": world.sources["cleared"]},
        )
    assert world.questions["public"] not in await visible_ids(public_engine, world.exam)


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
        demo_source = await add_source(conn, world, "demo", demo=True)
    with pytest.raises(DBAPIError, match="demo questions and real sources"):
        async with owner_engine.begin() as conn:
            await add_question(conn, world, "real_question_demo_source", [demo_source])
    with pytest.raises(DBAPIError, match="demo questions and real sources"):
        async with owner_engine.begin() as conn:
            await add_question(conn, world, "demo_question_real_source", [world.sources["cleared"]], demo=True)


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
        qid = await add_question(conn, world, "unpublished_draft", [world.sources["cleared"]], publish=False)
        await conn.execute(
            text("UPDATE questions.questions SET current_version_id = :v WHERE id = :q"),
            {"v": world.versions["unpublished_draft"][0], "q": qid},
        )
    with pytest.raises(DBAPIError, match=constraint):
        async with owner_engine.begin() as conn:
            await conn.execute(text(sql))
