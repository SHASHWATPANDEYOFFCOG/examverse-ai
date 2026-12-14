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
