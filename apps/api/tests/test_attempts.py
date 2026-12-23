import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from examverse.db import sessions
from examverse.models import Attempt
from tests.conftest import gate, new_student


async def _mock(client: AsyncClient, h: dict[str, str], **kw: Any) -> dict[str, Any]:
    exam = await gate(client)
    r = await client.post(
        "/api/v1/mocks", headers=h, json={"exam_id": exam["id"], "count": 6, "duration_minutes": 20} | kw
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def _start(client: AsyncClient, h: dict[str, str], mock_id: str) -> dict[str, Any]:
    r = await client.post(f"/api/v1/mocks/{mock_id}/attempts", headers=h)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _answer(q: dict[str, Any]) -> dict[str, Any]:
    if q["qtype"] == "NAT":
        return {"value": "1"}
    if q["qtype"] == "MSQ":
        return {"choices": [q["options"][0]["key"]]}
    return {"choice": q["options"][0]["key"]}


async def test_full_attempt_lifecycle(client: AsyncClient) -> None:
    h = await new_student(client)
    mock = await _mock(client, h)
    st = await _start(client, h, mock["id"])
    assert st["write_access"] and st["device_token"] and len(st["questions"]) == 6
    assert all("answer_spec" not in q for q in st["questions"])  # no keys during the attempt
    dev = {**h, "X-Device-Token": st["device_token"]}
    version = st["version"]
    for q in st["questions"][:4]:
        r = await client.put(
            f"/api/v1/attempts/{st['id']}/responses/{q['id']}",
            headers=dev,
            json={"answer": _answer(q), "base_version": version, "time_spent_ms": 4000},
        )
        assert r.status_code == 200, r.text
        version = r.json()["version"]

    # Refresh recovery: the server copy has every acknowledged answer.
    again = (await client.get(f"/api/v1/attempts/{st['id']}", headers=dev)).json()
    assert len(again["responses"]) == 4 and again["write_access"] and again["version"] == version
    assert (await client.get(f"/api/v1/attempts/{st['id']}/result", headers=h)).status_code == 409

    first = (await client.post(f"/api/v1/attempts/{st['id']}/submit", headers=dev)).json()
    second = (await client.post(f"/api/v1/attempts/{st['id']}/submit", headers=dev)).json()
    assert first["score"] == second["score"] and first["submitted_at"] == second["submitted_at"]
    assert first["correct"] + first["incorrect"] + first["unattempted"] == 6 and first["unattempted"] >= 2
    assert all(q["question"]["answer_spec"] for q in first["questions"])  # keys after submission
    late = await client.put(
        f"/api/v1/attempts/{st['id']}/responses/{st['questions'][5]['id']}",
        headers=dev,
        json={"answer": _answer(st["questions"][5]), "base_version": second and version},
    )
    assert late.status_code == 409


async def test_stale_version_and_idempotent_retry(client: AsyncClient) -> None:
    h = await new_student(client)
    st = await _start(client, h, (await _mock(client, h))["id"])
    dev = {**h, "X-Device-Token": st["device_token"], "Idempotency-Key": f"k-{uuid.uuid4()}"}
    q = st["questions"][0]
    url = f"/api/v1/attempts/{st['id']}/responses/{q['id']}"
    r1 = await client.put(url, headers=dev, json={"answer": _answer(q), "base_version": st["version"]})
    r2 = await client.put(url, headers=dev, json={"answer": _answer(q), "base_version": st["version"]})
    assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json()  # replayed, not applied twice
    dev.pop("Idempotency-Key")
    stale = await client.put(url, headers=dev, json={"answer": None, "base_version": st["version"]})
    assert stale.status_code == 409 and stale.json()["version"] == r1.json()["version"]


async def test_second_device_must_take_over(client: AsyncClient) -> None:
    h = await new_student(client)
    mock = await _mock(client, h)
    first = await _start(client, h, mock["id"])
    other = (await client.post(f"/api/v1/mocks/{mock['id']}/attempts", headers=h)).json()
    assert other["id"] == first["id"] and not other["write_access"] and other["device_token"] is None
    took = (await client.post(f"/api/v1/attempts/{first['id']}/takeover", headers=h)).json()
    q = first["questions"][0]
    old = await client.put(
        f"/api/v1/attempts/{first['id']}/responses/{q['id']}",
        headers={**h, "X-Device-Token": first["device_token"]},
        json={"answer": _answer(q), "base_version": took["version"]},
    )
    assert old.status_code == 409 and old.json()["title"] == "Another device has this attempt"
    new = await client.put(
        f"/api/v1/attempts/{first['id']}/responses/{q['id']}",
        headers={**h, "X-Device-Token": took["device_token"]},
        json={"answer": _answer(q), "base_version": took["version"]},
    )
    assert new.status_code == 200


async def test_server_auto_submits_after_the_deadline(client: AsyncClient) -> None:
    h = await new_student(client)
    st = await _start(client, h, (await _mock(client, h))["id"])
    dev = {**h, "X-Device-Token": st["device_token"]}
    q = st["questions"][0]
    r = await client.put(
        f"/api/v1/attempts/{st['id']}/responses/{q['id']}",
        headers=dev,
        json={"answer": _answer(q), "base_version": st["version"]},
    )
    async with sessions()() as s:
        await s.execute(
            update(Attempt)
            .where(Attempt.id == uuid.UUID(st["id"]))
            .values(deadline=datetime.now(UTC) - timedelta(minutes=5))
        )
        await s.commit()
    res = (await client.get(f"/api/v1/attempts/{st['id']}/result", headers=h)).json()
    assert res["auto_submitted"] is True
    assert res["unattempted"] == 5  # the one acknowledged answer was kept and scored
    late = await client.put(
        f"/api/v1/attempts/{st['id']}/responses/{q['id']}",
        headers=dev,
        json={"answer": None, "base_version": r.json()["version"]},
    )
    assert late.status_code == 409


async def test_others_cannot_see_an_attempt(client: AsyncClient) -> None:
    h1, h2 = await new_student(client), await new_student(client)
    st = await _start(client, h1, (await _mock(client, h1))["id"])
    assert (await client.get(f"/api/v1/attempts/{st['id']}", headers=h2)).status_code == 404
    assert (await client.post(f"/api/v1/mocks/{st['mock_id']}/attempts", headers=h2)).status_code == 404


async def test_full_paper_and_filters(client: AsyncClient) -> None:
    h = await new_student(client)
    exam = await gate(client)
    paper = next(p for p in exam["paper_list"] if p["year"] == 2022)
    mock = await _mock(client, h, paper_id=paper["id"])
    assert mock["question_count"] == 12 and "Demo paper 2022" in mock["title"]
    repeats = await _mock(client, h, repeats_only=True, count=50)
    assert 0 < repeats["question_count"] < 20
    nat = await _mock(client, h, qtypes=["NAT"], count=50)
    st = await _start(client, h, nat["id"])
    assert {q["qtype"] for q in st["questions"]} == {"NAT"}
    r = await client.post("/api/v1/mocks", headers=h, json={"exam_id": exam["id"], "year_from": 1990, "year_to": 1991})
    assert r.status_code == 422


async def test_scoring_uses_the_key(client: AsyncClient) -> None:
    """Answer every question correctly using the key from the practice checker."""
    h = await new_student(client)
    exam = await gate(client)
    paper = next(p for p in exam["paper_list"] if p["year"] == 2023)
    st = await _start(client, h, (await _mock(client, h, paper_id=paper["id"], negative_marking=True))["id"])
    dev = {**h, "X-Device-Token": st["device_token"]}
    version, expected = st["version"], 0.0
    for q in st["questions"]:
        probe = (
            {"value": "0"} if q["qtype"] == "NAT" else ({"choices": ["A"]} if q["qtype"] == "MSQ" else {"choice": "A"})
        )
        key = (await client.post(f"/api/v1/questions/{q['id']}/check", json={"answer": probe})).json()["answer_spec"]
        ans = (
            {"value": key["min"]}
            if key["type"] == "NAT"
            else ({"choices": key["correct"]} if key["type"] == "MSQ" else {"choice": key["correct"]})
        )
        r = await client.put(
            f"/api/v1/attempts/{st['id']}/responses/{q['id']}",
            headers=dev,
            json={"answer": ans, "base_version": version},
        )
        version = r.json()["version"]
        expected += float(q["marks"])
    res = (await client.post(f"/api/v1/attempts/{st['id']}/submit", headers=dev)).json()
    assert float(res["score"]) == expected == float(res["max_score"]) and res["accuracy"] == 1.0
