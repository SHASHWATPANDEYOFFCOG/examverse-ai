"""Python licence gate (project rules, "Licence gate"), same policy as scripts/licence-scan-npm.mjs at the repo root.

- Production scope = the runtime dependency closure of the installed `examverse-api` distribution (dev groups are
  not part of package metadata); everything else installed is dev scope.
- Denied licences (GPL, AGPL, SSPL, RSAL, FSL, BUSL, ...) fail when they ship and warn in dev scope.
- Permissive licences pass. Anything else needs an entry in licence-allowlist.json, or the scan fails.

Usage: python scripts/licence_scan.py   (from apps/api, inside the project environment)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

API_DIR = Path(__file__).resolve().parents[1]
PROJECT = "examverse-api"

PERMISSIVE = {
    "MIT", "MIT-0", "BSD", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "PSF-2.0", "0BSD",
    "Unlicense", "CC0-1.0", "Zlib", "HPND", "MIT-CMU",
}  # fmt: skip
DENIED = re.compile(r"^(AGPL|GPL|SSPL|RSAL|FSL|BUSL|BSL-1\.1|Elastic|Commons-Clause|CPAL|OSL|EUPL)", re.IGNORECASE)

# Trove classifier names (and common free-text forms) to SPDX ids.
ALIASES = {
    "mit license": "MIT",
    "bsd license": "BSD",
    "apache software license": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache 2.0": "Apache-2.0",
    "isc license (iscl)": "ISC",
    "isc license": "ISC",
    "python software foundation license": "PSF-2.0",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
    "the unlicense (unlicense)": "Unlicense",
    "historical permission notice and disclaimer (hpnd)": "HPND",
    "gnu general public license v2 (gplv2)": "GPL-2.0",
    "gnu general public license v3 (gplv3)": "GPL-3.0",
    "gnu general public license v2 or later (gplv2+)": "GPL-2.0-or-later",
    "gnu general public license v3 or later (gplv3+)": "GPL-3.0-or-later",
    "gnu lesser general public license v3 (lgplv3)": "LGPL-3.0",
    "gnu lesser general public license v2 or later (lgplv2+)": "LGPL-2.0-or-later",
    "gnu library or lesser general public license (lgpl)": "LGPL",
    "gnu affero general public license v3": "AGPL-3.0",
    "gnu affero general public license v3 or later (agplv3+)": "AGPL-3.0-or-later",
}


_TEXTS = (  # full licence texts some packages put in the License field
    ("permission is hereby granted, free of charge", "MIT"),
    ("redistribution and use in source and binary forms", "BSD"),
    ("apache license", "Apache-2.0"),
)


def _spdx(part: str) -> str:
    p = part.strip()
    low = p.lower()
    if "\n" in p or len(p) > 120:
        if "apache license" in low and "version 2.0" not in low:
            return "UNKNOWN-TEXT"
        return next((spdx for marker, spdx in _TEXTS if marker in low), "UNKNOWN-TEXT")
    m = re.fullmatch(r"bsd[ -]?([23])[ -]clause(?: license)?", low)
    if m:
        return f"BSD-{m.group(1)}-Clause"
    return ALIASES.get(low, p)


def classify(licence: str) -> str:
    """'permissive', 'review' or 'denied'. ';' joins several declarations of one package: the worst one wins.
    Inside one declaration, OR picks the most permissive option and AND requires all."""
    if "\n" in licence or len(licence) > 120:  # a full licence text: do not split it on ';'
        return _classify_expr(_spdx(licence))
    parts = [p for p in licence.split(";") if p.strip()] or ["UNKNOWN"]
    order = {"permissive": 0, "review": 1, "denied": 2}
    return max((_classify_expr(_spdx(p)) for p in parts), key=order.__getitem__)


def _classify_expr(expr: str) -> str:
    clean = expr.replace("(", " ").replace(")", " ").strip()
    if re.search(r"\sOR\s", clean, re.IGNORECASE):
        options = [_classify_expr(o) for o in re.split(r"\s+OR\s+", clean, flags=re.IGNORECASE)]
        for best in ("permissive", "review", "denied"):
            if best in options:
                return best
    ids = [_spdx(i) for i in re.split(r"\s+AND\s+|\s+WITH\s+", clean, flags=re.IGNORECASE) if i.strip()]
    if any(DENIED.match(i) for i in ids):
        return "denied"
    return "permissive" if ids and all(i in PERMISSIVE for i in ids) else "review"


@dataclass(frozen=True)
class Row:
    name: str
    version: str
    licence: str
    scope: str
    status: str


def status_for(cls: str, scope: str, allow_listed: bool) -> str:
    if cls == "permissive":
        return "ok"
    if cls == "denied":
        return "FAIL (denied licence ships)" if scope == "prod" else "warn (denied licence, dev only)"
    return "ok (allow-listed)" if allow_listed else "FAIL (needs review entry)"


def production_closure(root: str = PROJECT) -> set[str]:
    seen: set[str] = set()
    stack = [canonicalize_name(root)]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        try:
            requires = metadata.requires(name) or []
        except metadata.PackageNotFoundError:
            continue
        for spec in requires:
            req = Requirement(spec)
            if req.marker is None or req.marker.evaluate({"extra": ""}):
                stack.append(canonicalize_name(req.name))
    seen.discard(canonicalize_name(root))
    return seen


def main() -> int:
    out = subprocess.run(  # our own interpreter and a fixed module
        [sys.executable, "-m", "piplicenses", "--format=json", "--from=mixed"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    allow = json.loads((API_DIR / "licence-allowlist.json").read_text(encoding="utf-8"))["entries"]
    prod = production_closure()
    rows: list[Row] = []
    for pkg in json.loads(out):
        name = canonicalize_name(pkg["Name"])
        if name == canonicalize_name(PROJECT):
            continue
        scope = "prod" if name in prod else "dev"
        listed = any(canonicalize_name(e["package"]) == name for e in allow)
        rows.append(
            Row(name, pkg["Version"], pkg["License"], scope, status_for(classify(pkg["License"]), scope, listed))
        )

    print(f"Python packages scanned: {len(rows)} ({sum(r.scope == 'prod' for r in rows)} in production scope)")
    for r in sorted(rows, key=lambda r: (r.status == "ok", r.name)):
        if r.status != "ok":
            shown = r.licence if len(r.licence) <= 120 else r.licence[:60].replace("\n", " ") + "… (full text)"
            print(f"  [{r.scope}] {r.name}=={r.version}  {shown}  -> {r.status}")
    failures = [r for r in rows if r.status.startswith("FAIL")]
    if failures:
        print(f"\nLicence gate FAILED: {len(failures)} package(s).", file=sys.stderr)
        return 1
    print("\nLicence gate passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
