"""Chapter classification without a model: keyword rules and nearest verified
neighbours. A model is consulted only when these are unsure (see ai/gateway.py),
and every result goes to a reviewer before it is published."""

import re
from dataclasses import dataclass

from examverse.services import text


@dataclass(frozen=True)
class ChapterRule:
    id: str
    name: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Proposal:
    chapter_id: str | None
    confidence: float
    method: str
    rationale: str


def _hits(body: str, keyword: str) -> int:
    return len(re.findall(r"(?<![a-z0-9])" + re.escape(keyword.lower()) + r"(?![a-z0-9])", body))


def by_rules(stem: str, options: list[dict[str, str]], chapters: list[ChapterRule]) -> Proposal:
    body = text.question_text(stem, options)
    scored = []
    for ch in chapters:
        matched = [k for k in ch.keywords if _hits(body, k)]
        # Longer phrases are stronger evidence than single words.
        weight = sum(1 + k.count(" ") for k in matched)
        if weight:
            scored.append((weight, ch, matched))
    if not scored:
        return Proposal(None, 0.0, "rules", "no syllabus keyword found")
    scored.sort(key=lambda s: s[0], reverse=True)
    w1, ch, matched = scored[0]
    w2 = scored[1][0] if len(scored) > 1 else 0
    confidence = min(0.95, 0.45 + 0.15 * w1) * (w1 / (w1 + w2))
    return Proposal(ch.id, round(confidence, 3), "rules", f"matched {', '.join(sorted(matched)[:5])}")


@dataclass(frozen=True)
class Neighbour:
    chapter_id: str
    skel: frozenset[tuple[str, ...]]


def by_neighbours(
    stem: str, options: list[dict[str, str]], verified: list[Neighbour], minimum: float = 0.35
) -> Proposal | None:
    """The chapter of the most similar verified question, if it is similar enough."""
    target = text.shingles(text.skeleton(text.question_text(stem, options)))
    best: tuple[float, str] | None = None
    for n in verified:
        sim = text.jaccard(set(target), set(n.skel))
        if sim >= minimum and (best is None or sim > best[0]):
            best = (sim, n.chapter_id)
    if best is None:
        return None
    return Proposal(
        best[1], round(min(0.95, best[0]), 3), "neighbours", f"nearest verified question {best[0]:.2f} similar"
    )


def combine(rules: Proposal, neighbour: Proposal | None) -> Proposal:
    """Agreement raises confidence; disagreement lowers it so the reviewer sees it first."""
    if neighbour is None or neighbour.chapter_id is None:
        return rules
    if rules.chapter_id is None:
        return neighbour
    if rules.chapter_id == neighbour.chapter_id:
        return Proposal(
            rules.chapter_id,
            round(min(0.99, max(rules.confidence, neighbour.confidence) + 0.1), 3),
            "rules+neighbours",
            f"{rules.rationale}; {neighbour.rationale}",
        )
    winner = rules if rules.confidence >= neighbour.confidence else neighbour
    return Proposal(
        winner.chapter_id,
        round(winner.confidence * 0.6, 3),
        "rules+neighbours",
        f"methods disagree: {rules.rationale} vs {neighbour.rationale}",
    )
