"""Staff content APIs (M2 step 4): catalogue, syllabus, rights register and the question publication workflow, end
to end over HTTP. Proves: nothing becomes public without cleared rights and an approval by someone other than the
author; content managers cannot make rights decisions; published content is frozen; takedown hides content at once;
writes are versioned, idempotent and audited; coverage is counted from verified records only."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Account, Api, problem_code, staff

pytestmark = pytest.mark.integration

MCQ_SPEC = {"type": "MCQ", "option_labels": ["A", "B", "C", "D"]}
OPTIONS = [{"label": label, "body_markdown": f"Option {label}"} for label in "ABCD"]


@dataclass
class Team:
    cm: Account
    qr: Account
    admin: Account


@pytest.fixture
async def team(make_client: Any, owner_engine: AsyncEngine) -> Team:
    return Team(
        cm=await staff(make_client, owner_engine, "CONTENT_MANAGER"),
        qr=await staff(make_client, owner_engine, "QUESTION_REVIEWER"),
        admin=await staff(make_client, owner_engine, "ADMIN"),
    )


def _data(r: httpx.Response, status: int = 200) -> Any:
    assert r.status_code == status, r.text
    return r.json()["data"]


def _slug() -> str:
    return f"t-{uuid.uuid4().hex[:12]}"


async def _exam(api: Api, *, expected: int | None = 2) -> tuple[str, str, str]:
    """A category, an exam and one paper; returns (exam_id, exam_slug, paper_id)."""
    cat = _data(await api.post("/api/v1/admin/exam-categories", {"slug": _slug(), "name_en": "Test category"}), 201)
    slug = _slug()
    exam = _data(
        await api.post(
            "/api/v1/admin/exams",
            {
                "category_id": cat["id"],
                "slug": slug,
                "name_en": "Test exam",
                "short_name": "TE",
                "conducting_body": "Test body",
            },
        ),
        201,
    )
    paper = _data(
        await api.post(
            "/api/v1/admin/papers",
            {"exam_id": exam["id"], "year": 2024, "paper_code": "P1", "expected_question_count": expected},
        ),
        201,
    )
    return exam["id"], slug, paper["id"]


async def _source(api: Api) -> dict[str, Any]:
    return _data(  # type: ignore[no-any-return]
        await api.post("/api/v1/admin/sources", {"source_kind": "EXAM_AUTHORITY", "name": "Test exam authority"}), 201
    )


async def _clear(cm: Account, admin: Account, source_id: str) -> int:
    """RIGHTS_UNKNOWN -> PRIVATE_PROCESSING_ONLY (content manager) -> OFFICIAL_PERMISSION_VERIFIED (admin)."""
    s = _data(
        await cm.api.post(
            f"/api/v1/admin/sources/{source_id}/status",
            {"version": 1, "to": "PRIVATE_PROCESSING_ONLY", "reason": "processing allowed"},
        )
    )
    s = _data(
        await admin.api.post(
            f"/api/v1/admin/sources/{source_id}/status",
            {
                "version": s["version"],
                "to": "OFFICIAL_PERMISSION_VERIFIED",
                "reason": "written permission received",
                "permission_document_key": "rights/permissions/test-letter.pdf",
                "grant": {"allows_public_display": True, "geographic_scope": ["IN"]},
            },
        )
    )
    return int(s["version"])


def _question(exam_id: str, paper_id: str, number: str = "1", **content: Any) -> dict[str, Any]:
    return {
        "exam_id": exam_id,
        "paper_id": paper_id,
        "question_number": number,
        "question_type": "MCQ",
        "origin": "OFFICIAL_PYQ",
        "content": {
            "original_language": "en",
            "stem_markdown": f"Test stem {number}",
            "answer_spec": MCQ_SPEC,
            "options": OPTIONS,
            "key": {"key_kind": "OFFICIAL_FINAL", "answer_value": {"type": "MCQ", "correct": ["B"]}},
            **content,
        },
    }


async def _version(api: Api, qid: str) -> int:
    return int(_data(await api.get(f"/api/v1/admin/questions/{qid}"))["version"])


async def _act(api: Api, qid: str, action: str, reason: str | None = None) -> httpx.Response:
    body: dict[str, Any] = {"version": await _version(api, qid)}
    if reason:
        body["reason"] = reason
    return await api.post(f"/api/v1/admin/questions/{qid}/{action}", body)


async def _audit(owner_engine: AsyncEngine, entity_id: str) -> list[str]:
    async with owner_engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT action FROM platform.audit_logs WHERE entity_id = :e ORDER BY seq"),
            {"e": uuid.UUID(entity_id)},
        )
        return [r[0] for r in rows]


async def test_publication_needs_cleared_rights_and_an_independent_reviewer(
    team: Team, client: Api, owner_engine: AsyncEngine
) -> None:
    exam_id, slug, paper_id = await _exam(team.cm.api)
    source = await _source(team.cm.api)
    q = _data(await team.cm.api.post("/api/v1/admin/questions", _question(exam_id, paper_id)), 201)
    qid = q["id"]
    _data(
        await team.cm.api.put(
            f"/api/v1/admin/questions/{qid}/sources",
            {
                "version": await _version(team.cm.api, qid),
                "links": [{"source_id": source["id"], "contribution": "STEM"}],
            },
        )
    )

    # Drafts cannot skip review; the author cannot approve their own version, even as an admin.
    assert problem_code(await _act(team.admin.api, qid, "publish")) == "invalid_transition"
    _data(await _act(team.cm.api, qid, "submit"))
    own = await team.admin.api.post(
        "/api/v1/admin/questions", _question(exam_id, paper_id, "2")
    )  # admin-authored question
    own_id = _data(own, 201)["id"]
    _data(await _act(team.admin.api, own_id, "submit"))
    r = await _act(team.admin.api, own_id, "approve")
    assert r.status_code == 403 and problem_code(r) == "own_work"

    _data(await _act(team.qr.api, qid, "approve"))

    # Approved but the source is still RIGHTS_UNKNOWN: refused, and nothing is public.
    r = await _act(team.admin.api, qid, "publish")
    assert r.status_code == 409 and problem_code(r) == "rights_not_cleared"
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 404

    await _clear(team.cm, team.admin, source["id"])
    _data(await _act(team.admin.api, qid, "publish"))
    public = _data(await client.get(f"/api/v1/questions/{qid}"))
    assert public["stem_markdown"] == "Test stem 1" and "answer_value" not in str(public)
    listed = _data(await client.get(f"/api/v1/questions?exam={slug}"))
    assert [x["id"] for x in listed] == [qid]

    # Published content is frozen: edits need a withdrawal first, and the published version row is locked.
    r = await team.cm.api.patch(
        f"/api/v1/admin/questions/{qid}", {"version": await _version(team.cm.api, qid), "paper_id": paper_id}
    )
    assert r.status_code == 409 and problem_code(r) == "withdraw_first"
    detail = _data(await team.cm.api.get(f"/api/v1/admin/questions/{qid}"))
    assert detail["current"]["is_locked"] is True and detail["current"]["key"]["answer_value"]["correct"] == ["B"]

    r = await _act(team.admin.api, qid, "withdraw")
    assert r.status_code == 422 and problem_code(r) == "reason_required"
    _data(await _act(team.admin.api, qid, "withdraw", "error found in option C"))
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 404

    assert await _audit(owner_engine, qid) == [
        "questions.create",
        "questions.sources_set",
        "questions.submit",
        "questions.approve",
        "questions.publish",
        "questions.withdraw",
    ]


async def test_editing_after_withdrawal_creates_a_new_version_that_needs_review(team: Team, client: Api) -> None:
    exam_id, _, paper_id = await _exam(team.cm.api)
    source = await _source(team.cm.api)
    await _clear(team.cm, team.admin, source["id"])
    qid = _data(await team.cm.api.post("/api/v1/admin/questions", _question(exam_id, paper_id)), 201)["id"]
    links = [{"source_id": source["id"], "contribution": "STEM"}]
    _data(
        await team.cm.api.put(
            f"/api/v1/admin/questions/{qid}/sources", {"version": await _version(team.cm.api, qid), "links": links}
        )
    )
    for actor, action in ((team.cm, "submit"), (team.qr, "approve"), (team.admin, "publish")):
        _data(await _act(actor.api, qid, action))
    _data(await _act(team.admin.api, qid, "withdraw", "typo in stem"))

    v = await _version(team.cm.api, qid)
    body = _question(exam_id, paper_id, stem_markdown="Corrected stem", change_reason="typo")
    patch = {k: body[k] for k in ("paper_id", "question_number")} | {"version": v, "content": body["content"]}
    _data(await team.cm.api.patch(f"/api/v1/admin/questions/{qid}", patch))
    detail = _data(await team.cm.api.get(f"/api/v1/admin/questions/{qid}"))
    assert detail["publication_status"] == "DRAFT" and detail["verification_status"] == "UNVERIFIED"
    assert detail["current"]["version_no"] == 2 and detail["current"]["is_locked"] is False
    assert detail["published_version_id"] != detail["current_version_id"]

    # A stale version number changes nothing.
    r = await team.cm.api.patch(f"/api/v1/admin/questions/{qid}", {**patch, "version": v})
    assert r.status_code == 409 and problem_code(r) == "version_conflict"

    for actor, action in ((team.cm, "submit"), (team.qr, "approve"), (team.admin, "publish")):
        _data(await _act(actor.api, qid, action))
    public = _data(await client.get(f"/api/v1/questions/{qid}"))
    assert public["stem_markdown"] == "Corrected stem" and public["version_no"] == 2


async def test_takedown_of_a_source_hides_its_questions_at_once(team: Team, client: Api) -> None:
    exam_id, _s, paper_id = await _exam(team.cm.api)
    source = await _source(team.cm.api)
    version = await _clear(team.cm, team.admin, source["id"])
    qid = _data(await team.cm.api.post("/api/v1/admin/questions", _question(exam_id, paper_id)), 201)["id"]
    links = [{"source_id": source["id"], "contribution": "STEM"}]
    _data(
        await team.cm.api.put(
            f"/api/v1/admin/questions/{qid}/sources", {"version": await _version(team.cm.api, qid), "links": links}
        )
    )
    for actor, action in ((team.cm, "submit"), (team.qr, "approve"), (team.admin, "publish")):
        _data(await _act(actor.api, qid, action))
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 200

    # Content managers cannot take down (or clear) rights; admins can.
    move = {"version": version, "to": "TAKEDOWN_PENDING", "reason": "complaint received"}
    r = await team.cm.api.post(f"/api/v1/admin/sources/{source['id']}/status", move)
    assert r.status_code == 403
    s = _data(await team.admin.api.post(f"/api/v1/admin/sources/{source['id']}/status", move))
    assert s["version"] == version + 1
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 404
    detail = _data(await team.admin.api.get(f"/api/v1/admin/sources/{source['id']}"))
    assert detail["rights_status"] == "TAKEDOWN_PENDING" and detail["allows_public_display"] is False


async def test_rights_decisions_need_an_admin_evidence_and_a_valid_path(team: Team) -> None:
    source = await _source(team.cm.api)
    sid = source["id"]
    detail = _data(await team.cm.api.get(f"/api/v1/admin/sources/{sid}"))
    assert detail["rights_status"] == "RIGHTS_UNKNOWN" and detail["allows_public_display"] is False

    # Status cannot be set on creation or by a descriptive edit.
    r = await team.cm.api.post(
        "/api/v1/admin/sources", {"source_kind": "OTHER", "name": "x", "rights_status": "PUBLIC_DOMAIN_VERIFIED"}
    )
    assert r.status_code == 422
    r = await team.cm.api.post("/api/v1/admin/sources", {"source_kind": "STUDENT_UPLOAD", "name": "x"})
    assert r.status_code == 422

    grant = {"allows_public_display": True, "geographic_scope": ["IN"]}
    # Straight from unknown to verified is not a valid path, even for an admin.
    r = await team.admin.api.post(
        f"/api/v1/admin/sources/{sid}/status",
        {
            "version": 1,
            "to": "PUBLIC_DOMAIN_VERIFIED",
            "reason": "old",
            "licence_url": "https://x.test",
            "grant": grant,
        },
    )
    assert r.status_code == 409 and problem_code(r) == "invalid_transition"
    _data(
        await team.cm.api.post(
            f"/api/v1/admin/sources/{sid}/status",
            {"version": 1, "to": "PRIVATE_PROCESSING_ONLY", "reason": "fine to process"},
        )
    )
    base = {"version": 2, "to": "OPEN_LICENSE_VERIFIED", "reason": "CC BY", "grant": grant}
    r = await team.cm.api.post(f"/api/v1/admin/sources/{sid}/status", {**base, "licence_url": "https://x.test"})
    assert r.status_code == 403
    r = await team.admin.api.post(f"/api/v1/admin/sources/{sid}/status", {**base, "licence_url": "https://x.test"})
    assert r.status_code == 422 and problem_code(r) == "evidence_required"
    evidence = {
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "licence_name": "CC BY",
        "licence_version": "4.0",
    }
    r = await team.admin.api.post(f"/api/v1/admin/sources/{sid}/status", {**base, **evidence, "grant": None})
    assert r.status_code == 422 and problem_code(r) == "grant_required"
    r = await team.admin.api.post(
        f"/api/v1/admin/sources/{sid}/status",
        {**base, **evidence, "grant": {**grant, "rights_expires_at": "2020-01-01T00:00:00Z"}},
    )
    assert r.status_code == 422 and problem_code(r) == "grant_expired"
    _data(await team.admin.api.post(f"/api/v1/admin/sources/{sid}/status", {**base, **evidence}))
    detail = _data(await team.admin.api.get(f"/api/v1/admin/sources/{sid}"))
    assert detail["rights_status"] == "OPEN_LICENSE_VERIFIED"
    assert detail["approved_by"] == team.admin.user_id and detail["geographic_scope"] == ["IN"]

    r = await team.qr.api.get("/api/v1/admin/sources")  # reviewers do not manage the rights register
    assert r.status_code == 403


async def test_answer_spec_options_and_key_are_validated(team: Team) -> None:
    exam_id, _s, paper_id = await _exam(team.cm.api)
    url = "/api/v1/admin/questions"
    r = await team.cm.api.post(url, _question(exam_id, paper_id, options=OPTIONS[:3]))
    assert r.status_code == 422 and problem_code(r) == "invalid_options"
    r = await team.cm.api.post(
        url, _question(exam_id, paper_id, key={"key_kind": "EXPERT", "answer_value": {"type": "MCQ", "correct": ["E"]}})
    )
    assert r.status_code == 422 and problem_code(r) == "invalid_answer_spec"
    r = await team.cm.api.post(
        url, _question(exam_id, paper_id, answer_spec={"type": "NAT", "value_kind": "INTEGER"}, options=[])
    )
    assert r.status_code == 422 and problem_code(r) == "invalid_answer_spec"
    ai = {**_question(exam_id, paper_id), "origin": "AI_GENERATED"}
    assert (await team.cm.api.post(url, ai)).status_code == 422
    no_paper = {**_question(exam_id, paper_id), "paper_id": None, "question_number": None}
    r = await team.cm.api.post(url, no_paper)
    assert r.status_code == 422 and problem_code(r) == "invalid_paper"
    _data(await team.cm.api.post(url, _question(exam_id, paper_id)), 201)
    r = await team.cm.api.post(url, _question(exam_id, paper_id))  # same paper and number
    assert r.status_code == 409 and problem_code(r) == "conflict"


async def test_creates_are_idempotent(team: Team, owner_engine: AsyncEngine) -> None:
    exam_id, _s, paper_id = await _exam(team.cm.api)
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    body = _question(exam_id, paper_id)
    first = _data(await team.cm.api.post("/api/v1/admin/questions", body, headers=headers), 201)
    again = _data(await team.cm.api.post("/api/v1/admin/questions", body, headers=headers), 201)
    assert first == again
    async with owner_engine.connect() as conn:
        count = (
            await conn.execute(
                text("SELECT count(*) FROM questions.questions WHERE paper_id = :p"), {"p": uuid.UUID(paper_id)}
            )
        ).scalar_one()
    assert count == 1


async def test_syllabus_lifecycle_and_topic_tags(team: Team) -> None:
    exam_id, _s, paper_id = await _exam(team.cm.api)
    syl = _data(
        await team.cm.api.post(
            "/api/v1/admin/syllabi",
            {"slug": _slug(), "title": "Test syllabus", "effective_from_year": 2024, "source_reference": "Test notice"},
        ),
        201,
    )
    sid = syl["id"]
    r = await team.cm.api.post(f"/api/v1/admin/syllabi/{sid}/status", {"version": 1, "to": "ACTIVE"})
    assert r.status_code == 409 and problem_code(r) == "syllabus_empty"
    subject = _data(
        await team.cm.api.post(
            f"/api/v1/admin/syllabi/{sid}/nodes", {"node_type": "SUBJECT", "code": "physics", "name_en": "Physics"}
        ),
        201,
    )
    r = await team.cm.api.post(
        f"/api/v1/admin/syllabi/{sid}/nodes",
        {"node_type": "TOPIC", "parent_id": subject["id"], "code": "x", "name_en": "X"},
    )
    assert r.status_code == 422 and problem_code(r) == "invalid_parent"
    chapter = _data(
        await team.cm.api.post(
            f"/api/v1/admin/syllabi/{sid}/nodes",
            {"node_type": "CHAPTER", "parent_id": subject["id"], "code": "mechanics", "name_en": "Mechanics"},
        ),
        201,
    )
    qid = _data(await team.cm.api.post("/api/v1/admin/questions", _question(exam_id, paper_id)), 201)["id"]
    topics = {"version": 1, "topics": [{"node_type": "CHAPTER", "node_id": chapter["id"]}]}
    r = await team.qr.api.put(f"/api/v1/admin/questions/{qid}/topics", topics)
    assert r.status_code == 422 and problem_code(r) == "no_active_syllabus"

    r = await team.cm.api.put(f"/api/v1/admin/exams/{exam_id}/syllabus", {"syllabus_version_id": sid})
    assert r.status_code == 409 and problem_code(r) == "syllabus_not_active"
    _data(await team.cm.api.post(f"/api/v1/admin/syllabi/{sid}/status", {"version": 1, "to": "ACTIVE"}))
    _data(await team.cm.api.put(f"/api/v1/admin/exams/{exam_id}/syllabus", {"syllabus_version_id": sid}))

    # Active syllabi are frozen.
    r = await team.cm.api.post(
        f"/api/v1/admin/syllabi/{sid}/nodes", {"node_type": "SUBJECT", "code": "chemistry", "name_en": "Chemistry"}
    )
    assert r.status_code == 409 and problem_code(r) == "syllabus_frozen"

    _data(await team.qr.api.put(f"/api/v1/admin/questions/{qid}/topics", topics))
    detail = _data(await team.qr.api.get(f"/api/v1/admin/questions/{qid}"))
    assert detail["topics"] == [
        {"node_type": "CHAPTER", "node_id": chapter["id"], "weight": "1.000", "status": "APPROVED"}
    ]
    foreign = {"version": detail["version"], "topics": [{"node_type": "SUBJECT", "node_id": str(uuid.uuid4())}]}
    r = await team.qr.api.put(f"/api/v1/admin/questions/{qid}/topics", foreign)
    assert r.status_code == 422 and problem_code(r) == "invalid_topic"

    r = await team.cm.api.post(f"/api/v1/admin/syllabi/{sid}/status", {"version": 2, "to": "RETIRED"})
    assert r.status_code == 409 and problem_code(r) == "syllabus_in_use"


async def test_coverage_counts_only_verified_questions(team: Team, client: Api) -> None:
    exam_id, _, paper_id = await _exam(team.cm.api, expected=2)
    qids = [
        _data(await team.cm.api.post("/api/v1/admin/questions", _question(exam_id, paper_id, n)), 201)["id"]
        for n in ("1", "2")
    ]
    result = _data(await team.cm.api.post("/api/v1/admin/coverage/recompute", {"exam_id": exam_id}))
    assert result["by_status"] == {"UNDER_REVIEW": 1}

    for qid in qids:
        _data(await _act(team.cm.api, qid, "submit"))
        _data(await _act(team.qr.api, qid, "approve"))
    result = _data(await team.cm.api.post("/api/v1/admin/coverage/recompute", {"exam_id": exam_id}))
    assert result["by_status"] == {"VERIFIED": 1}
    papers = _data(await team.cm.api.get(f"/api/v1/admin/exams/{exam_id}/papers"))
    assert len(papers) == 1

    # New content needs a new review, so it stops counting as verified until approved again.
    edited = await team.cm.api.patch(
        f"/api/v1/admin/questions/{qids[0]}",
        {
            "version": await _version(team.cm.api, qids[0]),
            "paper_id": paper_id,
            "question_number": "1",
            "content": _question(exam_id, paper_id, "1", stem_markdown="Changed")["content"],
        },
    )
    _data(edited)
    result = _data(await team.cm.api.post("/api/v1/admin/coverage/recompute", {"exam_id": exam_id}))
    assert result["by_status"] == {"PARTIALLY_AVAILABLE": 1}


async def test_tables_are_cleaned_and_count_as_content_changes(
    team: Team, client: Api, owner_engine: AsyncEngine
) -> None:
    exam_id, _, paper_id = await _exam(team.cm.api)
    source = await _source(team.cm.api)
    await _clear(team.cm, team.admin, source["id"])
    qid = _data(await team.cm.api.post("/api/v1/admin/questions", _question(exam_id, paper_id)), 201)["id"]
    links = [{"source_id": source["id"], "contribution": "STEM"}]
    _data(
        await team.cm.api.put(
            f"/api/v1/admin/questions/{qid}/sources", {"version": await _version(team.cm.api, qid), "links": links}
        )
    )
    table = {
        "table_html": (
            '<table onclick="x"><tr><th scope="col">Gas</th></tr>'
            "<tr><td>H<sub>2</sub><script>1</script></td></tr></table>"
        ),
        "alt_text_en": "Table of gases",
    }
    r = await team.cm.api.post(
        f"/api/v1/admin/questions/{qid}/tables",
        {"version": await _version(team.cm.api, qid), "table_html": "hi", "alt_text_en": "x"},
    )
    assert r.status_code == 422 and problem_code(r) == "invalid_table"
    _data(
        await team.cm.api.post(
            f"/api/v1/admin/questions/{qid}/tables", {"version": await _version(team.cm.api, qid), **table}
        ),
        201,
    )
    for actor, action in ((team.cm, "submit"), (team.qr, "approve"), (team.admin, "publish")):
        _data(await _act(actor.api, qid, action))
    public = _data(await client.get(f"/api/v1/questions/{qid}"))
    assert public["assets"][0]["table_html"] == (
        '<table><tbody><tr><th scope="col">Gas</th></tr><tr><td>H<sub>2</sub></td></tr></tbody></table>'
    )

    # A published question's tables cannot change without a withdrawal (they are not versioned).
    r = await team.cm.api.post(
        f"/api/v1/admin/questions/{qid}/tables", {"version": await _version(team.cm.api, qid), **table}
    )
    assert r.status_code == 409 and problem_code(r) == "withdraw_first"

    # A row that reached the database without cleaning is still cleaned when shown.
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE questions.question_assets SET table_html = :h WHERE question_id = :q"),
            {"h": '<table><tr><td><img src=x onerror="alert(1)">1</td></tr></table>', "q": uuid.UUID(qid)},
        )
    public = _data(await client.get(f"/api/v1/questions/{qid}"))
    assert "onerror" not in public["assets"][0]["table_html"] and "<img" not in public["assets"][0]["table_html"]

    _data(await _act(team.admin.api, qid, "withdraw", "replace the table"))
    detail = _data(await team.cm.api.get(f"/api/v1/admin/questions/{qid}"))
    asset_id = detail["assets"][0]["id"]
    _data(
        await team.cm.api.post(
            f"/api/v1/admin/questions/{qid}/assets/{asset_id}/delete", {"version": detail["version"]}
        )
    )
    detail = _data(await team.cm.api.get(f"/api/v1/admin/questions/{qid}"))
    assert detail["assets"] == [] and detail["publication_status"] == "DRAFT"
