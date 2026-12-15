"""Cross-checks that a key and a response fit the question they belong to. Shape is checked by the Pydantic types;
these checks need two objects (labels in the key exist in the spec, blank ids match, the inner type agrees).

Raise `SpecMismatch` with a message safe to show to staff (it names labels, never answer values beyond them).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import TypeAdapter

from examverse_api.questions import types as t


class SpecMismatch(ValueError):
    pass


SPEC = TypeAdapter[t.AnswerSpec](t.AnswerSpec)
KEY = TypeAdapter[t.AnswerKey](t.AnswerKey)
RESPONSE = TypeAdapter[t.Response](t.Response)


def parse_spec(data: Any) -> t.AnswerSpec:
    spec = SPEC.validate_python(data)
    check_spec(spec)
    return spec


def parse_key(spec: t.AnswerSpec, data: Any) -> t.AnswerKey:
    key = KEY.validate_python(data)
    check_key(spec, key)
    return key


def parse_response(spec: t.AnswerSpec, data: Any) -> t.Response:
    response = RESPONSE.validate_python(data)
    check_response(spec, response)
    return response


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SpecMismatch(message)


def _subset(values: list[str] | set[str], allowed: list[str], what: str) -> None:
    unknown = sorted(set(values) - set(allowed))
    _require(not unknown, f"unknown {what}: {', '.join(unknown)}")


def _same_type(spec: Any, other: Any) -> None:
    _require(spec.type == other.type, f"expected {spec.type}, got {other.type}")


def check_spec(spec: t.AnswerSpec) -> None:
    if isinstance(spec, t.MsqSpec):
        n = len(spec.option_labels)
        lo, hi = spec.min_select or 1, spec.max_select or n
        _require(lo <= hi <= n, "min_select and max_select must satisfy 1 <= min <= max <= number of options")
    elif isinstance(spec, t.FillBlankSpec):
        ids = [b.id for b in spec.blanks]
        _require(len(set(ids)) == len(ids), "blank ids must be unique")
    elif isinstance(spec, t.CodingSpec):
        if spec.mode == "CHOICE":
            labels = spec.option_labels or []
            _require(2 <= len(labels) <= 10 and len(set(labels)) == len(labels), "CHOICE needs 2-10 unique options")
        else:
            _require(spec.option_labels is None, "OUTPUT mode has no options")
    elif isinstance(spec, t.PassageItemSpec | t.CaseStudyItemSpec):
        check_spec(spec.inner)


def _check_rules(rules: list[t.NumericRule]) -> None:
    for rule in rules:
        if isinstance(rule, t.RangeRule):
            _require(Decimal(rule.min) <= Decimal(rule.max), "range min must not exceed max")
        elif isinstance(rule, t.AbsTolRule | t.RelTolRule):
            _require(Decimal(rule.tol) >= 0, "tolerance must not be negative")


def check_key(spec: t.AnswerSpec, key: t.AnswerKey) -> None:
    _same_type(spec, key)
    if isinstance(spec, t.McqSpec | t.AssertionReasonSpec | t.MsqSpec) and isinstance(
        key, t.McqKey | t.AssertionReasonKey | t.MsqKey
    ):
        _subset(key.correct, spec.option_labels, "option")
    elif isinstance(spec, t.NatSpec) and isinstance(key, t.NatKey):
        _check_rules(key.accepted)
        if spec.value_kind == "INTEGER":
            for rule in key.accepted:
                if isinstance(rule, t.ExactRule):
                    _require(Decimal(rule.value) == Decimal(rule.value).to_integral_value(), "INTEGER key not whole")
    elif isinstance(spec, t.MatchSpec) and isinstance(key, t.MatchKey):
        _subset(set(key.pairs), spec.left_labels, "left item")
        _subset({r for rs in key.pairs.values() for r in rs}, spec.right_labels, "right item")
        if spec.one_to_one:
            rights = [r for rs in key.pairs.values() for r in rs]
            _require(all(len(rs) == 1 for rs in key.pairs.values()), "one-to-one match pairs each item once")
            _require(len(set(rights)) == len(rights), "one-to-one match uses each right item once")
    elif isinstance(spec, t.MatrixMatchSpec) and isinstance(key, t.MatrixMatchKey):
        _subset(set(key.cells), spec.row_labels, "row")
        _subset({c for cs in key.cells.values() for c in cs}, spec.col_labels, "column")
    elif isinstance(spec, t.FillBlankSpec) and isinstance(key, t.FillBlankKey):
        kinds = {b.id: b.kind for b in spec.blanks}
        _require(set(key.blanks) == set(kinds), "the key must answer every blank and only those")
        for blank_id, blank in key.blanks.items():
            _require(blank.kind == kinds[blank_id], f"blank {blank_id} is {kinds[blank_id]}")
            if isinstance(blank, t.NumberBlankKey):
                _check_rules(blank.accepted)
    elif isinstance(spec, t.CodingSpec) and isinstance(key, t.CodingKey):
        if spec.mode == "CHOICE":
            _require(bool(key.correct) and key.expected_output is None, "CHOICE key lists correct options")
            _subset(key.correct or [], spec.option_labels or [], "option")
        else:
            _require(key.expected_output is not None and key.correct is None, "OUTPUT key states the output")
    elif isinstance(spec, t.PassageItemSpec | t.CaseStudyItemSpec) and isinstance(
        key, t.PassageItemKey | t.CaseStudyItemKey
    ):
        check_key(spec.inner, key.inner)


def check_response(spec: t.AnswerSpec, response: t.Response) -> None:
    _same_type(spec, response)
    if isinstance(spec, t.McqSpec | t.AssertionReasonSpec) and isinstance(
        response, t.McqResponse | t.AssertionReasonResponse
    ):
        _subset([response.option], spec.option_labels, "option")
    elif isinstance(spec, t.MsqSpec) and isinstance(response, t.MsqResponse):
        _subset(response.options, spec.option_labels, "option")
        _require(len(response.options) <= (spec.max_select or len(spec.option_labels)), "too many options chosen")
    elif isinstance(spec, t.MatchSpec) and isinstance(response, t.MatchResponse):
        _subset(set(response.pairs), spec.left_labels, "left item")
        _subset({r for rs in response.pairs.values() for r in rs}, spec.right_labels, "right item")
    elif isinstance(spec, t.MatrixMatchSpec) and isinstance(response, t.MatrixMatchResponse):
        _subset(set(response.cells), spec.row_labels, "row")
        _subset({c for cs in response.cells.values() for c in cs}, spec.col_labels, "column")
    elif isinstance(spec, t.FillBlankSpec) and isinstance(response, t.FillBlankResponse):
        _subset(set(response.blanks), [b.id for b in spec.blanks], "blank")
    elif isinstance(spec, t.CodingSpec) and isinstance(response, t.CodingResponse):
        if spec.mode == "CHOICE":
            _require(response.option is not None, "choose an option")
            _subset([response.option or ""], spec.option_labels or [], "option")
        if response.language is not None:
            _subset([response.language], spec.language_options, "language")
    elif isinstance(spec, t.PassageItemSpec | t.CaseStudyItemSpec) and isinstance(
        response, t.PassageItemResponse | t.CaseStudyItemResponse
    ):
        check_response(spec.inner, response.inner)
