from decimal import Decimal as D

import pytest

from examverse.services.scoring import score


def test_mcq_correct_wrong_and_negative() -> None:
    spec = {"type": "MCQ", "correct": "B"}
    assert score("MCQ", spec, {"choice": "B"}, D(2), D("0.67")).marks == D(2)
    assert score("MCQ", spec, {"choice": "A"}, D(2), D("0.67")).marks == D("-0.67")
    assert score("MCQ", spec, {"choice": "A"}, D(2), D("0.67"), negative_marking=False).marks == 0


def test_unattempted_scores_zero() -> None:
    for qtype, ans in (("MCQ", {}), ("MSQ", {"choices": []}), ("NAT", {"value": " "}), ("MCQ", None)):
        out = score(qtype, {"type": qtype, "correct": "A", "min": "1", "max": "1"}, ans, D(1), D(1))
        assert out.status == "unattempted" and out.marks == 0


def test_msq_needs_the_exact_set() -> None:
    spec = {"type": "MSQ", "correct": ["A", "C"]}
    assert score("MSQ", spec, {"choices": ["C", "A"]}, D(2), D(0)).status == "correct"
    assert score("MSQ", spec, {"choices": ["A"]}, D(2), D(0)).status == "incorrect"
    assert score("MSQ", spec, {"choices": ["A", "B", "C"]}, D(2), D(0)).marks == 0


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("5.32", True),
        ("5.34", True),
        ("5.333", True),
        ("5.35", False),
        ("abc", False),
        ("NaN", False),
        ("1e400", False),
    ],
)
def test_nat_range(value: str, ok: bool) -> None:
    spec = {"type": "NAT", "min": "5.32", "max": "5.34"}
    assert (score("NAT", spec, {"value": value}, D(2), D(0)).status == "correct") is ok
