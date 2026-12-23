from typing import Any

import pytest

from examverse.ai.gateway import AIUnavailable, ChapterChoice, Completion, Gateway
from examverse.config import Settings
from examverse.db import sessions


class FakeProvider:
    name = "fake"

    def __init__(self, payload: dict[str, Any] | None = None, fail: bool = False) -> None:
        self.payload, self.fail, self.calls = payload or {}, fail, 0

    async def classify(self, question: str, chapters: list[ChapterChoice], model: str) -> Completion:
        self.calls += 1
        if self.fail:
            raise RuntimeError("provider down")
        return Completion(self.payload, model, 100, 20)

    async def explain(self, question: str, answer: str, model: str) -> Completion:
        self.calls += 1
        return Completion({"text": "Step 1 ..."}, model, 50, 50)


CHAPTERS = [ChapterChoice("c1", "OS › Deadlocks"), ChapterChoice("c2", "DB › SQL")]


async def test_invented_chapter_becomes_a_suggestion(database: None) -> None:
    async with sessions()() as s:
        gw = Gateway(
            s, FakeProvider({"chapter_id": "c99", "confidence": 0.99, "rationale": "r", "suggestion": "Quantum"})
        )
        r = await gw.classify("question text one", CHAPTERS)
        assert r.chapter_id is None and r.confidence == 0.0 and r.suggestion
        await s.rollback()


async def test_results_are_cached(database: None) -> None:
    async with sessions()() as s:
        p = FakeProvider({"chapter_id": "c1", "confidence": 0.8, "rationale": "r", "suggestion": ""})
        gw = Gateway(s, p)
        await gw.classify("question text two", CHAPTERS)
        await s.flush()
        r = await gw.classify("question text two", CHAPTERS)
        assert p.calls == 1 and r.chapter_id == "c1"
        await s.rollback()


async def test_budget_exhaustion_stops_calls(database: None) -> None:
    async with sessions()() as s:
        p = FakeProvider({"chapter_id": "c1", "confidence": 0.8, "rationale": "r", "suggestion": ""})
        gw = Gateway(s, p, Settings(ai_monthly_token_budget=0))
        with pytest.raises(AIUnavailable, match="budget"):
            await gw.classify("question text three", CHAPTERS)
        assert p.calls == 0
        await s.rollback()


async def test_provider_errors_open_the_breaker(database: None) -> None:
    async with sessions()() as s:
        p = FakeProvider(fail=True)
        p.name = "flaky"
        gw = Gateway(s, p)
        for i in range(5):
            with pytest.raises(AIUnavailable):
                await gw.classify(f"question {i} text", CHAPTERS)
        with pytest.raises(AIUnavailable, match="circuit open"):
            await gw.classify("question after", CHAPTERS)
        assert p.calls == 5
        await s.rollback()


def test_live_exam_path_never_imports_ai_or_documents() -> None:
    import ast
    import pathlib

    for mod in ("services/attempts.py", "services/scoring.py"):
        src = (pathlib.Path(__file__).parents[1] / "src/examverse" / mod).read_text()
        names = {n.module for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) and n.module}
        names |= {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) for a in n.names}
        assert not names & {"examverse.ai.gateway", "examverse.ai", "gateway", "documents", "similarity", "extract"}, (
            mod
        )
