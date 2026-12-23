"""Text normalisation shared by hashing, similarity and classification."""

import hashlib
import re
import unicodedata
from collections.abc import Iterable

_NUMBERING = re.compile(r"^\s*(?:q(?:uestion)?\.?\s*)?\d{1,3}\s*[.):]\s*", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![a-z])\d+(?:\.\d+)?")
_WORD = re.compile(r"[a-z0-9]+(?:[._'][a-z0-9]+)*|[^\sa-z0-9]")
_SPACE = re.compile(r"\s+")

# Words too common to say anything about a question's content.
STOPWORDS = frozenset(
    "a an the of to in on for and or is are be by with as at from that this which what when where how "
    "following given consider let if then than its it into each all any one two three four following "
    "correct statement statements true false value number find choose option options above below "
    "respectively among assume suppose".split()
)


def normalise(text: str) -> str:
    """NFKC, lower-case, strip leading question numbering, collapse whitespace."""
    t = unicodedata.normalize("NFKC", text).lower()
    t = _NUMBERING.sub("", t)
    t = t.replace("\u2212", "-").replace("×", "x")
    return _SPACE.sub(" ", t).strip()


def question_text(stem: str, options: Iterable[dict[str, str]] = ()) -> str:
    parts = [normalise(stem)] + [normalise(o.get("text", "")) for o in options]
    return " | ".join(p for p in parts if p)


def content_hash(stem: str, options: Iterable[dict[str, str]] = ()) -> str:
    """Identity after normalisation: the same stem with the same set of options,
    in any order, hashes the same (an EXACT repeat)."""
    opts = sorted(normalise(o.get("text", "")) for o in options)
    return hashlib.sha256("\x1f".join([normalise(stem), *opts]).encode()).hexdigest()


def tokens(text: str) -> list[str]:
    return _WORD.findall(normalise(text))


def skeleton(text: str) -> list[str]:
    """Tokens with every number replaced, so changed values keep the same shape."""
    return [_NUMBER.sub("#", t) for t in tokens(text)]


def shingles(toks: list[str], k: int = 3) -> set[tuple[str, ...]]:
    if len(toks) < k:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i : i + k]) for i in range(len(toks) - k + 1)}


def jaccard(a: set[object], b: set[object]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def content_words(text: str) -> set[str]:
    return {t for t in tokens(text) if len(t) > 2 and t.isalpha() and t not in STOPWORDS}
