"""Request/response models. Inputs forbid unknown fields (mass assignment, V15.3.3); outputs list fields explicitly."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,253}\.[^@\s.]{2,63}$")


def _email(value: str) -> str:
    value = value.strip()
    if not _EMAIL.match(value) or len(value) > 254:
        raise ValueError("Enter a valid email address.")
    return value


Email = Annotated[str, AfterValidator(_email)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Password = Annotated[str, StringConstraints(min_length=1, max_length=256)]  # policy checked in service
Language = Literal["en", "hi"]
Purpose = Literal[
    "ACCOUNT",
    "LEARNING_ANALYTICS",
    "PRODUCT_ANALYTICS",
    "EMAIL_UPDATES",
    "PRIVATE_UPLOAD_PROCESSING",
    "AI_EXPLANATIONS",
]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConsentIn(In):
    purpose: Purpose
    notice_id: uuid.UUID


class RegisterIn(In):
    email: Email
    password: Password
    display_name: DisplayName
    date_of_birth: date
    preferred_language: Language = "en"
    account_type: Literal["STUDENT", "GUARDIAN"] = "STUDENT"
    consents: list[ConsentIn] = Field(default_factory=list, max_length=6)


class LoginIn(In):
    email: Email
    password: Password
    totp_code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None


class TokenIn(In):
    token: Annotated[str, StringConstraints(min_length=10, max_length=512)]


class ForgotIn(In):
    email: Email


class ResetIn(In):
    token: Annotated[str, StringConstraints(min_length=10, max_length=512)]
    new_password: Password


class PasswordChangeIn(In):
    current_password: Password
    new_password: Password
    end_other_sessions: bool = True


class TotpConfirmIn(In):
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]


class ReauthIn(In):
    password: Password


class UserOut(BaseModel):
    id: uuid.UUID
    email: str | None
    display_name: str
    account_state: str
    age_band: str
    preferred_language: str
    email_verified: bool
    totp_enabled: bool


class MeOut(BaseModel):
    user: UserOut
    roles: list[str]
    mfa_satisfied: bool
    requires_totp_setup: bool
    csrf_token: str


class LoginOut(BaseModel):
    user: UserOut | None
    roles: list[str]
    requires_totp: bool = False


class SessionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    rotated_at: datetime
    user_agent_summary: str | None
    current: bool


class TotpSetupOut(BaseModel):
    otpauth_uri: str


# ---- consent / guardians -------------------------------------------------------------------------------------
class NoticeOut(BaseModel):
    id: uuid.UUID
    notice_type: str
    language: str
    version: str
    body_markdown: str


class GuardianInviteIn(In):
    contact_email: Email
    relationship: Literal["PARENT", "LEGAL_GUARDIAN"]


class GuardianInviteOut(BaseModel):
    guardian_id: uuid.UUID
    status: str
    expires_at: datetime


class GuardianTokenInfoOut(BaseModel):
    child_initial: str
    relationship: str
    status: str
    notice: NoticeOut
    purposes: list[str]
    verification_methods: list[str]


class GuardianVerifyIn(In):
    method: Literal["DEV_STUB", "DIGILOCKER_AGE_TOKEN", "VIRTUAL_TOKEN_PROVIDER", "MANUAL_DOCUMENT_REVIEW"]
    evidence: Annotated[str, StringConstraints(max_length=512)] | None = None


class GuardianVerifyOut(BaseModel):
    outcome: str
    status: str


class PurposeDecision(In):
    purpose: Purpose
    grant: bool


class GuardianDecisionIn(In):
    purposes: list[PurposeDecision] = Field(min_length=1, max_length=6)
    notice_id: uuid.UUID


class GuardianDecisionOut(BaseModel):
    guardian_status: str
    child_account_state: str


class ChildOut(BaseModel):
    guardian_id: uuid.UUID
    child_user_id: uuid.UUID
    child_display_name: str
    status: str
    consents: dict[str, bool]


class ConsentRecordOut(BaseModel):
    id: uuid.UUID
    data_principal_user_id: uuid.UUID
    purpose: str
    action: str
    method: str
    notice_id: uuid.UUID
    created_at: datetime


class WithdrawIn(In):
    purpose: Purpose
    child_user_id: uuid.UUID | None = None


class WithdrawOut(BaseModel):
    purpose: str
    effect: str


class PrivacyRequestIn(In):
    request_type: Literal["ACCESS", "CORRECTION", "ERASURE", "CONSENT_WITHDRAWAL", "GRIEVANCE", "NOMINATION"]
    details: Annotated[str, StringConstraints(max_length=4000)] | None = None


class PrivacyRequestOut(BaseModel):
    id: uuid.UUID
    request_type: str
    status: str
    due_at: datetime
    created_at: datetime


# ---- admin -----------------------------------------------------------------------------------------------------
class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str | None
    display_name: str
    account_state: str
    age_band: str
    roles: list[str]
    created_at: datetime
    version: int  # send back with any change (optimistic concurrency)
    totp_enabled: bool


class AdminChangeIn(In):
    """Every admin change to an account re-checks the admin's password and names the version it was based on."""

    password: Password
    version: int


class RoleChangeIn(AdminChangeIn):
    role: Literal["SUPER_ADMIN", "ADMIN", "CONTENT_MANAGER", "QUESTION_REVIEWER", "STUDENT", "GUARDIAN"]
    action: Literal["GRANT", "REVOKE"]


class SuspendIn(AdminChangeIn):
    reason: Annotated[str, StringConstraints(min_length=3, max_length=500)]


class TotpResetIn(AdminChangeIn):
    reason: Annotated[str, StringConstraints(min_length=3, max_length=500)]
