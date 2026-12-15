"""API shapes for the public exam catalogue. Counts are computed, never entered: `questions_expected` is null until
staff record it, and coverage is reported only where it has been computed from verified records."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel


class CategoryOut(BaseModel):
    slug: str
    name_en: str
    name_hi: str | None


class ExamOut(BaseModel):
    id: uuid.UUID
    slug: str
    name_en: str
    name_hi: str | None
    short_name: str
    conducting_body: str
    official_url: str | None
    support_level: str
    languages: list[str]
    category: CategoryOut
    is_demo: bool


class SectionOut(BaseModel):
    code: str
    name_en: str
    name_hi: str | None
    question_count: int | None
    marks: Decimal | None
    time_limit_minutes: int | None


class PatternOut(BaseModel):
    id: uuid.UUID
    valid_from_year: int
    valid_to_year: int | None
    duration_minutes: int
    total_marks: Decimal
    marking_scheme: dict[str, Any]
    source_reference: str
    sections: list[SectionOut]


class CoverageSummaryOut(BaseModel):
    papers: int
    papers_not_computed: int
    by_status: dict[str, int]
    last_updated: datetime | None


class ExamDetailOut(ExamOut):
    description_md: str | None
    patterns: list[PatternOut]
    active_syllabus_id: uuid.UUID | None
    published_questions: int
    coverage: CoverageSummaryOut


class CoverageOut(BaseModel):
    status: str
    questions_expected: int | None
    questions_extracted: int
    questions_verified: int
    official_answers_count: int
    official_solutions_count: int
    missing_notes: str | None
    last_recomputed_at: datetime


class PaperOut(BaseModel):
    id: uuid.UUID
    year: int
    paper_code: str
    shift: str | None
    session: str | None
    set_label: str | None
    exam_date: date | None
    language: str
    expected_question_count: int | None
    official_key_status: str
    is_demo: bool
    coverage: CoverageOut | None  # null: not computed yet (shown as such, never estimated)
