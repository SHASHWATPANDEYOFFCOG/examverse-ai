"""Sources and attributions (DATABASE_DESIGN §5, migration 0003). Schema `rights`.

`rights_status` defaults to RIGHTS_UNKNOWN, which is never public. Only ADMIN or SUPER_ADMIN may move a source to a
verified status, with evidence (enforced in the service and by CHECK constraints).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import Text, text
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, UUID
from sqlalchemy.orm import Mapped, mapped_column

from examverse_api.core.columns import AuditMixin, IdMixin, SoftDeleteMixin, VersionMixin
from examverse_api.core.db import Base

SCHEMA = "rights"


class RightsStatus(StrEnum):
    PUBLIC_DOMAIN_VERIFIED = "PUBLIC_DOMAIN_VERIFIED"
    OPEN_LICENSE_VERIFIED = "OPEN_LICENSE_VERIFIED"
    OFFICIAL_PERMISSION_VERIFIED = "OFFICIAL_PERMISSION_VERIFIED"
    COMMERCIAL_LICENSE_VERIFIED = "COMMERCIAL_LICENSE_VERIFIED"
    PERSONAL_PRIVATE_USE = "PERSONAL_PRIVATE_USE"
    PRIVATE_PROCESSING_ONLY = "PRIVATE_PROCESSING_ONLY"
    RIGHTS_UNKNOWN = "RIGHTS_UNKNOWN"
    RIGHTS_REJECTED = "RIGHTS_REJECTED"
    TAKEDOWN_PENDING = "TAKEDOWN_PENDING"
    REMOVED = "REMOVED"


PUBLIC_RIGHTS = frozenset(
    {
        RightsStatus.PUBLIC_DOMAIN_VERIFIED,
        RightsStatus.OPEN_LICENSE_VERIFIED,
        RightsStatus.OFFICIAL_PERMISSION_VERIFIED,
        RightsStatus.COMMERCIAL_LICENSE_VERIFIED,
    }
)


class SourceKind(StrEnum):
    EXAM_AUTHORITY = "EXAM_AUTHORITY"
    PUBLISHER_BOOK = "PUBLISHER_BOOK"
    OPEN_LICENSED = "OPEN_LICENSED"
    PUBLIC_DOMAIN = "PUBLIC_DOMAIN"
    EXAMVERSE_ORIGINAL = "EXAMVERSE_ORIGINAL"
    STUDENT_UPLOAD = "STUDENT_UPLOAD"
    OTHER = "OTHER"


class QuestionSource(IdMixin, AuditMixin, SoftDeleteMixin, VersionMixin, Base):
    __tablename__ = "question_sources"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    source_kind: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    content_owner: Mapped[str | None] = mapped_column(Text)
    author: Mapped[str | None] = mapped_column(Text)
    publisher: Mapped[str | None] = mapped_column(Text)
    owner_contact_name: Mapped[str | None] = mapped_column(Text)
    owner_contact_email: Mapped[str | None] = mapped_column(CITEXT)
    owner_contact_address: Mapped[str | None] = mapped_column(Text)
    official_url: Mapped[str | None] = mapped_column(Text)
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    isbn: Mapped[str | None] = mapped_column(Text)
    publication_date: Mapped[date | None] = mapped_column()
    copyright_status: Mapped[str | None] = mapped_column(Text)
    licence_name: Mapped[str | None] = mapped_column(Text)
    licence_url: Mapped[str | None] = mapped_column(Text)
    licence_version: Mapped[str | None] = mapped_column(Text)
    permission_document_key: Mapped[str | None] = mapped_column(Text)
    site_policy_text: Mapped[str | None] = mapped_column(Text)
    site_policy_url: Mapped[str | None] = mapped_column(Text)
    site_policy_captured_at: Mapped[datetime | None] = mapped_column()
    allows_commercial_use: Mapped[bool] = mapped_column(server_default=text("false"))
    allows_public_display: Mapped[bool] = mapped_column(server_default=text("false"))
    allows_redistribution: Mapped[bool] = mapped_column(server_default=text("false"))
    allows_ai_processing: Mapped[bool] = mapped_column(server_default=text("false"))
    allows_derivatives: Mapped[bool] = mapped_column(server_default=text("false"))
    geographic_scope: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    attribution_text: Mapped[str | None] = mapped_column(Text)
    rights_status: Mapped[str] = mapped_column(Text, server_default=text("'RIGHTS_UNKNOWN'"))
    rights_expires_at: Mapped[datetime | None] = mapped_column()
    legal_signoff_ref: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    approved_at: Mapped[datetime | None] = mapped_column()
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_demo: Mapped[bool] = mapped_column(server_default=text("false"))


class ContentAttribution(IdMixin, AuditMixin, Base):
    __tablename__ = "content_attributions"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012 - SQLAlchemy declarative attribute
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    language: Mapped[str] = mapped_column(Text)
    template_text: Mapped[str] = mapped_column(Text)
    placement: Mapped[str] = mapped_column(Text)
