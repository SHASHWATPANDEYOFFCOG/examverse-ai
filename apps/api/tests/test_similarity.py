from examverse.models import SimilarityCategory as C
from examverse.services import similarity, text

OPTS = [{"key": "A", "text": "Mutual exclusion"}, {"key": "B", "text": "Preemption"}]


def fp(stem: str, options=OPTS, qtype: str = "MCQ", chapters=None):  # type: ignore[no-untyped-def]
    return similarity.fingerprint(qtype, stem, options, chapters)


def test_normalisation_ignores_numbering_case_and_spacing() -> None:
    assert text.normalise("Q12.  What   IS a Deadlock?") == "what is a deadlock?"


def test_exact_ignores_option_order() -> None:
    a = fp("Which is NOT a deadlock condition?")
    b = fp("which is not a deadlock condition?", list(reversed(OPTS)))
    assert similarity.compare(a, b).category == C.EXACT


def test_changed_values_are_near() -> None:
    stem = "How many usable host addresses does an IPv4 subnet with prefix /{} provide?"
    m = similarity.compare(fp(stem.format(26), [], "NAT"), fp(stem.format(27), [], "NAT"))
    assert m.category == C.NEAR and m.score == 1.0


def test_near_requires_same_question_type() -> None:
    stem = "How many usable host addresses does an IPv4 subnet with prefix /{} provide?"
    assert similarity.compare(fp(stem.format(26), [], "NAT"), fp(stem.format(27), OPTS, "MCQ")).category != C.NEAR


def test_shared_concept_is_not_a_repeat() -> None:
    a = fp("The recurrence T(n) = 2T(n/2) + n solves to", [], "MCQ", {"asymptotic"})
    b = fp("Which recurrence describes binary search and what does it solve to", [], "MCQ", {"asymptotic"})
    m = similarity.compare(a, b)
    assert m.category in (C.CONCEPT, C.RELATED)
    assert m.category not in (C.EXACT, C.NEAR)


def test_unrelated_questions_do_not_match() -> None:
    a = fp("What is the decimal value of the hexadecimal number 2F?", [], "NAT", {"numbers"})
    b = fp("Which SQL clause filters groups after aggregation?", OPTS, "MCQ", {"sql"})
    assert similarity.compare(a, b).category == C.NO_MATCH


def test_best_prefers_stronger_category() -> None:
    target = fp("Which is NOT a deadlock condition?")
    cands = {
        "concept": fp("Explain the banker's algorithm", [], "MCQ", set()),
        "exact": fp("Which is NOT a deadlock condition?"),
    }
    key, m = similarity.best(target, cands)
    assert key == "exact" and m.category == C.EXACT
