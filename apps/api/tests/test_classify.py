from examverse.seed_data import QUESTIONS, SYLLABUS
from examverse.services import classify

RULES = [classify.ChapterRule(name, name, tuple(kw)) for _, chs in SYLLABUS for name, kw in chs]


def test_rules_pick_the_chapter() -> None:
    p = classify.by_rules("Under round-robin scheduling with a time quantum of 2 ms, find the waiting time", [], RULES)
    assert p.chapter_id == "CPU Scheduling" and p.confidence > 0.5


def test_no_keyword_means_no_proposal() -> None:
    assert classify.by_rules("Lorem ipsum dolor sit amet", [], RULES).chapter_id is None


def test_rules_accuracy_on_demo_set() -> None:
    """A regression guard: the rule classifier should place most demo questions correctly."""
    right = sum(classify.by_rules(q["stem"], q["options"], RULES).chapter_id == q["chapter"] for q in QUESTIONS)
    assert right / len(QUESTIONS) >= 0.85


def test_disagreement_lowers_confidence() -> None:
    a = classify.Proposal("x", 0.9, "rules", "r")
    b = classify.Proposal("y", 0.8, "neighbours", "n")
    assert classify.combine(a, b).confidence < 0.6
    assert classify.combine(a, classify.Proposal("x", 0.8, "neighbours", "n")).confidence >= 0.99 - 0.01
