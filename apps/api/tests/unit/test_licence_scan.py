"""The licence gate must catch copyleft that ships, with seeded fixtures (not only today's clean environment)."""

from __future__ import annotations

import pytest
from scripts.licence_scan import classify, production_closure, status_for


@pytest.mark.parametrize(
    ("licence", "expected"),
    [
        ("MIT License", "permissive"),
        ("BSD License; BSD-3-Clause", "permissive"),
        ("Apache-2.0 OR BSD-2-Clause", "permissive"),
        ("MIT OR GPL-3.0-or-later", "permissive"),
        ("GNU General Public License v3 (GPLv3)", "denied"),
        ("AGPL-3.0-only", "denied"),
        ("SSPL-1.0", "denied"),
        ("BUSL-1.1", "denied"),
        ("MIT; GPL-2.0", "denied"),
        ("Apache-2.0 AND GPL-2.0-only", "denied"),
        ("LGPL-3.0-only", "review"),
        ("GNU Lesser General Public License v3 (LGPLv3)", "review"),
        ("MPL-2.0", "review"),
        ("UNKNOWN", "review"),
        ("", "review"),
        ("BSD 2-Clause License; BSD License", "permissive"),
        (
            "MIT License; Copyright (c) 2024\n\nPermission is hereby granted, free of charge, to any person "
            + "x" * 80,
            "permissive",
        ),
        ("Some custom licence text that grants nothing in particular\n" + "y" * 120, "review"),
    ],
)
def test_classify(licence: str, expected: str) -> None:
    assert classify(licence) == expected


def test_status_policy() -> None:
    assert status_for("denied", "prod", allow_listed=True).startswith("FAIL")  # an allow-list cannot excuse GPL
    assert status_for("denied", "dev", allow_listed=False).startswith("warn")
    assert status_for("review", "prod", allow_listed=False).startswith("FAIL")
    assert status_for("review", "prod", allow_listed=True) == "ok (allow-listed)"
    assert status_for("permissive", "prod", allow_listed=False) == "ok"


def test_production_closure_excludes_dev_tools() -> None:
    prod = production_closure()
    assert {"fastapi", "sqlalchemy", "asyncpg"} <= prod
    assert not {"pytest", "mypy", "ruff", "hypothesis"} & prod


def _run_main(monkeypatch: pytest.MonkeyPatch, packages: list[dict[str, str]], prod: set[str]) -> int:
    """Run the real gate (main) on a seeded package list instead of this environment's."""
    import json

    from scripts import licence_scan

    class Done:
        stdout = json.dumps(packages)

    import subprocess

    # licence_scan calls subprocess.run; patch it where the module looks it up (restored after the test).
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Done())
    monkeypatch.setattr(licence_scan, "production_closure", lambda root=licence_scan.PROJECT: prod)
    return licence_scan.main()


def test_gate_fails_on_a_seeded_gpl_package_that_ships(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exit criterion E6: the whole gate, not only the classifier, fails on GPL in production scope."""
    pkgs = [
        {"Name": "fastapi", "Version": "1", "License": "MIT License"},
        {"Name": "seeded-gpl", "Version": "1", "License": "GNU General Public License v3 (GPLv3)"},
    ]
    assert _run_main(monkeypatch, pkgs, {"fastapi", "seeded-gpl"}) == 1


def test_gate_passes_clean_and_only_warns_for_dev_gpl(monkeypatch: pytest.MonkeyPatch) -> None:
    pkgs = [
        {"Name": "fastapi", "Version": "1", "License": "MIT License"},
        {"Name": "dev-gpl-tool", "Version": "1", "License": "GPL-3.0-only"},
    ]
    assert _run_main(monkeypatch, pkgs, {"fastapi"}) == 0
