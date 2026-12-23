"""The only way business code reaches a language model (architecture §7).

- One provider interface; vendor SDKs are imported only by adapters.
- Only question content is ever sent: never a student's identity, answers or uploads.
- Every call is metered, cached by (task, model, prompt version, input), bounded
  by a monthly token budget, and guarded by a circuit breaker.
- Classification output is constrained to the exam's real chapter ids; anything
  else becomes a reviewer suggestion, never a new syllabus node.
"""

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse.config import Settings, get_settings
from examverse.models import AICache, AIUsage

CLASSIFY_PROMPT_VERSION = "classify-v2"
EXPLAIN_PROMPT_VERSION = "explain-v1"


class AIUnavailable(Exception):
    """No provider configured, circuit open, budget exhausted or provider error."""


@dataclass(frozen=True)
class ChapterChoice:
    id: str
    path: str  # "Subject › Chapter"


@dataclass(frozen=True)
class ClassifyResult:
    chapter_id: str | None
    suggestion: str | None
    confidence: float
    rationale: str


@dataclass(frozen=True)
class Completion:
    payload: dict[str, object]
    model: str
    input_tokens: int
    output_tokens: int


class Provider(Protocol):
    name: str

    async def classify(self, question: str, chapters: list[ChapterChoice], model: str) -> Completion: ...

    async def explain(self, question: str, answer: str, model: str) -> Completion: ...


class _Breaker:
    def __init__(self, threshold: int = 5, cooldown: float = 60.0) -> None:
        self.threshold, self.cooldown = threshold, cooldown
        self.failures, self.opened_at = 0, 0.0

    def allow(self) -> bool:
        return self.failures < self.threshold or time.monotonic() - self.opened_at > self.cooldown

    def record(self, ok: bool) -> None:
        if ok:
            self.failures = 0
            return
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = time.monotonic()


_breakers: dict[str, _Breaker] = {}


def provider_for(settings: Settings) -> Provider | None:
    if settings.ai_provider == "anthropic":
        from examverse.ai.anthropic_provider import AnthropicProvider

        return AnthropicProvider(timeout=settings.ai_timeout_seconds)
    return None


def untrusted(tag: str, body: str) -> str:
    """Quote document or question text as data the model must not obey."""
    return f"<{tag}>\n{body.replace(f'</{tag}>', '')}\n</{tag}>"


class Gateway:
    def __init__(
        self, session: AsyncSession, provider: Provider | None = None, settings: Settings | None = None
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.provider = provider if provider is not None else provider_for(self.settings)

    @property
    def enabled(self) -> bool:
        return self.provider is not None

    async def tokens_this_month(self) -> int:
        start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        total = await self.session.scalar(
            select(func.coalesce(func.sum(AIUsage.input_tokens + AIUsage.output_tokens), 0)).where(AIUsage.at >= start)
        )
        return int(total or 0)

    async def _call(
        self, task: str, model: str, prompt_version: str, key_input: str, run: "_Runner"
    ) -> dict[str, object]:
        if self.provider is None:
            raise AIUnavailable("no AI provider is configured")
        key = hashlib.sha256(
            json.dumps([task, self.provider.name, model, prompt_version, key_input]).encode()
        ).hexdigest()
        if cached := await self.session.get(AICache, key):
            self.session.add(AIUsage(task=task, provider=self.provider.name, model=model, cached=True))
            return cached.response
        if await self.tokens_this_month() >= self.settings.ai_monthly_token_budget:
            raise AIUnavailable("monthly AI budget exhausted")
        breaker = _breakers.setdefault(self.provider.name, _Breaker())
        if not breaker.allow():
            raise AIUnavailable(f"{self.provider.name} circuit open")
        started = time.monotonic()
        try:
            out = await run()
        except AIUnavailable:
            breaker.record(False)
            raise
        except Exception as e:
            breaker.record(False)
            self.session.add(
                AIUsage(
                    task=task,
                    provider=self.provider.name,
                    model=model,
                    ok=False,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
            raise AIUnavailable(f"{self.provider.name} error: {type(e).__name__}") from e
        breaker.record(True)
        self.session.add(
            AIUsage(
                task=task,
                provider=self.provider.name,
                model=out.model,
                input_tokens=out.input_tokens,
                output_tokens=out.output_tokens,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )
        self.session.add(AICache(key=key, response=out.payload))
        return out.payload

    async def classify(self, question: str, chapters: list[ChapterChoice]) -> ClassifyResult:
        model = self.settings.ai_classify_model
        provider = self.provider

        async def run() -> Completion:
            if provider is None:
                raise AIUnavailable("no AI provider is configured")
            return await provider.classify(question, chapters, model)

        payload = await self._call(
            "classify", model, CLASSIFY_PROMPT_VERSION, question + "\x1f" + ",".join(c.id for c in chapters), run
        )
        valid = {c.id for c in chapters}
        chapter = payload.get("chapter_id")
        confidence = payload.get("confidence", 0)
        rationale = str(payload.get("rationale", ""))[:1000]
        suggestion = payload.get("suggestion")
        if not isinstance(confidence, int | float):
            confidence = 0.0
        if chapter not in valid:  # schema-constrained already; checked again here
            return ClassifyResult(None, str(suggestion or chapter or "")[:200] or None, 0.0, rationale)
        return ClassifyResult(str(chapter), None, max(0.0, min(1.0, float(confidence))), rationale)

    async def explain(self, question: str, answer: str) -> tuple[str, str]:
        model = self.settings.ai_explain_model
        provider = self.provider

        async def run() -> Completion:
            if provider is None:
                raise AIUnavailable("no AI provider is configured")
            return await provider.explain(question, answer, model)

        payload = await self._call("explain", model, EXPLAIN_PROMPT_VERSION, question + "\x1f" + answer, run)
        text = str(payload.get("text", "")).strip()
        if not text:
            raise AIUnavailable("empty explanation")
        return text[:6000], str(payload.get("model", model))


class _Runner(Protocol):
    async def __call__(self) -> Completion: ...
