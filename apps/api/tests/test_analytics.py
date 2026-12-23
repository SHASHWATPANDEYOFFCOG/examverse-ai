from httpx import AsyncClient

from tests.conftest import new_student


async def test_exam_analytics_report_completeness(client: AsyncClient) -> None:
    a = (await client.get("/api/v1/exams/gate-cse/analytics")).json()
    c = a["completeness"]
    assert c["papers_total"] == 4 and c["papers_verified"] == 3
    assert c["years_covered"] == [2022, 2023, 2024, 2025]
    assert c["questions"] >= 46 and c["questions_expected"] == 48
    assert a["exam"]["is_demo"] is True
    assert a["repetition"].get("EXACT", 0) >= 1 and a["repetition"].get("NEAR", 0) >= 4
    assert sum(x["questions"] for x in a["chapters"]) == c["questions_classified"]


async def test_empty_exam_is_flagged_insufficient(client: AsyncClient) -> None:
    a = (await client.get("/api/v1/exams/jee-main/analytics")).json()
    assert a["completeness"]["insufficient"] is True and a["completeness"]["questions"] == 0


async def test_student_analytics_after_an_attempt(client: AsyncClient) -> None:
    h = await new_student(client)
    exam = (await client.get("/api/v1/exams/gate-cse")).json()
    mock = (await client.post("/api/v1/mocks", headers=h, json={"exam_id": exam["id"], "count": 10})).json()
    st = (await client.post(f"/api/v1/mocks/{mock['id']}/attempts", headers=h)).json()
    await client.post(f"/api/v1/attempts/{st['id']}/submit", headers={**h, "X-Device-Token": st["device_token"]})
    me = (await client.get("/api/v1/me/analytics", headers=h)).json()
    assert len(me["attempts"]) == 1 and me["chapters"]
