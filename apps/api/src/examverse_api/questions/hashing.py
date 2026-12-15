"""Content hash of a question version (`question_versions.content_hash`): SHA-256 over a canonical form of the stem,
options and answer spec. Exact-duplicate detection and "did this edit change anything" both use it.

Normalisation keeps meaning intact: Unicode NFC (not NFKC, which would fold mathematical letters), LF line endings,
trailing spaces removed, runs of blank lines collapsed, outer whitespace trimmed. Case and inner spacing are kept
because they can change a formula.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OptionText:
    label: str
    body_markdown: str
    side: str | None = None  # LEFT / RIGHT for match columns


def normalise_markdown(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def content_hash(
    question_type: str, stem_markdown: str, options: Iterable[OptionText], answer_spec: dict[str, Any]
) -> bytes:
    canonical = {
        "type": question_type,
        "stem": normalise_markdown(stem_markdown),
        "options": sorted([o.side or "", o.label, normalise_markdown(o.body_markdown)] for o in options),
        "spec": answer_spec,
    }
    encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).digest()
