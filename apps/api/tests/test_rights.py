import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select, update

from examverse.db import sessions
from examverse.models import AuditLog, Question, RightsStatus, Source
from tests.conftest import gate, login, new_student


async def _make_source(client: AsyncClient, admin: dict[str, str], rights: str, **extra: object) -> str:
    r = await client.post(
        "/api/v1/admin/sources",
        headers=admin,
        json={"name": f"Source {uuid.uuid4().hex[:6]}", "owner": "Owner", "rights_status": rights, **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]  # type: ignore[no-any-return]


async def _question(
    client: AsyncClient, reviewer: dict[str, str], exam_id: str, source: str, stem: str
) -> dict[str, object]:
    r = await client.post(
        "/api/v1/admin/questions",
        headers=reviewer,
        json={
            "exam_id": exam_id,
            "qtype": "MCQ",
            "stem": stem,
            "origin": "OFFICIAL_PYQ",
            "source_id": source,
            "options": [{"key": "A", "text": "Yes"}, {"key": "B", "text": "No"}],
            "answer_spec": {"type": "MCQ", "correct": "A"},
            "marks": 1,
            "negative_marks": "0.33",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def test_unknown_rights_can_never_be_published(client: AsyncClient) -> None:
    admin, reviewer = await login(client, "admin@examverse.dev"), await login(client, "reviewer@examverse.dev")
    exam = await gate(client)
    source = await _make_source(client, admin, "RIGHTS_UNKNOWN")
    q = await _question(
        client, reviewer, exam["id"], source, "Is a semaphore a synchronisation primitive in operating systems?"
    )
    chapter = exam["subjects"][4]["chapters"][0]["id"]
    r = await client.post(
        f"/api/v1/admin/questions/{q['id']}/approve", headers=reviewer, json={"chapter_ids": [chapter], "version": 1}
    )
    assert r.status_code == 409 and r.json()["title"] == "Rights not cleared"

    # Even if a row is forced to PUBLISHED, public paths still hide it.
    async with sessions()() as s:
        await s.execute(update(Question).where(Question.id == uuid.UUID(q["id"])).values(status="PUBLISHED"))
        await s.commit()
    assert (await client.get(f"/api/v1/questions/{q['id']}")).status_code == 404
    listing = (await client.get("/api/v1/exams/gate-cse/questions", params={"search": "semaphore"})).json()
    assert listing["total"] == 0


async def test_expired_or_revoked_rights_hide_content_immediately(client: AsyncClient) -> None:
    admin = await login(client, "admin@examverse.dev")
    listing = (await client.get("/api/v1/exams/gate-cse/questions", params={"limit": 1})).json()
    qid = listing["items"][0]["id"]
    async with sessions()() as s:
        q = await s.get(Question, uuid.UUID(qid))
        src = await s.get(Source, q.source_id)  # type: ignore[union-attr]
        sid, before = str(src.id), src.rights_status  # type: ignore[union-attr]
        src.expires_at = datetime.now(UTC) - timedelta(minutes=1)  # type: ignore[union-attr]
        await s.commit()
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 404
    async with sessions()() as s:
        await s.execute(update(Source).where(Source.id == uuid.UUID(sid)).values(expires_at=None))
        await s.commit()
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 200

    src_json = next(x for x in (await client.get("/api/v1/admin/sources", headers=admin)).json() if x["id"] == sid)
    payload = {k: src_json[k] for k in ("name", "owner", "url", "licence", "attribution", "expires_at", "evidence")}
    r = await client.put(
        f"/api/v1/admin/sources/{sid}", headers=admin, json=payload | {"rights_status": "TAKEDOWN_PENDING"}
    )
    assert r.status_code == 200
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 404
    await client.put(f"/api/v1/admin/sources/{sid}", headers=admin, json=payload | {"rights_status": before})
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 200


async def test_upheld_complaint_takes_the_question_down(client: AsyncClient) -> None:
    admin, reviewer = await login(client, "admin@examverse.dev"), await login(client, "reviewer@examverse.dev")
    exam = await gate(client)
    q = await _question(
        client,
        reviewer,
        exam["id"],
        await _make_source(client, admin, "OPEN_LICENSE_VERIFIED"),
        "Is the TLB a cache of page table entries used during address translation?",
    )
    chapter = exam["subjects"][4]["chapters"][1]["id"]
    assert (
        await client.post(
            f"/api/v1/admin/questions/{q['id']}/approve",
            headers=reviewer,
            json={"chapter_ids": [chapter], "version": 1},
        )
    ).status_code == 200
    assert (await client.get(f"/api/v1/questions/{q['id']}")).status_code == 200

    r = await client.post(
        "/api/v1/copyright/complaints",
        json={
            "complainant_name": "Rights Holder",
            "complainant_email": "holder@example.com",
            "content_url": f"https://examverse.example/questions/{q['id']}",
            "good_faith": True,
            "description": "This question reproduces text from my copyrighted workbook without permission.",
        },
    )
    cid = r.json()["id"]
    complaint = next(c for c in (await client.get("/api/v1/admin/complaints", headers=admin)).json() if c["id"] == cid)
    assert complaint["question_id"] == q["id"]
    r = await client.post(
        f"/api/v1/admin/complaints/{cid}", headers=admin, json={"uphold": True, "resolution": "Removed"}
    )
    assert r.json()["status"] == "UPHELD"
    assert (await client.get(f"/api/v1/questions/{q['id']}")).status_code == 404
    async with sessions()() as s:
        actions = set(await s.scalars(select(AuditLog.action).where(AuditLog.entity_id == q["id"])))
    assert {"question.published", "question.taken_down"} <= actions


async def test_audit_log_is_append_only(database: None) -> None:
    import pytest
    from sqlalchemy.exc import DBAPIError

    async with sessions()() as s:
        with pytest.raises(DBAPIError, match="append-only"):
            await s.execute(update(AuditLog).values(action="tampered"))
        await s.rollback()


async def test_public_listing_hides_keys(client: AsyncClient) -> None:
    page = (await client.get("/api/v1/exams/gate-cse/questions", params={"limit": 50})).json()
    assert page["total"] >= 40
    assert all("answer_spec" not in q for q in page["items"])
    detail = (await client.get(f"/api/v1/questions/{page['items'][0]['id']}")).json()
    assert detail["answer_spec"] is None and detail["solutions"] == []
    h = await new_student(client)
    assert (await client.put(f"/api/v1/questions/{page['items'][0]['id']}/bookmark", headers=h)).status_code == 204
    assert len((await client.get("/api/v1/me/bookmarks", headers=h)).json()) == 1
    assert RightsStatus.RIGHTS_UNKNOWN.value not in {q["source"] for q in page["items"]}
