"""Public content API (M2 step 3): the rights matrix over HTTP, key secrecy, takedown, pagination, filters,
catalogue and syllabus reads, and the practice check. Content is written as the owner; reads go through the API,
which uses the app_public_ro pool."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api, adult, problem_code
from tests.content import World, add_question, add_source, make_world, new_id

pytestmark = pytest.mark.integration

PUBLIC = {"public", "public_until_expiry"}
FORBIDDEN_KEY_FIELDS = ("answer_value", '"correct"', '"accepted"', "key_kind", "is_authoritative")


async def _slug(owner_engine: AsyncEngine, exam_id: uuid.UUID) -> str:
    async with owner_engine.connect() as conn:
        slug = (await conn.execute(text("SELECT slug FROM catalogue.exams WHERE id = :e"), {"e": exam_id})).scalar_one()
    assert isinstance(slug, str)
    return slug


async def _ids(client: Api, url: str) -> list[str]:
    r = await client.get(url)
    assert r.status_code == 200, r.text
    return [q["id"] for q in r.json()["data"]]


async def test_only_rights_cleared_questions_are_listed(world: World, client: Api, owner_engine: AsyncEngine) -> None:
    slug = await _slug(owner_engine, world.exam)
    r = await client.get(f"/api/v1/questions?exam={slug}&limit=100")
    assert r.status_code == 200
    assert r.headers["cache-control"].startswith("public, max-age=60")
    listed = {q["id"] for q in r.json()["data"]}
    assert listed == {str(world.questions[n]) for n in PUBLIC}
    for name, qid in world.questions.items():
        single = await client.get(f"/api/v1/questions/{qid}")
        assert single.status_code == (200 if name in PUBLIC else 404), name


async def test_public_question_carries_origin_and_attribution_but_never_the_key(world: World, client: Api) -> None:
    r = await client.get(f"/api/v1/questions/{world.questions['public']}")
    body = r.json()["data"]
    assert body["origin"] == "OFFICIAL_PYQ" and body["verification_status"] == "VERIFIED"
    assert body["is_demo"] is False
    assert body["stem_markdown"] == "Stem of public"  # the published version, not the draft revision
    assert body["version_no"] == 1
    assert [o["label"] for o in body["options"]] == ["A", "B", "C", "D"]
    assert body["answer_spec"] == {"type": "MCQ", "option_labels": ["A", "B", "C", "D"]}
    assert body["sources"] == [
        {
            "kind": "EXAM_AUTHORITY",
            "name": "cleared",
            "attribution_text": "Reproduced with permission",
            "licence_name": None,
            "licence_url": None,
        }
    ]
    assert body["paper"]["year"] == 2024
    raw = r.text
    for field in FORBIDDEN_KEY_FIELDS:
        assert field not in raw, field
    for private in ("owner_contact", "permission_document_key", "approved_by", "legal_signoff"):
        assert private not in raw


async def test_takedown_hides_a_question_from_the_api_at_once(
    world: World, client: Api, owner_engine: AsyncEngine
) -> None:
    url = f"/api/v1/questions/{world.questions['public']}"
    assert (await client.get(url)).status_code == 200
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE rights.question_sources SET rights_status = 'TAKEDOWN_PENDING' WHERE id = :s"),
            {"s": world.sources["cleared"]},
        )
    assert (await client.get(url)).status_code == 404


async def test_withdrawn_question_disappears(world: World, client: Api, owner_engine: AsyncEngine) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE questions.questions SET publication_status = 'WITHDRAWN' WHERE id = :q"),
            {"q": world.questions["public_until_expiry"]},
        )
    assert (await client.get(f"/api/v1/questions/{world.questions['public_until_expiry']}")).status_code == 404


async def _published_paper(owner_engine: AsyncEngine, count: int) -> tuple[World, str, list[uuid.UUID]]:
    async with owner_engine.begin() as conn:
        w = await make_world(conn)
        source = await add_source(conn, w, "cleared")
        ids = [await add_question(conn, w, f"q{i}", [source]) for i in range(count)]
    return w, await _slug(owner_engine, w.exam), ids


async def test_pages_walk_every_question_once_with_signed_cursors(client: Api, owner_engine: AsyncEngine) -> None:
    w, slug, ids = await _published_paper(owner_engine, 5)
    for sort in ("-published_at", f"number&paper_id={w.paper}"):
        seen: list[str] = []
        url = f"/api/v1/questions?exam={slug}&limit=2&sort={sort}"
        cursor = None
        for _ in range(5):
            r = await client.get(url + (f"&cursor={cursor}" if cursor else ""))
            page = r.json()
            seen += [q["id"] for q in page["data"]]
            cursor = page["meta"]["next_cursor"]
            if not page["meta"]["has_more"]:
                break
        assert sorted(seen) == sorted(str(i) for i in ids) and len(seen) == 5, sort
    numbered = await _ids(client, f"/api/v1/questions?exam={slug}&paper_id={w.paper}&sort=number&limit=10")
    assert numbered == [str(i) for i in ids]  # question numbers 1..5 in order

    first = (await client.get(f"/api/v1/questions?exam={slug}&limit=2")).json()["meta"]["next_cursor"]
    tampered = first[:-2] + ("AA" if not first.endswith("AA") else "BB")
    assert (
        problem_code(await client.get(f"/api/v1/questions?exam={slug}&limit=2&cursor={tampered}")) == "invalid_cursor"
    )
    # A cursor is bound to its filters: reusing it with another query is refused.
    assert problem_code(await client.get(f"/api/v1/questions?limit=2&cursor={first}")) == "invalid_cursor"
    assert problem_code(await client.get("/api/v1/questions?sort=number")) == "invalid_filter"
    assert (await client.get("/api/v1/questions?sort=relevance")).status_code == 422


async def test_filters(client: Api, owner_engine: AsyncEngine) -> None:
    w, slug, ids = await _published_paper(owner_engine, 2)
    assert set(await _ids(client, f"/api/v1/questions?exam={slug}&year_gte=2024&year_lte=2024")) == {
        str(i) for i in ids
    }
    assert await _ids(client, f"/api/v1/questions?exam={slug}&year_gte=2025") == []
    assert await _ids(client, f"/api/v1/questions?exam={slug}&question_type=NAT") == []
    assert len(await _ids(client, f"/api/v1/questions?exam={slug}&question_type=MCQ&origin=OFFICIAL_PYQ")) == 2
    assert await _ids(client, "/api/v1/questions?exam=no-such-exam") == []
    assert (await client.get("/api/v1/questions?origin=PRIVATE_UPLOAD")).status_code == 422

    # Topic filters use approved tags only, and a subject filter finds questions tagged to its topics.
    async with owner_engine.begin() as conn:
        version = await new_id(
            conn,
            "INSERT INTO syllabus.syllabus_versions (slug, title, effective_from_year, source_reference, status) "
            "VALUES (:s, 'Test syllabus', 2020, 'Official notice', 'ACTIVE') RETURNING id",
            s=f"syl-{uuid.uuid4().hex[:8]}",
        )
        subject = await new_id(
            conn,
            "INSERT INTO syllabus.subjects (syllabus_version_id, code, node_key, name_en) "
            "VALUES (:v, 'physics', 'physics', 'Physics') RETURNING id",
            v=version,
        )
        chapter = await new_id(
            conn,
            "INSERT INTO syllabus.chapters (subject_id, code, node_key, name_en) "
            "VALUES (:s, 'optics', 'physics/optics', 'Optics') RETURNING id",
            s=subject,
        )
        topic = await new_id(
            conn,
            "INSERT INTO syllabus.topics (chapter_id, code, node_key, name_en) "
            "VALUES (:c, 'lenses', 'physics/optics/lenses', 'Lenses') RETURNING id",
            c=chapter,
        )
        for qid, status in ((ids[0], "APPROVED"), (ids[1], "SUGGESTED")):
            await conn.execute(
                text(
                    "INSERT INTO questions.question_topics (question_id, node_type, node_id, weight, status, "
                    "approved_by, approved_at) VALUES (:q, 'TOPIC', :t, 1, :st, "
                    "CASE WHEN :st = 'APPROVED' THEN CAST(:u AS uuid) END, CASE WHEN :st = 'APPROVED' THEN now() END)"
                ),
                {"q": qid, "t": topic, "st": status, "u": w.approver},
            )
    for param, node in (("topic_id", topic), ("chapter_id", chapter), ("subject_id", subject)):
        assert await _ids(client, f"/api/v1/questions?exam={slug}&{param}={node}") == [str(ids[0])], param
    detail = (await client.get(f"/api/v1/questions/{ids[0]}")).json()["data"]
    assert detail["topics"] == [{"node_type": "TOPIC", "node_id": str(topic)}]
    assert (await client.get(f"/api/v1/questions/{ids[1]}")).json()["data"]["topics"] == []  # suggestions hidden

    tree = await client.get(f"/api/v1/syllabi/{version}")
    assert tree.status_code == 200
    subjects = tree.json()["data"]["subjects"]
    assert subjects[0]["name_en"] == "Physics"
    assert subjects[0]["children"][0]["children"][0]["code"] == "lenses"


async def test_draft_syllabus_is_not_served(client: Api, owner_engine: AsyncEngine) -> None:
    async with owner_engine.begin() as conn:
        version = await new_id(
            conn,
            "INSERT INTO syllabus.syllabus_versions (slug, title, effective_from_year, source_reference) "
            "VALUES (:s, 'Draft', 2020, 'Notice') RETURNING id",
            s=f"draft-{uuid.uuid4().hex[:8]}",
        )
    assert (await client.get(f"/api/v1/syllabi/{version}")).status_code == 404
    assert (await client.get(f"/api/v1/syllabi/{uuid.uuid4()}")).status_code == 404


async def test_exam_catalogue(client: Api, owner_engine: AsyncEngine) -> None:
    w, slug, _ = await _published_paper(owner_engine, 3)
    async with owner_engine.begin() as conn:
        hidden = await add_source(conn, w, "unknown", status="RIGHTS_UNKNOWN", public=False)
        await add_question(conn, w, "blocked", [hidden])
        pattern = await new_id(
            conn,
            "INSERT INTO catalogue.exam_patterns (exam_id, valid_from_year, duration_minutes, total_marks, "
            "official_marking_scheme, marking_scheme_schema_version, source_reference) VALUES (:e, 2020, 180, 300, "
            "CAST(:m AS jsonb), 1, 'Information bulletin') RETURNING id",
            e=w.exam,
            m=json.dumps({"schema_version": 1, "default": {"correct": "4", "wrong": "-1"}}),
        )
        await conn.execute(
            text(
                "INSERT INTO catalogue.exam_sections (pattern_id, code, name_en, sort_order) "
                "VALUES (:p, 'A', 'Part A', 1)"
            ),
            {"p": pattern},
        )
    listed = await client.get(f"/api/v1/exams?q={slug}")
    assert [e["slug"] for e in listed.json()["data"]] == [slug]
    assert listed.json()["data"][0]["category"]["name_en"] == "Test category"
    assert (await client.get("/api/v1/exams?q=%25")).status_code == 200  # wildcards are escaped, not interpreted
    assert (await client.get("/api/v1/exams?support_level=UNKNOWN")).status_code == 422

    detail = (await client.get(f"/api/v1/exams/{slug}")).json()["data"]
    assert detail["published_questions"] == 3  # the blocked question is not counted
    assert detail["patterns"][0]["sections"][0]["code"] == "A"
    assert detail["patterns"][0]["marking_scheme"]["default"]["correct"] == "4"
    assert detail["coverage"] == {"papers": 1, "papers_not_computed": 1, "by_status": {}, "last_updated": None}
    assert detail["active_syllabus_id"] is None

    papers = (await client.get(f"/api/v1/exams/{slug}/papers")).json()
    assert [(p["year"], p["paper_code"], p["coverage"]) for p in papers["data"]] == [(2024, "P1", None)]
    assert problem_code(await client.get("/api/v1/exams/no-such-exam")) == "not_found"
    assert (await client.get("/api/v1/exams/Not_A_Slug")).status_code == 422


async def test_exam_list_pages(client: Api, owner_engine: AsyncEngine) -> None:
    async with owner_engine.begin() as conn:
        for _ in range(3):
            await make_world(conn)
    seen: list[str] = []
    cursor = None
    for _ in range(50):
        r = await client.get("/api/v1/exams?limit=2&sort=-support_level" + (f"&cursor={cursor}" if cursor else ""))
        seen += [e["slug"] for e in r.json()["data"]]
        cursor = r.json()["meta"]["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) >= 3


async def test_practice_check_scores_and_reveals_the_key(
    world: World, make_client: Any, client: Api, owner_engine: AsyncEngine
) -> None:
    qid = world.questions["public"]
    url = f"/api/v1/questions/{qid}/check"
    assert (await client.post(url, {"response": {"type": "MCQ", "option": "A"}})).status_code == 401
    student = await adult(make_client)
    right = await student.api.post(url, {"response": {"type": "MCQ", "option": "A"}})
    assert right.status_code == 200, right.text
    assert right.json()["data"] == {
        "result": "CORRECT",
        "correct": True,
        "marks_preview": None,  # the paper has no recorded pattern: no invented scheme
        "key": {"type": "MCQ", "correct": ["A"]},
        "key_kind": "OFFICIAL_FINAL",
    }
    assert right.headers["cache-control"] == "no-store"
    wrong = (await student.api.post(url, {"response": {"type": "MCQ", "option": "C"}})).json()["data"]
    assert (wrong["result"], wrong["correct"]) == ("WRONG", False)
    for bad in ({"type": "MCQ", "option": "Z"}, {"type": "NAT", "value": "1"}, {"nonsense": True}):
        r = await student.api.post(url, {"response": bad})
        assert (r.status_code, problem_code(r)) == (422, "invalid_response"), bad
    hidden = world.questions["unknown_rights"]
    assert problem_code(await student.api.post(f"/api/v1/questions/{hidden}/check", {"response": {}})) == "not_found"

    async with owner_engine.begin() as conn:
        pattern = await new_id(
            conn,
            "INSERT INTO catalogue.exam_patterns (exam_id, valid_from_year, duration_minutes, total_marks, "
            "official_marking_scheme, marking_scheme_schema_version, source_reference) VALUES (:e, 2020, 180, 300, "
            "CAST(:m AS jsonb), 1, 'Information bulletin') RETURNING id",
            e=world.exam,
            m=json.dumps({"schema_version": 1, "default": {"correct": "4", "wrong": "-1"}}),
        )
        await conn.execute(
            text("UPDATE catalogue.question_papers SET pattern_id = :p WHERE id = :q"), {"p": pattern, "q": world.paper}
        )
    marked = (await student.api.post(url, {"response": {"type": "MCQ", "option": "C"}})).json()["data"]
    assert marked["marks_preview"] == "-1"


async def test_public_content_is_unavailable_without_the_public_pool(app: Any, client: Api) -> None:
    db = app.state.db
    saved = db.public_sessionmaker
    db.public_sessionmaker = None
    try:
        r = await client.get("/api/v1/questions")
        assert (r.status_code, problem_code(r)) == (503, "public_content_unavailable")
    finally:
        db.public_sessionmaker = saved


async def test_public_pool_is_read_only(app: Any) -> None:
    from sqlalchemy.exc import DBAPIError

    async with app.state.db.public_sessionmaker() as session:
        with pytest.raises(DBAPIError, match="read-only transaction"):
            await session.execute(text("CREATE TEMP TABLE t (x int)"))
