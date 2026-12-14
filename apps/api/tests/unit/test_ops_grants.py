from __future__ import annotations

import pytest

from examverse_api.ops.grants import parse


def test_parse_valid() -> None:
    assert parse(" examverse_app:app_rw, examverse_exam:app_exam ") == [
        ("examverse_app", "app_rw"),
        ("examverse_exam", "app_exam"),
    ]


@pytest.mark.parametrize(
    "spec",
    [
        "",
        "examverse_app",
        "examverse_app:pg_read_server_files",  # only our group roles
        "examverse_app:app_rw;DROP TABLE x",
        'x"; DROP ROLE app_rw; --:app_rw',
        "Examverse:app_rw",
        "examverse_app:examverse_owner",
    ],
)
def test_parse_rejects(spec: str) -> None:
    with pytest.raises(ValueError, match=r"invalid grant|no grants"):
        parse(spec)
