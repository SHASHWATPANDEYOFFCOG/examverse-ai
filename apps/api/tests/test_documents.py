from httpx import AsyncClient

from examverse.worker import drain
from tests.conftest import gate, new_student

SHEET = """My revision sheet

1. Which of the following is NOT one of the four necessary conditions for a deadlock?
(A) Circular wait (B) Mutual exclusion (C) Hold and wait (D) Preemption
Answer: D

2. How many usable host addresses does an IPv4 subnet with prefix /25 provide?
Answer: 126

3. Which page replacement policy evicts the page that will not be used for the longest time in future?
(A) FIFO (B) LRU (C) Optimal (D) Clock
Answer: C

4. Describe the history of the printing press in two paragraphs, with examples.
"""


async def _upload(client: AsyncClient, h: dict[str, str], content: bytes, name: str = "sheet.txt") -> dict[str, object]:
    exam = await gate(client)
    r = await client.post(
        "/api/v1/documents", headers=h, data={"exam_id": exam["id"]}, files={"file": (name, content, "text/plain")}
    )
    return {**(r.json() if r.content else {}), "http": r.status_code}


async def test_document_matching_and_private_mock(client: AsyncClient) -> None:
    h = await new_student(client)
    up = await _upload(client, h, SHEET.encode())
    assert up["http"] == 202 and up["status"] == "QUEUED"
    await drain()
    doc = (await client.get(f"/api/v1/documents/{up['id']}", headers=h)).json()
    assert doc["status"] == "DONE"
    cats = {q["number"]: q["match_category"] for q in doc["questions"]}
    assert cats[1] == "EXACT" and cats[2] == "NEAR" and cats[4] == "NO_MATCH"
    assert cats[3] in ("CONCEPT", "RELATED")
    assert doc["questions"][0]["match"]["year"] == 2022
    assert [q["has_key"] for q in doc["questions"]] == [True, True, True, False]

    again = await _upload(client, h, SHEET.encode(), "copy.txt")
    assert again["id"] == up["id"]  # same bytes, same document

    r = await client.post(
        "/api/v1/mocks/from-document",
        headers=h,
        json={"document_id": up["id"], "include": ["EXACT", "NEAR", "UNMATCHED"]},
    )
    assert r.status_code == 201, r.text
    st = (await client.post(f"/api/v1/mocks/{r.json()['id']}/attempts", headers=h)).json()
    origins = [q["origin"] for q in st["questions"]]
    assert origins.count("PRIVATE_UPLOAD") >= 1 and len(origins) >= 3


async def test_private_documents_stay_private(client: AsyncClient) -> None:
    owner, other = await new_student(client), await new_student(client)
    up = await _upload(client, owner, SHEET.replace("revision", "private").encode())
    await drain()
    assert (await client.get(f"/api/v1/documents/{up['id']}", headers=other)).status_code == 404
    r = await client.post(
        "/api/v1/mocks/from-document", headers=other, json={"document_id": up["id"], "include": ["EXACT"]}
    )
    assert r.status_code == 404
    listing = (await client.get("/api/v1/exams/gate-cse/questions", params={"search": "printing press"})).json()
    assert listing["total"] == 0
    assert (await client.delete(f"/api/v1/documents/{up['id']}", headers=owner)).status_code == 204


async def test_rejects_unsupported_files(client: AsyncClient) -> None:
    h = await new_student(client)
    assert (await _upload(client, h, b"\x89PNG\r\n\x1a\n\x00\x00\x00", "scan.pdf"))["http"] == 415
    assert (await _upload(client, h, b""))["http"] == 422
    up = await _upload(client, h, b"No numbered questions in here at all.")
    await drain()
    doc = (await client.get(f"/api/v1/documents/{up['id']}", headers=h)).json()
    assert doc["status"] == "FAILED" and "numbered" in doc["error"]
