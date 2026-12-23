"""Repetition detection, cheapest layer first (architecture §6).

1. EXACT   - identical content hash after normalisation
2. NEAR    - same structure with changed values or wording: high overlap of
             word 3-shingles once numbers are masked, same question type
3. CONCEPT - different question on the same chapter with a shared vocabulary
4. RELATED - same chapter only (used for document matching, never for bank links)
"""

from dataclasses import dataclass, field

from examverse.models import SimilarityCategory
from examverse.services import text


@dataclass(frozen=True)
class Fingerprint:
    qtype: str
    hash: str
    skel: frozenset[tuple[str, ...]]
    words: frozenset[str]
    chapters: frozenset[str] = field(default_factory=frozenset)


def fingerprint(qtype: str, stem: str, options: list[dict[str, str]], chapters: set[str] | None = None) -> Fingerprint:
    body = text.question_text(stem, options)
    return Fingerprint(
        qtype=qtype,
        hash=text.content_hash(stem, options),
        skel=frozenset(text.shingles(text.skeleton(body))),
        words=frozenset(text.content_words(body)),
        chapters=frozenset(chapters or ()),
    )


@dataclass(frozen=True)
class Match:
    category: SimilarityCategory
    score: float
    method: str


def compare(a: Fingerprint, b: Fingerprint, near_threshold: float = 0.7, concept_threshold: float = 0.2) -> Match:
    if a.hash == b.hash:
        return Match(SimilarityCategory.EXACT, 1.0, "content_hash")
    skel = text.jaccard(set(a.skel), set(b.skel))
    if skel >= near_threshold and a.qtype == b.qtype:
        return Match(SimilarityCategory.NEAR, round(skel, 3), "masked_shingles")
    shared = a.chapters & b.chapters
    if shared:
        words = text.jaccard(set(a.words), set(b.words))
        if words >= concept_threshold:
            return Match(SimilarityCategory.CONCEPT, round(words, 3), "chapter+vocabulary")
        return Match(SimilarityCategory.RELATED, round(words, 3), "chapter")
    return Match(SimilarityCategory.NO_MATCH, round(skel, 3), "none")


RANK = {
    SimilarityCategory.EXACT: 4,
    SimilarityCategory.NEAR: 3,
    SimilarityCategory.CONCEPT: 2,
    SimilarityCategory.RELATED: 1,
    SimilarityCategory.NO_MATCH: 0,
}


def best(target: Fingerprint, candidates: dict[str, Fingerprint], **kw: float) -> tuple[str | None, Match]:
    """The strongest match for target among candidates (key -> fingerprint)."""
    top: tuple[str | None, Match] = (None, Match(SimilarityCategory.NO_MATCH, 0.0, "none"))
    for key, fp in candidates.items():
        m = compare(target, fp, **kw)
        if (RANK[m.category], m.score) > (RANK[top[1].category], top[1].score):
            top = (key, m)
    return top
