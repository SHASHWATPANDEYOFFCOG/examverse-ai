"""API shapes for questions. Public shapes carry the answer *spec* (what to render: option labels, NAT unit) and
never the key; the key appears only in `CheckOut`, after the student has answered."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from examverse_api.questions.models import QuestionAsset
from examverse_api.questions.sanitise import clean_table_html
from examverse_api.questions.scoring import Result


class PublicPaper(BaseModel):
    id: uuid.UUID
    year: int
    paper_code: str
    shift: str | None
    session: str | None
    set_label: str | None


class PublicOption(BaseModel):
    label: str
    side: str | None
    body_markdown: str


class PublicTranslation(BaseModel):
    language: str
    stem_markdown: str
    options_markdown: dict[str, Any]
    is_original: bool
    translation_origin: str


class PublicAsset(BaseModel):
    id: uuid.UUID
    kind: str
    alt_text_en: str
    alt_text_hi: str | None
    table_html: str | None  # allow-list sanitised on write and again here, on every read
    width_px: int | None
    height_px: int | None

    @classmethod
    def of(cls, a: QuestionAsset) -> PublicAsset:
        return cls(
            id=a.id,
            kind=a.kind,
            alt_text_en=a.alt_text_en,
            alt_text_hi=a.alt_text_hi,
            table_html=clean_table_html(a.table_html) if a.table_html is not None else None,
            width_px=a.width_px,
            height_px=a.height_px,
        )


class PublicPassage(BaseModel):
    id: uuid.UUID
    title: str | None
    body_markdown: str
    assets: list[PublicAsset]


class PublicTopic(BaseModel):
    node_type: str
    node_id: uuid.UUID


class PublicSourceOut(BaseModel):
    kind: str
    name: str
    attribution_text: str | None
    licence_name: str | None
    licence_url: str | None


class PublicQuestion(BaseModel):
    id: uuid.UUID
    exam_slug: str
    paper: PublicPaper | None
    question_number: str | None
    question_type: str
    origin: str = Field(description="OFFICIAL_PYQ, LICENSED, EXPERT_VERIFIED, AI_GENERATED; shown on every question")
    verification_status: str
    difficulty: str | None
    marks: Decimal | None
    negative_marks: Decimal | None
    presentation_tags: list[str]
    is_demo: bool = Field(description="Demo data: the page must show a visible 'Demo data' label")
    published_at: datetime | None
    version_no: int
    original_language: str
    stem_markdown: str
    answer_spec: dict[str, Any]
    options: list[PublicOption]
    translations: list[PublicTranslation]
    passage: PublicPassage | None
    assets: list[PublicAsset]
    topics: list[PublicTopic]
    sources: list[PublicSourceOut]


class CheckIn(BaseModel):
    response: dict[str, Any] = Field(description="A response for this question's type (ADR-039)")


class CheckOut(BaseModel):
    result: Result
    correct: bool
    marks_preview: Decimal | None = Field(description="From the paper's official marking scheme; null if not recorded")
    key: dict[str, Any]
    key_kind: str
