"""Identity and privacy tables (DATABASE_DESIGN §2). Constraints and indexes are defined in the migration."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, LargeBinary, SmallInteger, Text, text
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from examverse_api.core.db import Base
from examverse_api.core.ids import new_id

SCHEMA = "identity"


class RoleCode(StrEnum):
    SUPER_ADMIN = "SUPER_ADMIN"
    ADMIN = "ADMIN"
    CONTENT_MANAGER = "CONTENT_MANAGER"
    QUESTION_REVIEWER = "QUESTION_REVIEWER"
    STUDENT = "STUDENT"
    GUARDIAN = "GUARDIAN"


STAFF_ROLES = frozenset({RoleCode.SUPER_ADMIN, RoleCode.ADMIN, RoleCode.CONTENT_MANAGER, RoleCode.QUESTION_REVIEWER})
TOTP_REQUIRED_ROLES = frozenset({RoleCode.SUPER_ADMIN, RoleCode.ADMIN})


class AgeBand(StrEnum):
    UNKNOWN = "UNKNOWN"
    MINOR = "MINOR"
    ADULT = "ADULT"


class AccountState(StrEnum):
    PENDING_EMAIL = "PENDING_EMAIL"
    PENDING_GUARDIAN_CONSENT = "PENDING_GUARDIAN_CONSENT"
    ACTIVE = "ACTIVE"
    ACTIVE_MINOR = "ACTIVE_MINOR"
    RESTRICTED = "RESTRICTED"
    SUSPENDED = "SUSPENDED"
    PENDING_DELETION = "PENDING_DELETION"
    DELETED = "DELETED"


class ConsentPurpose(StrEnum):
    ACCOUNT = "ACCOUNT"
    LEARNING_ANALYTICS = "LEARNING_ANALYTICS"
    PRODUCT_ANALYTICS = "PRODUCT_ANALYTICS"
    EMAIL_UPDATES = "EMAIL_UPDATES"
    PRIVATE_UPLOAD_PROCESSING = "PRIVATE_UPLOAD_PROCESSING"
    AI_EXPLANATIONS = "AI_EXPLANATIONS"


class GuardianStatus(StrEnum):
    INVITED = "INVITED"
    VERIFYING = "VERIFYING"
    VERIFIED = "VERIFIED"
    CONSENT_GIVEN = "CONSENT_GIVEN"
    CONSENT_WITHDRAWN = "CONSENT_WITHDRAWN"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    email: Mapped[str | None] = mapped_column(CITEXT)
    email_verified_at: Mapped[datetime | None]
    phone_e164: Mapped[str | None] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    date_of_birth: Mapped[date | None]
    age_band: Mapped[str] = mapped_column(Text)
    account_state: Mapped[str] = mapped_column(Text)
    preferred_language: Mapped[str] = mapped_column(Text, server_default=text("'en'"))
    ui_preferences: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    totp_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    totp_enabled_at: Mapped[datetime | None]
    totp_last_step: Mapped[int | None]
    failed_login_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    locked_until: Mapped[datetime | None]
    last_active_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    deleted_at: Mapped[datetime | None]
    version: Mapped[int] = mapped_column(server_default=text("1"))


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(Text, unique=True)
    description: Mapped[str] = mapped_column(Text)
    requires_totp: Mapped[bool]


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.roles.id"), primary_key=True)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    granted_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    revoked_at: Mapped[datetime | None]


class UserSession(Base):
    """One row per refresh-token family."""

    __tablename__ = "user_sessions"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"))
    device_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    refresh_token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    previous_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    amr: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[\"pwd\"]'::jsonb"))
    rotated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    expires_at: Mapped[datetime]
    idle_expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    revoke_reason: Mapped[str | None] = mapped_column(Text)
    ip_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    user_agent_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class Guardian(Base):
    __tablename__ = "guardians"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    child_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"))
    guardian_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"))
    contact_email: Mapped[str | None] = mapped_column(CITEXT)
    contact_phone_e164: Mapped[str | None] = mapped_column(Text)
    relationship: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    invite_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary, unique=True)
    invite_expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    version: Mapped[int] = mapped_column(server_default=text("1"))


class GuardianVerification(Base):
    __tablename__ = "guardian_verifications"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    guardian_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.guardians.id"))
    method: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    evidence_ref: Mapped[str | None] = mapped_column(Text)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    verified_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class PrivacyNotice(Base):
    __tablename__ = "privacy_notices"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    notice_type: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    body_markdown: Mapped[str] = mapped_column(Text)
    effective_from: Mapped[datetime]
    retired_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class ConsentRecord(Base):
    """Append-only; a withdrawal is a new row."""

    __tablename__ = "consent_records"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    data_principal_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"))
    given_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"))
    guardian_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.guardians.id"))
    purpose: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    notice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.privacy_notices.id"))
    method: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class DataSubjectRequest(Base):
    __tablename__ = "data_subject_requests"
    __table_args__ = {"schema": SCHEMA}  # noqa: RUF012
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"))
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id"))
    request_type: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    details: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime]
    completed_at: Mapped[datetime | None]
    export_object_key: Mapped[str | None] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    handled_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    version: Mapped[int] = mapped_column(server_default=text("1"))
