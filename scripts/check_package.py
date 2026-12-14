"""Look up current version, licence, release date and OSV advisories for packages (licence-check helper).

Usage: python scripts/check_package.py pypi:fastapi npm:next ...
Read-only: queries the official PyPI/npm registries and the OSV API. Prints one line per package.
"""
from __future__ import annotations

import json
import sys
import urllib.request


def _get(url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "User-Agent": "licence-check"})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https registry URLs
        return json.load(r)


def pypi(name: str) -> tuple[str, str, str]:
    info = _get(f"https://pypi.org/pypi/{name}/json")
    i = info["info"]
    lic = i.get("license_expression") or ""
    if not lic:
        cls = [c.split(" :: ")[-1] for c in i.get("classifiers", []) if c.startswith("License ::")]
        lic = "; ".join(cls) or (i.get("license") or "")[:60]
    files = info["releases"].get(i["version"], [])
    date = files[0]["upload_time"][:10] if files else "?"
    return i["version"], lic, date


def npm(name: str) -> tuple[str, str, str]:
    info = _get(f"https://registry.npmjs.org/{name.replace('/', '%2F')}")
    v = info["dist-tags"]["latest"]
    lic = info["versions"][v].get("license", "")
    if isinstance(lic, dict):
        lic = lic.get("type", "")
    return v, str(lic), info.get("time", {}).get(v, "?")[:10]


def osv(eco: str, name: str, version: str) -> int:
    res = _get("https://api.osv.dev/v1/query", {"package": {"name": name, "ecosystem": eco}, "version": version})
    return len(res.get("vulns", []))


def main() -> None:
    for arg in sys.argv[1:]:
        eco, name = arg.split(":", 1)
        try:
            v, lic, date = pypi(name) if eco == "pypi" else npm(name)
            n = osv("PyPI" if eco == "pypi" else "npm", name, v)
            print(f"{eco:4} {name:32} {v:14} {date}  advisories={n}  licence={lic}")
        except Exception as e:  # noqa: BLE001 - report and continue
            print(f"{eco:4} {name:32} ERROR {e}")


if __name__ == "__main__":
    main()
