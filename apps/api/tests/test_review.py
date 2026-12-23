from httpx import AsyncClient

from examverse.worker import drain
from tests.conftest import gate, login


async def test_new_question_is_classified_linked_and_reviewed(client: AsyncClient) -> None:
    reviewer = await login(client, "reviewer@examverse.dev")
    exam = await gate(client)
    sources = (await client.get("/api/v1/admin/sources", headers=reviewer)).json()
    demo = next(s for s in sources if s["rights_status"] == "ORIGINAL_CONTENT")
    stem = "How many usable host addresses does an IPv4 subnet with prefix /29 provide?"
    r = await client.post(
        "/api/v1/admin/questions",
        headers=reviewer,
        json={
            "exam_id": exam["id"],
            "qtype": "NAT",
            "stem": stem,
            "origin": "EXPERT",
            "source_id": demo["id"],
            "answer_spec": {"type": "NAT", "min": "6", "max": "6"},
            "marks": 1,
            "solution": "2^3 − 2 = 6.",
        },
    )
    assert r.status_code == 201
    qid = r.json()["id"]
    assert r.json()["status"] == "IN_REVIEW"
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 404  # not public before review

    await drain()
    item = next(
        i
        for i in (await client.get("/api/v1/admin/review", params={"limit": 50}, headers=reviewer)).json()
        if i["question"]["id"] == qid
    )
    chapters = {c["chapter_name"] for c in item["classifications"] if c["chapter_name"]}
    assert "IP Addressing" in chapters
    assert any(link["category"] == "NEAR" for link in item["links"])
    assert item["version"] == 1
    assert any(ch["name"] == "IP Addressing" for subj in item["syllabus"] for ch in subj["chapters"])

    ip = next(c["chapter_id"] for c in item["classifications"] if c["chapter_name"] == "IP Addressing")
    stale = await client.post(
        f"/api/v1/admin/questions/{qid}/approve", headers=reviewer, json={"chapter_ids": [ip], "version": 99}
    )
    assert stale.status_code == 409
    ok = await client.post(
        f"/api/v1/admin/questions/{qid}/approve",
        headers=reviewer,
        json={"chapter_ids": [ip], "version": item["version"]},
    )
    assert ok.status_code == 200 and ok.json()["status"] == "PUBLISHED" and ok.json()["chapters"] == ["IP Addressing"]
    assert (await client.get(f"/api/v1/questions/{qid}")).status_code == 200

    links = (await client.get("/api/v1/admin/links", headers=reviewer)).json()
    mine = next(link for link in links if qid in (link["a"]["id"], link["b"]["id"]))
    decided = await client.post(f"/api/v1/admin/links/{mine['id']}", headers=reviewer, json={"status": "CONFIRMED"})
    assert decided.json()["status"] == "CONFIRMED"
    detail = (await client.get(f"/api/v1/questions/{qid}")).json()
    assert detail["repeats"] >= 1 and detail["similar"]


async def test_chapter_must_belong_to_the_exam(client: AsyncClient) -> None:
    reviewer = await login(client, "reviewer@examverse.dev")
    queue = (await client.get("/api/v1/admin/review", headers=reviewer)).json()
    item = queue[0]
    jee = (await client.get("/api/v1/exams/jee-main")).json()
    foreign = jee["subjects"][0]["id"]  # a subject id is not a chapter of this exam
    r = await client.post(
        f"/api/v1/admin/questions/{item['question']['id']}/approve",
        headers=reviewer,
        json={"chapter_ids": [foreign], "version": 1},
    )
    assert r.status_code == 422
