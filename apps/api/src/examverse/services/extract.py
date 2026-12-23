"""Question extraction from a student's private document.

Supported inputs: PDF with a text layer (pypdf), plain text and Markdown.
Questions are found by their numbering ("1.", "Q2)", "Question 3:"), options by
their labels ("(A)", "B)", "c."), and an optional answer line ("Answer: B",
"Ans: 2.5", "Answer: A, C"). Every item keeps its page number."""

import io
import re
from dataclasses import dataclass, field

from pypdf import PdfReader

_Q = re.compile(r"^\s*(?:Q(?:uestion)?\.?\s*)?(\d{1,3})\s*[.):]\s+(.*)$", re.IGNORECASE)
_OPT = re.compile(r"^\s*\(?([A-Ha-h])[).]\s+(.*)$")
_INLINE_OPT = re.compile(r"\(([A-Ha-h])\)\s*")
_ANS = re.compile(r"^\s*(?:ans(?:wer)?|key)\s*[:.\-]\s*(.+)$", re.IGNORECASE)

PDF_MAGIC = b"%PDF-"


class UnsupportedDocument(ValueError):
    pass


@dataclass
class Extracted:
    number: int
    page: int
    stem: str
    options: list[dict[str, str]] = field(default_factory=list)
    answer: str | None = None

    def answer_spec(self) -> tuple[str, dict[str, object]] | None:
        """(question type, answer spec) when the document carries a usable key."""
        if not self.answer:
            return None
        keys = {o["key"] for o in self.options}
        letters = [x.strip("() ").upper() for x in re.split(r"[,\s;&]+|\band\b", self.answer) if x.strip("() ")]
        if keys and letters and all(len(x) == 1 and x in keys for x in letters):
            if len(letters) == 1:
                return "MCQ", {"type": "MCQ", "correct": letters[0]}
            return "MSQ", {"type": "MSQ", "correct": sorted(set(letters))}
        if not keys:
            m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(?:(?:to|-|–)\s*(-?\d+(?:\.\d+)?))?\s*", self.answer)
            if m:
                lo, hi = m.group(1), m.group(2) or m.group(1)
                return "NAT", {"type": "NAT", "min": lo, "max": hi}
        return None


def sniff(data: bytes, filename: str) -> str:
    """Decide the type from the bytes, not the name the browser sent."""
    if data.startswith(PDF_MAGIC):
        return "application/pdf"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise UnsupportedDocument("Only PDF files with a text layer, .txt and .md files are supported") from e
    if b"\x00" in data:
        raise UnsupportedDocument("The file looks binary")
    return "text/markdown" if filename.lower().endswith(".md") else "text/plain"


def pages(data: bytes, mime: str) -> list[str]:
    if mime == "application/pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise UnsupportedDocument("Encrypted PDFs are not supported")
            texts = [p.extract_text() or "" for p in reader.pages]
        except UnsupportedDocument:
            raise
        except Exception as e:  # pypdf raises many types for malformed files
            raise UnsupportedDocument("The PDF could not be read") from e
        if not any(t.strip() for t in texts):
            raise UnsupportedDocument("The PDF has no text layer (scanned pages are not supported yet)")
        return texts
    return data.decode("utf-8").split("\f")


def _split_inline(line: str) -> list[tuple[str, str]] | None:
    parts = _INLINE_OPT.split(line)
    if len(parts) < 5:  # need at least two "(X) text" pairs
        return None
    return [(parts[i].upper(), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def extract(page_texts: list[str]) -> list[Extracted]:
    out: list[Extracted] = []
    cur: Extracted | None = None
    for page_no, body in enumerate(page_texts, start=1):
        for raw in body.splitlines():
            line = raw.strip().lstrip("#*>- ").strip() if raw.strip().startswith(("#", ">")) else raw.strip()
            if not line:
                continue
            if m := _ANS.match(line):
                if cur:
                    cur.answer = m.group(1).strip()
                continue
            if (m := _Q.match(line)) and (
                cur is None or cur.options or cur.answer or int(m.group(1)) == cur.number + 1
            ):
                cur = Extracted(number=int(m.group(1)), page=page_no, stem=m.group(2).strip())
                out.append(cur)
                if inline := _split_inline(cur.stem):
                    cur.stem = _INLINE_OPT.split(cur.stem)[0].strip()
                    cur.options = [{"key": k, "text": t} for k, t in inline]
                continue
            if cur is None:
                continue
            if inline := _split_inline(line):
                cur.options.extend({"key": k, "text": t} for k, t in inline)
            elif m := _OPT.match(line):
                cur.options.append({"key": m.group(1).upper(), "text": m.group(2).strip()})
            elif cur.options:
                cur.options[-1]["text"] += " " + line
            else:
                cur.stem += " " + line
    return [q for q in out if len(q.stem) >= 10]
