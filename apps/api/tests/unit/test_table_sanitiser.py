"""TABLE_HTML allow-list (questions/sanitise.py): hostile markup is removed, structure and simple marks survive, and
anything that is not exactly one table is refused."""

from __future__ import annotations

import pytest

from examverse_api.questions.sanitise import InvalidTable, clean_table_html, sanitise_table_html

HOSTILE = [
    ('<table><tr><td onclick="alert(1)">1</td></tr></table>', "onclick"),
    ("<table><tr><td><script>alert(1)</script>1</td></tr></table>", "<script"),
    ('<table><tr><td><a href="javascript:alert(1)">x</a></td></tr></table>', "javascript:"),
    ('<table><tr><td><img src=x onerror="alert(1)"></td></tr></table>', "<img"),
    ('<table style="background:url(x)"><tr><td>1</td></tr></table>', "style"),
    ('<table><tr><td class="x" id="y">1</td></tr></table>', "class"),
    ("<table><tr><td><svg><foreignObject><p>1</p></foreignObject></svg></td></tr></table>", "svg"),
    ("<table><tr><td><math><mi><svg></svg></mi></math></td></tr></table>", "math"),
    ("<table><tr><td><iframe src=x></iframe>1</td></tr></table>", "iframe"),
    ("<table><tr><td><!-- note -->1</td></tr></table>", "<!--"),
    ('<table><tr><td colspan="1000">1</td></tr></table>', "colspan"),
    ('<table><tr><th scope="javascript">1</th></tr></table>', "scope"),
]


@pytest.mark.parametrize(("html", "banned"), HOSTILE)
def test_hostile_markup_is_removed(html: str, banned: str) -> None:
    cleaned = sanitise_table_html(html)
    assert banned not in cleaned.lower()


def test_structure_and_marks_survive() -> None:
    html = (
        "<table><caption>Data</caption><thead><tr><th scope='col' colspan='2'>H<sub>2</sub>O</th></tr></thead>"
        "<tbody><tr><td rowspan='2'><b>x</b><sup>2</sup></td><td><em>y</em><br>z</td></tr></tbody></table>"
    )
    assert sanitise_table_html(html) == (
        '<table><caption>Data</caption><thead><tr><th scope="col" colspan="2">H<sub>2</sub>O</th></tr></thead>'
        '<tbody><tr><td rowspan="2"><b>x</b><sup>2</sup></td><td><em>y</em><br>z</td></tr></tbody></table>'
    )


@pytest.mark.parametrize(
    "html",
    [
        "plain text",
        "<p>not a table</p>",
        "<table></table>",
        "<table><tr><td>1</td></tr></table><table><tr><td>2</td></tr></table>",
        "<table><tr><td>1</td></tr></table>trailing",
        "<table><tr><td>" + "x" * 100_001 + "</td></tr></table>",
    ],
)
def test_anything_but_one_table_is_refused(html: str) -> None:
    with pytest.raises(InvalidTable):
        sanitise_table_html(html)


def test_read_time_cleaning_is_idempotent() -> None:
    once = sanitise_table_html("<table><tr><td onclick=x>1</td></tr></table>")
    assert clean_table_html(once) == once
