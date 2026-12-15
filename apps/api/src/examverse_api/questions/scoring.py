"""Deterministic scoring of one response against one key. Decimal arithmetic only, no I/O, no AI: the live exam path
(M6) and practice reveal (M2) share it.

`evaluate` says how right a response is; `score` applies a marking rule from data. DESCRIPTIVE answers come back
NEEDS_REVIEW with no marks (ADR-022). Bonus and dropped questions are decided by the attempt scorer, not here.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from examverse_api.questions import types as t
from examverse_api.questions.marking import MarkingRule

ZERO = Decimal(0)
ONE = Decimal(1)


class Result(StrEnum):
    CORRECT = "CORRECT"
    PARTIAL = "PARTIAL"
    WRONG = "WRONG"
    UNATTEMPTED = "UNATTEMPTED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass(frozen=True)
class Evaluation:
    result: Result
    right: int = 0  # parts answered right (options, pairs, cells, blanks)
    wrong: int = 0  # parts answered wrong
    total: int = 1  # parts in the key


@dataclass(frozen=True)
class Outcome:
    result: Result
    marks: Decimal


def parse_number(text: str) -> Decimal | None:
    """Student-typed number: plain decimal notation only (no exponents, no thousands separators)."""
    cleaned = text.strip().replace("−", "-")
    if not re.fullmatch(r"[+-]?(\d+(\.\d*)?|\.\d+)", cleaned):
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:  # pragma: no cover - the pattern already guarantees a valid literal
        return None


def numeric_matches(value: Decimal, rules: list[t.NumericRule]) -> bool:
    for rule in rules:
        if isinstance(rule, t.ExactRule) and value == Decimal(rule.value):
            return True
        if isinstance(rule, t.RangeRule) and Decimal(rule.min) <= value <= Decimal(rule.max):
            return True
        if isinstance(rule, t.AbsTolRule) and abs(value - Decimal(rule.value)) <= Decimal(rule.tol):
            return True
        if isinstance(rule, t.RelTolRule):
            target = Decimal(rule.value)
            if abs(value - target) <= Decimal(rule.tol) * abs(target):
                return True
    return False


def normalise_text(text: str, *, case_sensitive: bool) -> str:
    folded = " ".join(unicodedata.normalize("NFKC", text).split())
    return folded if case_sensitive else folded.casefold()


def _sets(chosen: set[object], correct: set[object]) -> Evaluation:
    right, wrong = len(chosen & correct), len(chosen - correct)
    if not chosen:
        return Evaluation(Result.UNATTEMPTED, total=len(correct))
    if right == len(correct) and wrong == 0:
        return Evaluation(Result.CORRECT, right, 0, len(correct))
    return Evaluation(Result.PARTIAL if right else Result.WRONG, right, wrong, len(correct))


def _pairs(mapping: dict[str, list[str]]) -> set[object]:
    return {(k, v) for k, vs in mapping.items() for v in vs}


def evaluate(spec: t.AnswerSpec, key: t.AnswerKey, response: t.Response | None) -> Evaluation:
    """Caller guarantees spec/key/response passed `validation` (same type, known labels); a mismatch raises."""
    if isinstance(spec, t.DescriptiveSpec):
        return Evaluation(Result.NEEDS_REVIEW if response is not None else Result.UNATTEMPTED)
    if response is None:
        return Evaluation(Result.UNATTEMPTED)
    if (
        isinstance(spec, t.PassageItemSpec | t.CaseStudyItemSpec)
        and isinstance(key, t.PassageItemKey | t.CaseStudyItemKey)
        and isinstance(response, t.PassageItemResponse | t.CaseStudyItemResponse)
    ):
        return evaluate(spec.inner, key.inner, response.inner)
    if isinstance(key, t.McqKey | t.AssertionReasonKey) and isinstance(
        response, t.McqResponse | t.AssertionReasonResponse
    ):
        return Evaluation(Result.CORRECT if response.option in key.correct else Result.WRONG)
    if isinstance(key, t.MsqKey) and isinstance(response, t.MsqResponse):
        return _sets(set(response.options), set(key.correct))
    if isinstance(key, t.NatKey) and isinstance(response, t.NatResponse) and isinstance(spec, t.NatSpec):
        value = parse_number(response.value)
        if value is None or (spec.value_kind == "INTEGER" and value != value.to_integral_value()):
            return Evaluation(Result.WRONG)
        return Evaluation(Result.CORRECT if numeric_matches(value, key.accepted) else Result.WRONG)
    if isinstance(key, t.MatchKey) and isinstance(response, t.MatchResponse):
        return _sets(_pairs(response.pairs), _pairs(key.pairs))
    if isinstance(key, t.MatrixMatchKey) and isinstance(response, t.MatrixMatchResponse):
        return _sets(_pairs(response.cells), _pairs(key.cells))
    if isinstance(key, t.FillBlankKey) and isinstance(response, t.FillBlankResponse):
        return _fill_blanks(key, response)
    if isinstance(key, t.TrueFalseKey) and isinstance(response, t.TrueFalseResponse):
        return Evaluation(Result.CORRECT if response.value is key.value else Result.WRONG)
    if isinstance(key, t.CodingKey) and isinstance(response, t.CodingResponse):
        return _coding(key, response)
    raise TypeError(f"{type(response).__name__} does not answer {type(key).__name__}")


def _fill_blanks(key: t.FillBlankKey, response: t.FillBlankResponse) -> Evaluation:
    answered = {k: v for k, v in response.blanks.items() if v.strip()}
    total = len(key.blanks)
    if not answered:
        return Evaluation(Result.UNATTEMPTED, total=total)
    right = sum(1 for blank_id, value in answered.items() if _blank_right(key.blanks[blank_id], value))
    if right == total:
        return Evaluation(Result.CORRECT, right, 0, total)
    return Evaluation(Result.PARTIAL if right else Result.WRONG, right, len(answered) - right, total)


def _coding(key: t.CodingKey, response: t.CodingResponse) -> Evaluation:
    if key.correct is not None:
        if response.option is None:
            return Evaluation(Result.UNATTEMPTED)
        return Evaluation(Result.CORRECT if response.option in key.correct else Result.WRONG)
    if response.output is None or not response.output.strip():
        # Code without a stated output cannot be checked: no code is ever executed (ADR-021).
        return Evaluation(Result.UNATTEMPTED if response.code is None else Result.NEEDS_REVIEW)
    expected = normalise_text(key.expected_output or "", case_sensitive=True)
    got = normalise_text(response.output, case_sensitive=True)
    return Evaluation(Result.CORRECT if got == expected else Result.WRONG)


def _blank_right(blank: t.BlankKey, value: str) -> bool:
    if isinstance(blank, t.TextBlankKey):
        got = normalise_text(value, case_sensitive=blank.case_sensitive)
        return any(got == normalise_text(a, case_sensitive=blank.case_sensitive) for a in blank.accepted)
    number = parse_number(value)
    return number is not None and numeric_matches(number, blank.accepted)


def apply_rule(evaluation: Evaluation, rule: MarkingRule) -> Outcome:
    correct, wrong, unattempted = Decimal(rule.correct), Decimal(rule.wrong), Decimal(rule.unattempted)
    match evaluation.result:
        case Result.CORRECT:
            return Outcome(Result.CORRECT, correct)
        case Result.UNATTEMPTED:
            return Outcome(Result.UNATTEMPTED, unattempted)
        case Result.NEEDS_REVIEW:
            return Outcome(Result.NEEDS_REVIEW, ZERO)
        case Result.WRONG:
            return Outcome(Result.WRONG, wrong)
    # PARTIAL
    partial = rule.partial
    if partial.mode == "PER_CORRECT_IF_NO_WRONG" and evaluation.wrong == 0:
        if partial.per_option is not None:
            return Outcome(Result.PARTIAL, Decimal(partial.per_option) * evaluation.right)
        return Outcome(Result.PARTIAL, correct * Decimal(evaluation.right) / Decimal(evaluation.total))
    if partial.mode == "PROPORTIONAL":
        share = max(ZERO, Decimal(evaluation.right - evaluation.wrong) / Decimal(evaluation.total))
        return Outcome(Result.PARTIAL, correct * share)
    return Outcome(Result.WRONG, wrong)


def score(spec: t.AnswerSpec, key: t.AnswerKey, response: t.Response | None, rule: MarkingRule) -> Outcome:
    return apply_rule(evaluate(spec, key, response), rule)
