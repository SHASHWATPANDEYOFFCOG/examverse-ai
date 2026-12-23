import pytest

from examverse.services import extract

DOC = """Practice sheet

1. Which of the following is NOT one of the four necessary conditions for a deadlock?
(A) Mutual exclusion (B) Hold and wait (C) Preemption (D) Circular wait
Answer: C

Q2) How many usable host addresses does an IPv4 subnet with prefix /28 provide?
Ans: 14

3. Which of the following are true of UDP?
A) It is connectionless
B) It guarantees in-order delivery
C) Its header carries a checksum
Answer: A, C
\f
4. Explain why the sky looks blue, giving at least two
reasons in your answer.
"""


def test_extracts_questions_options_keys_and_pages() -> None:
    items = extract.extract(extract.pages(DOC.encode(), "text/plain"))
    assert [i.number for i in items] == [1, 2, 3, 4]
    assert [o["key"] for o in items[0].options] == ["A", "B", "C", "D"]
    assert items[0].answer_spec() == ("MCQ", {"type": "MCQ", "correct": "C"})
    assert items[1].answer_spec() == ("NAT", {"type": "NAT", "min": "14", "max": "14"})
    assert items[2].answer_spec() == ("MSQ", {"type": "MSQ", "correct": ["A", "C"]})
    assert items[3].page == 2 and items[3].answer_spec() is None
    assert "reasons in your answer" in items[3].stem


def test_key_outside_options_is_ignored() -> None:
    items = extract.extract(["1. A question with enough words in it?\n(A) one (B) two\nAnswer: E"])
    assert items[0].answer_spec() is None


def test_sniff_uses_content_not_name() -> None:
    assert extract.sniff(b"%PDF-1.7 ...", "notes.txt") == "application/pdf"
    assert extract.sniff(b"plain text", "a.md") == "text/markdown"
    with pytest.raises(extract.UnsupportedDocument):
        extract.sniff(b"\x89PNG\r\n\x1a\n\x00\x00", "paper.pdf")


def test_pdf_text_layer() -> None:
    pdf = _tiny_pdf("1. What is the decimal value of the hexadecimal number 2F?")
    pages = extract.pages(pdf, "application/pdf")
    assert "hexadecimal" in pages[0]


def test_pdf_without_text_is_rejected() -> None:
    with pytest.raises(extract.UnsupportedDocument):
        extract.pages(_tiny_pdf(""), "application/pdf")


def _tiny_pdf(line: str) -> bytes:
    """A minimal one-page PDF with a text layer, built by hand."""
    stream = f"BT /F1 12 Tf 50 750 Td ({line}) Tj ET".encode() if line else b""
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
