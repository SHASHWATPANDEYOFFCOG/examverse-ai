"""Question domain: store (JSON round trip), answer (response validation) and score for every question type, plus
marking schemes, the content hash and coverage. Pure functions, no database."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from examverse_api.catalogue.coverage import CoverageCounts, CoverageStatus, coverage_status
from examverse_api.questions import types as t
from examverse_api.questions.hashing import OptionText, content_hash, normalise_markdown
from examverse_api.questions.marking import MarkingRule, MarkingScheme, PartialRule
from examverse_api.questions.scoring import Result, evaluate, parse_number, score
from examverse_api.questions.validation import KEY, SPEC, SpecMismatch, parse_key, parse_response, parse_spec

ABCD = ["A", "B", "C", "D"]

# type -> (spec, key, a right response, a wrong response)
CASES: dict[str, tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]] = {
    "MCQ": (
        {"type": "MCQ", "option_labels": ABCD},
        {"type": "MCQ", "correct": ["B"]},
        {"type": "MCQ", "option": "B"},
        {"type": "MCQ", "option": "C"},
    ),
    "MSQ": (
        {"type": "MSQ", "option_labels": ABCD},
        {"type": "MSQ", "correct": ["A", "C"]},
        {"type": "MSQ", "options": ["C", "A"]},
        {"type": "MSQ", "options": ["B"]},
    ),
    "NAT": (
        {"type": "NAT", "value_kind": "DECIMAL", "decimals": 2},
        {"type": "NAT", "accepted": [{"kind": "RANGE", "min": "2.70", "max": "2.74"}]},
        {"type": "NAT", "value": " 2.72 "},
        {"type": "NAT", "value": "2.75"},
    ),
    "ASSERTION_REASON": (
        {"type": "ASSERTION_REASON", "option_labels": ["A", "B", "C", "D", "E"]},
        {"type": "ASSERTION_REASON", "correct": ["A"]},
        {"type": "ASSERTION_REASON", "option": "A"},
        {"type": "ASSERTION_REASON", "option": "E"},
    ),
    "MATCH": (
        {"type": "MATCH", "left_labels": ["P", "Q"], "right_labels": ["1", "2", "3"], "one_to_one": True},
        {"type": "MATCH", "pairs": {"P": ["2"], "Q": ["3"]}},
        {"type": "MATCH", "pairs": {"P": ["2"], "Q": ["3"]}},
        {"type": "MATCH", "pairs": {"P": ["1"], "Q": ["2"]}},
    ),
    "MATRIX_MATCH": (
        {"type": "MATRIX_MATCH", "row_labels": ["A", "B"], "col_labels": ["P", "Q", "R"]},
        {"type": "MATRIX_MATCH", "cells": {"A": ["P", "Q"], "B": ["R"]}},
        {"type": "MATRIX_MATCH", "cells": {"A": ["Q", "P"], "B": ["R"]}},
        {"type": "MATRIX_MATCH", "cells": {"A": ["R"]}},
    ),
    "PASSAGE_SET_ITEM": (
        {"type": "PASSAGE_SET_ITEM", "inner": {"type": "MCQ", "option_labels": ABCD}},
        {"type": "PASSAGE_SET_ITEM", "inner": {"type": "MCQ", "correct": ["D"]}},
        {"type": "PASSAGE_SET_ITEM", "inner": {"type": "MCQ", "option": "D"}},
        {"type": "PASSAGE_SET_ITEM", "inner": {"type": "MCQ", "option": "A"}},
    ),
    "CASE_STUDY_ITEM": (
        {"type": "CASE_STUDY_ITEM", "inner": {"type": "NAT", "value_kind": "INTEGER"}},
        {"type": "CASE_STUDY_ITEM", "inner": {"type": "NAT", "accepted": [{"kind": "EXACT", "value": "42"}]}},
        {"type": "CASE_STUDY_ITEM", "inner": {"type": "NAT", "value": "42"}},
        {"type": "CASE_STUDY_ITEM", "inner": {"type": "NAT", "value": "42.5"}},
    ),
    "FILL_BLANK": (
        {"type": "FILL_BLANK", "blanks": [{"id": "b1", "kind": "TEXT"}, {"id": "b2", "kind": "NUMBER"}]},
        {
            "type": "FILL_BLANK",
            "blanks": {
                "b1": {"kind": "TEXT", "accepted": ["Mitochondria"]},
                "b2": {"kind": "NUMBER", "accepted": [{"kind": "ABS_TOL", "value": "9.8", "tol": "0.05"}]},
            },
        },
        {"type": "FILL_BLANK", "blanks": {"b1": "  mitochondria ", "b2": "9.81"}},
        {"type": "FILL_BLANK", "blanks": {"b1": "ribosome", "b2": "10"}},
    ),
    "TRUE_FALSE": (
        {"type": "TRUE_FALSE"},
        {"type": "TRUE_FALSE", "value": False},
        {"type": "TRUE_FALSE", "value": False},
        {"type": "TRUE_FALSE", "value": True},
    ),
    "CODING": (
        {"type": "CODING", "mode": "OUTPUT", "language_options": ["python", "c++"]},
        {"type": "CODING", "expected_output": "3 5 8"},
        {"type": "CODING", "output": "3  5 8\n", "language": "python"},
        {"type": "CODING", "output": "3 5 9"},
    ),
}
RULE = MarkingRule(correct="4", wrong="-1")


def test_every_question_type_has_a_case() -> None:
    assert set(CASES) | {"DESCRIPTIVE"} == {qt.value for qt in t.QuestionType}


@pytest.mark.parametrize("qtype", sorted(CASES))
def test_store_round_trip(qtype: str) -> None:
    """What is written to the jsonb columns reads back as the same, re-validated object."""
    spec_data, key_data, *_ = CASES[qtype]
    spec = parse_spec(spec_data)
    key = parse_key(spec, key_data)
    stored_spec = json.loads(json.dumps(SPEC.dump_python(spec, mode="json")))
    stored_key = json.loads(json.dumps(KEY.dump_python(key, mode="json")))
    assert parse_spec(stored_spec) == spec
    assert parse_key(spec, stored_key) == key
    assert stored_spec["type"] == stored_key["type"] == qtype


@pytest.mark.parametrize("qtype", sorted(CASES))
def test_answer_and_score(qtype: str) -> None:
    spec_data, key_data, right_data, wrong_data = CASES[qtype]
    spec = parse_spec(spec_data)
    key = parse_key(spec, key_data)
    right, wrong = parse_response(spec, right_data), parse_response(spec, wrong_data)
    assert score(spec, key, right, RULE).result is Result.CORRECT
    assert score(spec, key, right, RULE).marks == Decimal(4)
    assert score(spec, key, wrong, RULE).result is Result.WRONG
    assert score(spec, key, wrong, RULE).marks == Decimal(-1)
    assert score(spec, key, None, RULE).result is Result.UNATTEMPTED
    assert score(spec, key, None, RULE).marks == Decimal(0)


def test_descriptive_is_stored_answered_and_left_for_review() -> None:
    spec = parse_spec({"type": "DESCRIPTIVE", "word_limit": 250})
    key = parse_key(spec, {"type": "DESCRIPTIVE", "model_answer_md": "Points a reviewer looks for."})
    answer = parse_response(spec, {"type": "DESCRIPTIVE", "text": "My answer."})
    outcome = score(spec, key, answer, RULE)
    assert (outcome.result, outcome.marks) == (Result.NEEDS_REVIEW, Decimal(0))
    assert score(spec, key, None, RULE).result is Result.UNATTEMPTED


@pytest.mark.parametrize(
    ("spec", "key", "message"),
    [
        ({"type": "MCQ", "option_labels": ABCD}, {"type": "MCQ", "correct": ["E"]}, "unknown option: E"),
        ({"type": "MCQ", "option_labels": ABCD}, {"type": "MSQ", "correct": ["A"]}, "expected MCQ"),
        (
            {"type": "MATCH", "left_labels": ["P", "Q"], "right_labels": ["1", "2"], "one_to_one": True},
            {"type": "MATCH", "pairs": {"P": ["1"], "Q": ["1"]}},
            "each right item once",
        ),
        (
            {"type": "MATCH", "left_labels": ["P", "Q"], "right_labels": ["1", "2"], "one_to_one": False},
            {"type": "MATCH", "pairs": {"R": ["1"]}},
            "unknown left item",
        ),
        (
            {"type": "MATRIX_MATCH", "row_labels": ["A", "B"], "col_labels": ["P", "Q"]},
            {"type": "MATRIX_MATCH", "cells": {"A": ["Z"]}},
            "unknown column",
        ),
        (
            {"type": "FILL_BLANK", "blanks": [{"id": "b1", "kind": "TEXT"}]},
            {"type": "FILL_BLANK", "blanks": {"b1": {"kind": "NUMBER", "accepted": [{"kind": "EXACT", "value": "1"}]}}},
            "blank b1 is TEXT",
        ),
        (
            {"type": "FILL_BLANK", "blanks": [{"id": "b1", "kind": "TEXT"}, {"id": "b2", "kind": "TEXT"}]},
            {"type": "FILL_BLANK", "blanks": {"b1": {"kind": "TEXT", "accepted": ["x"]}}},
            "every blank",
        ),
        (
            {"type": "NAT", "value_kind": "DECIMAL"},
            {"type": "NAT", "accepted": [{"kind": "RANGE", "min": "3", "max": "2"}]},
            "min must not exceed max",
        ),
        (
            {"type": "NAT", "value_kind": "DECIMAL"},
            {"type": "NAT", "accepted": [{"kind": "ABS_TOL", "value": "3", "tol": "-1"}]},
            "tolerance",
        ),
        (
            {"type": "NAT", "value_kind": "INTEGER"},
            {"type": "NAT", "accepted": [{"kind": "EXACT", "value": "2.5"}]},
            "not whole",
        ),
        (
            {"type": "CODING", "mode": "CHOICE", "option_labels": ["A", "B"]},
            {"type": "CODING", "expected_output": "x"},
            "CHOICE key",
        ),
        (
            {"type": "PASSAGE_SET_ITEM", "inner": {"type": "MCQ", "option_labels": ABCD}},
            {"type": "PASSAGE_SET_ITEM", "inner": {"type": "TRUE_FALSE", "value": True}},
            "expected MCQ",
        ),
    ],
)
def test_keys_that_do_not_fit_the_question_are_refused(spec: dict[str, Any], key: dict[str, Any], message: str) -> None:
    with pytest.raises(SpecMismatch, match=message):
        parse_key(parse_spec(spec), key)


@pytest.mark.parametrize(
    "spec",
    [
        {"type": "MCQ", "option_labels": ["A"]},  # fewer than two options
        {"type": "MCQ", "option_labels": ["A", "A"]},  # duplicate labels
        {"type": "MCQ", "option_labels": ["A", "B"], "extra": 1},  # unknown fields are refused
        {"type": "ESSAY"},  # unknown type
        {"type": "NAT", "value_kind": "FLOAT"},
        {
            "type": "PASSAGE_SET_ITEM",
            "inner": {"type": "CASE_STUDY_ITEM", "inner": {"type": "TRUE_FALSE"}},
        },  # no nesting
    ],
)
def test_malformed_specs_are_refused(spec: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SPEC.validate_python(spec)


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ({"type": "MSQ", "option_labels": ABCD, "min_select": 3, "max_select": 2}, "min_select"),
        ({"type": "MSQ", "option_labels": ABCD, "max_select": 5}, "min_select"),
        ({"type": "FILL_BLANK", "blanks": [{"id": "b1", "kind": "TEXT"}, {"id": "b1", "kind": "TEXT"}]}, "unique"),
        ({"type": "CODING", "mode": "CHOICE"}, "CHOICE needs"),
        ({"type": "CODING", "mode": "OUTPUT", "option_labels": ["A", "B"]}, "no options"),
    ],
)
def test_inconsistent_specs_are_refused(spec: dict[str, Any], message: str) -> None:
    with pytest.raises(SpecMismatch, match=message):
        parse_spec(spec)


@pytest.mark.parametrize(
    ("spec", "response", "message"),
    [
        ({"type": "MCQ", "option_labels": ABCD}, {"type": "MCQ", "option": "Z"}, "unknown option"),
        (
            {"type": "MSQ", "option_labels": ABCD, "max_select": 2},
            {"type": "MSQ", "options": ["A", "B", "C"]},
            "too many",
        ),
        (
            {"type": "FILL_BLANK", "blanks": [{"id": "b1", "kind": "TEXT"}]},
            {"type": "FILL_BLANK", "blanks": {"b9": "x"}},
            "unknown blank",
        ),
        (
            {"type": "CODING", "mode": "OUTPUT", "language_options": ["python"]},
            {"type": "CODING", "output": "1", "language": "rust"},
            "unknown language",
        ),
        ({"type": "TRUE_FALSE"}, {"type": "MCQ", "option": "A"}, "expected TRUE_FALSE"),
    ],
)
def test_responses_that_do_not_fit_are_refused(spec: dict[str, Any], response: dict[str, Any], message: str) -> None:
    with pytest.raises(SpecMismatch, match=message):
        parse_response(parse_spec(spec), response)


def _msq(correct: list[str], chosen: list[str], rule: MarkingRule) -> tuple[Result, Decimal]:
    spec = parse_spec({"type": "MSQ", "option_labels": ABCD})
    key = parse_key(spec, {"type": "MSQ", "correct": correct})
    outcome = score(spec, key, parse_response(spec, {"type": "MSQ", "options": chosen}), rule)
    return outcome.result, outcome.marks


def test_msq_partial_marking_modes_come_from_the_rule() -> None:
    none = MarkingRule(correct="4", wrong="-2")
    per_option = MarkingRule(
        correct="4",
        wrong="-2",
        partial=PartialRule(mode="PER_CORRECT_IF_NO_WRONG", per_option="1"),
    )
    share = MarkingRule(correct="4", wrong="-2", partial=PartialRule(mode="PER_CORRECT_IF_NO_WRONG"))
    proportional = MarkingRule(correct="4", wrong="-2", partial=PartialRule(mode="PROPORTIONAL"))
    assert _msq(["A", "B", "C"], ["A", "B"], none) == (Result.WRONG, Decimal(-2))
    assert _msq(["A", "B", "C"], ["A", "B"], per_option) == (Result.PARTIAL, Decimal(2))
    assert _msq(["A", "B", "C"], ["A", "B", "D"], per_option) == (Result.WRONG, Decimal(-2))  # any wrong pick
    assert _msq(["A", "B"], ["A"], share) == (Result.PARTIAL, Decimal(2))
    assert _msq(["A", "B"], ["A", "C"], proportional) == (Result.PARTIAL, Decimal(0))
    assert _msq(["A", "B", "C", "D"], ["A", "B", "C"], proportional) == (Result.PARTIAL, Decimal(3))
    assert _msq(["A", "B"], ["A", "B"], per_option) == (Result.CORRECT, Decimal(4))


def test_fill_blank_and_matrix_partial_credit() -> None:
    spec_data, key_data, *_ = CASES["FILL_BLANK"]
    spec, proportional = parse_spec(spec_data), MarkingRule(correct="2", partial=PartialRule(mode="PROPORTIONAL"))
    key = parse_key(spec, key_data)
    half = parse_response(spec, {"type": "FILL_BLANK", "blanks": {"b1": "MITOCHONDRIA", "b2": ""}})
    assert score(spec, key, half, proportional).marks == Decimal(1)
    blank = parse_response(spec, {"type": "FILL_BLANK", "blanks": {"b1": " ", "b2": ""}})
    assert evaluate(spec, key, blank).result is Result.UNATTEMPTED

    spec_data, key_data, *_ = CASES["MATRIX_MATCH"]
    spec = parse_spec(spec_data)
    key = parse_key(spec, key_data)
    two_of_three = parse_response(spec, {"type": "MATRIX_MATCH", "cells": {"A": ["P"], "B": ["R"]}})
    assert evaluate(spec, key, two_of_three).right == 2
    assert evaluate(spec, key, two_of_three).total == 3


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("2.5", "2.5"),
        ("-0.50", "-0.50"),
        ("−3", "-3"),
        (".5", "0.5"),
        ("+7", "7"),
        ("1e3", None),
        ("1,000", None),
        ("NaN", None),
        ("Infinity", None),
        ("", None),
        ("2.5.1", None),
    ],
)
def test_typed_numbers_are_parsed_strictly(typed: str, expected: str | None) -> None:
    parsed = parse_number(typed)
    assert parsed == (Decimal(expected) if expected is not None else None)


def test_numeric_rules_include_their_bounds_and_relative_tolerance() -> None:
    spec = parse_spec({"type": "NAT", "value_kind": "DECIMAL"})
    key = parse_key(
        spec,
        {
            "type": "NAT",
            "accepted": [{"kind": "REL_TOL", "value": "200", "tol": "0.01"}, {"kind": "EXACT", "value": "-1"}],
        },
    )
    for value, result in (
        ("198", Result.CORRECT),
        ("202", Result.CORRECT),
        ("202.01", Result.WRONG),
        ("-1.0", Result.CORRECT),
        ("abc", Result.WRONG),
    ):
        assert evaluate(spec, key, parse_response(spec, {"type": "NAT", "value": value})).result is result, value
    integer = parse_spec({"type": "NAT", "value_kind": "INTEGER"})
    int_key = parse_key(integer, {"type": "NAT", "accepted": [{"kind": "RANGE", "min": "1", "max": "3"}]})
    assert evaluate(integer, int_key, parse_response(integer, {"type": "NAT", "value": "2.5"})).result is Result.WRONG
    assert evaluate(integer, int_key, parse_response(integer, {"type": "NAT", "value": "3"})).result is Result.CORRECT


def test_mcq_with_several_accepted_options() -> None:
    spec = parse_spec({"type": "MCQ", "option_labels": ABCD})
    key = parse_key(spec, {"type": "MCQ", "correct": ["A", "C"]})  # authority accepted two options
    for option, result in (("A", Result.CORRECT), ("C", Result.CORRECT), ("B", Result.WRONG)):
        assert evaluate(spec, key, parse_response(spec, {"type": "MCQ", "option": option})).result is result


def test_coding_choice_and_unchecked_code() -> None:
    choice = parse_spec({"type": "CODING", "mode": "CHOICE", "option_labels": ["A", "B", "C"]})
    choice_key = parse_key(choice, {"type": "CODING", "correct": ["B"]})
    assert (
        evaluate(choice, choice_key, parse_response(choice, {"type": "CODING", "option": "B"})).result is Result.CORRECT
    )
    output = parse_spec({"type": "CODING", "mode": "OUTPUT"})
    output_key = parse_key(output, {"type": "CODING", "expected_output": "1"})
    code_only = parse_response(output, {"type": "CODING", "code": "print(1)"})
    assert evaluate(output, output_key, code_only).result is Result.NEEDS_REVIEW  # code is never executed


def test_mismatched_response_raises_rather_than_scoring() -> None:
    spec = parse_spec({"type": "MCQ", "option_labels": ABCD})
    key = parse_key(spec, {"type": "MCQ", "correct": ["A"]})
    with pytest.raises(TypeError):
        evaluate(spec, key, t.TrueFalseResponse(type=t.QuestionType.TRUE_FALSE, value=True))


def test_marking_scheme_precedence_and_validation() -> None:
    scheme = MarkingScheme.model_validate(
        {
            "schema_version": 1,
            "default": {"correct": "4", "wrong": "-1"},
            "by_type": {"NAT": {"correct": "4"}},
            "sections": {
                "PHY": {"by_type": {"MSQ": {"correct": "4", "wrong": "-2"}}},
                "CHEM": {"default": {"correct": "3", "wrong": "-1"}},
            },
        }
    )
    assert scheme.rule_for(t.QuestionType.MSQ, "PHY").wrong == "-2"
    assert scheme.rule_for(t.QuestionType.MCQ, "PHY").correct == "4"  # falls through to the scheme default
    assert scheme.rule_for(t.QuestionType.NAT, "CHEM").correct == "3"  # section default beats type
    assert scheme.rule_for(t.QuestionType.NAT).wrong == "0"
    assert scheme.rule_for(t.QuestionType.MCQ, "BIO").wrong == "-1"
    for bad in (
        {"correct": "0"},
        {"correct": "4", "wrong": "1"},
        {"correct": "4", "unattempted": "0.5"},
        {"correct": "4", "partial": {"mode": "PROPORTIONAL", "per_option": "1"}},
        {"correct": "4", "partial": {"mode": "PER_CORRECT_IF_NO_WRONG", "per_option": "0"}},
        {"correct": "four"},
    ):
        with pytest.raises(ValidationError):
            MarkingRule.model_validate(bad)
    with pytest.raises(ValidationError):
        MarkingScheme.model_validate({"schema_version": 2, "default": {"correct": "1"}})


def test_content_hash_ignores_layout_noise_but_not_meaning() -> None:
    options = [OptionText("A", "$x^2$"), OptionText("B", "$2x$")]
    spec = {"type": "MCQ", "option_labels": ["A", "B"]}
    base = content_hash("MCQ", "Differentiate $x^2$.", options, spec)
    assert len(base) == 32
    assert content_hash("MCQ", "  Differentiate $x^2$.  \r\n\r\n\r\n", list(reversed(options)), spec) == base
    assert content_hash("MCQ", "Differentiate $X^2$.", options, spec) != base  # case can change maths
    assert content_hash("MCQ", "Differentiate $x^2$.", [OptionText("A", "$x^2$"), OptionText("B", "$2$")], spec) != base
    assert content_hash("MSQ", "Differentiate $x^2$.", options, spec) != base
    assert normalise_markdown("a  \n\n\n\nb\r\n") == "a\n\nb"
    assert normalise_markdown("é") == "é"  # NFC


@pytest.mark.parametrize(
    ("counts", "status"),
    [
        (CoverageCounts(expected=65, extracted=65, verified=65), CoverageStatus.VERIFIED),
        (CoverageCounts(expected=65, extracted=65, verified=64), CoverageStatus.PARTIALLY_AVAILABLE),
        (CoverageCounts(expected=None, extracted=40, verified=40), CoverageStatus.PARTIALLY_AVAILABLE),  # unknown size
        (CoverageCounts(expected=65, extracted=65, verified=0), CoverageStatus.UNDER_REVIEW),
        (
            CoverageCounts(expected=65, extracted=0, verified=0, extraction_failed=True),
            CoverageStatus.EXTRACTION_FAILED,
        ),
        (
            CoverageCounts(expected=None, extracted=0, verified=0, marked_not_available=True),
            CoverageStatus.NOT_AVAILABLE,
        ),
        (CoverageCounts(expected=65, extracted=0, verified=0), CoverageStatus.NOT_YET_IMPORTED),
    ],
)
def test_coverage_counts_only_verified_questions(counts: CoverageCounts, status: CoverageStatus) -> None:
    assert coverage_status(counts) is status


@pytest.mark.parametrize(
    "counts",
    [
        CoverageCounts(expected=10, extracted=12, verified=11),
        CoverageCounts(expected=0, extracted=0, verified=0),
        CoverageCounts(expected=None, extracted=-1, verified=0),
    ],
)
def test_impossible_coverage_counts_are_refused(counts: CoverageCounts) -> None:
    with pytest.raises(ValueError, match="count"):
        coverage_status(counts)
