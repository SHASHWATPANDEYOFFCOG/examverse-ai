"""Measures WCAG 2.x contrast for the design tokens in packages/ui/src/tokens.css (DESIGN_SYSTEM §2.3).

Each pair states the minimum it must meet: 4.5 for normal text, 3.0 for large text and non-text UI (borders,
focus rings, icons). Runs on both the light theme (:root) and the dark theme ([data-theme="dark"]).
Exit code 1 if any pair fails. Standard library only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TOKENS = Path(__file__).resolve().parents[1] / "packages" / "ui" / "src" / "tokens.css"

# (foreground, background, minimum, what it is)
PAIRS: list[tuple[str, str, float, str]] = [
    ("text", "surface-content", 4.5, "body text"),
    ("text", "surface-page", 4.5, "body text"),
    ("text", "neutral-soft", 4.5, "body text on soft fill"),
    ("text-muted", "surface-content", 4.5, "metadata on panels"),
    ("text-muted-page", "surface-page", 4.5, "metadata on page"),
    ("text-muted-page", "surface-content", 4.5, "metadata on panels (page-safe token)"),
    ("text-muted-page", "neutral-soft", 4.5, "metadata on soft fill"),
    ("primary", "surface-content", 4.5, "links"),
    ("primary", "surface-page", 4.5, "links"),
    ("on-primary", "primary-solid", 4.5, "primary button label"),
    ("on-primary", "primary-deep", 4.5, "pressed button / header"),
    ("success", "surface-content", 4.5, "success text"),
    ("error", "surface-content", 4.5, "error text"),
    ("error", "surface-page", 4.5, "error text on page"),
    ("on-error", "error", 4.5, "danger button label"),
    ("warning-text", "surface-content", 4.5, "warning text"),
    ("warning-text", "surface-page", 4.5, "warning text on page"),
    ("accent-text", "surface-content", 4.5, "accent-coloured text"),
    ("on-accent", "accent", 4.5, "label on accent fill (demo-data label)"),
    ("border-strong", "surface-content", 3.0, "input borders (non-text)"),
    ("focus", "surface-content", 3.0, "focus ring"),
    ("focus", "surface-page", 3.0, "focus ring on page"),
]


def _block(css: str, selector: str) -> dict[str, str]:
    m = re.search(re.escape(selector) + r"\s*\{(.*?)\}", css, re.S)
    if not m:
        raise SystemExit(f"selector {selector!r} not found in {TOKENS}")
    return dict(re.findall(r"--ev-([\w-]+):\s*(#[0-9a-fA-F]{6})", m.group(1)))


def _lum(hex_colour: str) -> float:
    def ch(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ratio(fg: str, bg: str) -> float:
    a, b = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def main() -> int:
    css = TOKENS.read_text(encoding="utf-8")
    light = _block(css, ":root")
    dark = {**light, **_block(css, ':root[data-theme="dark"]')}
    failures = 0
    for name, tokens in (("light", light), ("dark", dark)):
        print(f"\n{name} theme")
        for fg, bg, minimum, what in PAIRS:
            if fg not in tokens or bg not in tokens:
                print(f"  MISSING  {fg} on {bg}")
                failures += 1
                continue
            r = ratio(tokens[fg], tokens[bg])
            ok = r >= minimum
            failures += not ok
            print(f"  {'ok  ' if ok else 'FAIL'}  {r:5.2f} >= {minimum:3.1f}  {fg} on {bg}  ({what})")
    print(f"\n{'All pairs pass.' if not failures else f'{failures} pair(s) fail.'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
