"""Success envelope (API_DOCUMENTATION §0): `{"data": ..., "meta": {...}}`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Page(BaseModel):
    next_cursor: str | None = None
    has_more: bool = False


class Envelope[T](BaseModel):
    data: T
    meta: dict[str, Any] = Field(default_factory=dict)


class PagedEnvelope[T](BaseModel):
    data: list[T]
    meta: Page


def ok[T](data: T, **meta: Any) -> Envelope[T]:
    return Envelope[T](data=data, meta=meta)
