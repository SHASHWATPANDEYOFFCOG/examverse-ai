"""Column mixins shared by content tables. Constraints and indexes live in the migrations; the ORM maps columns only."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from examverse_api.core.ids import new_id


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)


class AuditMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class VersionMixin:
    """Optimistic concurrency: writers compare and bump `version` (backend rules)."""

    version: Mapped[int] = mapped_column(server_default=text("1"))


class SoftDeleteMixin:
    deleted_at: Mapped[datetime | None] = mapped_column()
