"""Allow-list sanitising for `TABLE_HTML` assets (spec H, security rules: uploaded and pasted content is untrusted).

Only table structure and a few inline marks survive: no attributes except colspan/rowspan/scope, no links, images,
styles, classes, scripts, SVG or MathML. Tables are cleaned on write and again on every public read, so a row written
before a rule change (or directly in the database) is still cleaned when shown.
"""

from __future__ import annotations

import re

import nh3

TABLE_TAGS = frozenset(
    {"table", "caption", "colgroup", "col", "thead", "tbody", "tfoot", "tr", "th", "td"}
    | {"b", "strong", "i", "em", "sub", "sup", "br", "p"}
)
TABLE_ATTRIBUTES = {"th": {"colspan", "rowspan", "scope"}, "td": {"colspan", "rowspan"}, "col": {"span"}}
MAX_TABLE_HTML = 100_000
_NUMERIC = re.compile(r"^[1-9][0-9]?$")


def _attribute_filter(tag: str, attr: str, value: str) -> str | None:
    if attr in ("colspan", "rowspan", "span"):
        return value if _NUMERIC.fullmatch(value) else None
    if attr == "scope":
        return value if value in ("row", "col", "rowgroup", "colgroup") else None
    return None


def clean_table_html(html: str) -> str:
    return nh3.clean(
        html,
        tags=set(TABLE_TAGS),
        attributes={k: set(v) for k, v in TABLE_ATTRIBUTES.items()},
        attribute_filter=_attribute_filter,
        url_schemes=set(),
        link_rel=None,
        strip_comments=True,
    ).strip()


class InvalidTable(ValueError):
    pass


def sanitise_table_html(html: str) -> str:
    """Clean a table for storage. Refuses input that is not a single table after cleaning, rather than storing
    whatever text was left over."""
    if len(html) > MAX_TABLE_HTML:
        raise InvalidTable("The table is too large.")
    cleaned = clean_table_html(html)
    if not cleaned.startswith("<table>") or not cleaned.endswith("</table>") or cleaned.count("<table>") != 1:
        raise InvalidTable("Paste exactly one table (<table>...</table>).")
    if "<td" not in cleaned and "<th" not in cleaned:
        raise InvalidTable("The table has no cells.")
    return cleaned
