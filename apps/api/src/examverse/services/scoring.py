"""Deterministic scoring for every question type. No I/O, no AI."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

ZERO = Decimal(0)


@dataclass(frozen=True)
class Outcome:
    status: str  # correct, incorrect, unattempted
    marks: Decimal


def _num(v: Any) -> Decimal | None:
    try:
        d = Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def is_attempted(qtype: str, answer: dict[str, Any] | None) -> bool:
    if not answer:
        return False
    if qtype == "MCQ":
        return bool(answer.get("choice"))
    if qtype == "MSQ":
        return bool(answer.get("choices"))
    if qtype == "NAT":
        return str(answer.get("value", "")).strip() != ""
    return False


def is_correct(qtype: str, spec: dict[str, Any], answer: dict[str, Any]) -> bool:
    if qtype == "MCQ":
        return bool(answer.get("choice") == spec["correct"])
    if qtype == "MSQ":
        return set(answer.get("choices") or []) == set(spec["correct"])
    if qtype == "NAT":
        v = _num(answer.get("value"))
        lo, hi = _num(spec["min"]), _num(spec["max"])
        return v is not None and lo is not None and hi is not None and lo <= v <= hi
    raise ValueError(f"unknown question type {qtype}")


def score(
    qtype: str,
    spec: dict[str, Any],
    answer: dict[str, Any] | None,
    marks: Decimal,
    negative: Decimal,
    negative_marking: bool = True,
) -> Outcome:
    """GATE-style rules: MSQ needs the exact set (no partial credit); a wrong
    answer costs the question's negative marks when the mock applies them."""
    if not is_attempted(qtype, answer):
        return Outcome("unattempted", ZERO)
    assert answer is not None
    if is_correct(qtype, spec, answer):
        return Outcome("correct", marks)
    return Outcome("incorrect", -negative if negative_marking else ZERO)
