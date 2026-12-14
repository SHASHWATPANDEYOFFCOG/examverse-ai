"""Identifiers and time. UUIDv7 ids are generated in the application (Python 3.13 has no stdlib uuid7, ADR-004)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import uuid_utils


def new_id() -> uuid.UUID:
    return uuid.UUID(bytes=uuid_utils.uuid7().bytes)


def utcnow() -> datetime:
    return datetime.now(UTC)
