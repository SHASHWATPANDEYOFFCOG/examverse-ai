"""Foundation: extensions, schemas, group roles and grants, identity and platform tables, seeds.

Revision ID: 0001_foundation
Revises:
Create Date: 2026-12-14

Matches DATABASE_DESIGN §1, §2, §10, §11 (audit immutability). The `vector` extension is created in M4 (pgvector is
not needed before then and is not available in the Windows development binaries; see docs/milestones/M1_PLAN.md).
Group roles are created here (NOLOGIN); login users are created by operations and granted membership.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import uuid_utils
from alembic import op
from sqlalchemy import text

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None

GROUP_ROLES = ("app_rw", "app_public_ro", "app_exam", "app_readonly_analytics")
NOTICES_DIR = Path(__file__).resolve().parents[2] / "src" / "examverse_api" / "identity" / "data" / "notices"

SCHEMA_SQL = r"""
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE SCHEMA IF NOT EXISTS identity;
CREATE SCHEMA IF NOT EXISTS platform;

CREATE FUNCTION platform.set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at := now(); RETURN NEW; END $$;

CREATE FUNCTION platform.raise_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'table %.% is append-only', TG_TABLE_SCHEMA, TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege'; END $$;

-- identity -----------------------------------------------------------------------------------------------------
CREATE TABLE identity.users (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  email citext NULL,
  email_verified_at timestamptz NULL,
  phone_e164 text NULL CHECK (phone_e164 IS NULL OR phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
  password_hash text NULL,
  display_name text NOT NULL CHECK (char_length(display_name) BETWEEN 1 AND 80),
  date_of_birth date NULL,
  age_band text NOT NULL CHECK (age_band IN ('UNKNOWN','MINOR','ADULT')),
  account_state text NOT NULL CHECK (account_state IN ('PENDING_EMAIL','PENDING_GUARDIAN_CONSENT','ACTIVE','ACTIVE_MINOR',
    'RESTRICTED','SUSPENDED','PENDING_DELETION','DELETED')),
  preferred_language text NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en','hi')),
  ui_preferences jsonb NOT NULL DEFAULT '{}',
  totp_secret_enc bytea NULL,
  totp_enabled_at timestamptz NULL,
  totp_last_step bigint NULL,
  failed_login_count smallint NOT NULL DEFAULT 0,
  locked_until timestamptz NULL,
  last_active_at timestamptz NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id),
  deleted_at timestamptz NULL,
  version integer NOT NULL DEFAULT 1,
  CHECK (account_state <> 'ACTIVE_MINOR' OR age_band = 'MINOR')
);
CREATE UNIQUE INDEX users_email_uq ON identity.users (email) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX users_phone_uq ON identity.users (phone_e164) WHERE deleted_at IS NULL;
CREATE INDEX users_state_idx ON identity.users (account_state);
CREATE INDEX users_last_active_idx ON identity.users (last_active_at) WHERE deleted_at IS NULL;
CREATE INDEX users_created_by_idx ON identity.users (created_by);
CREATE TRIGGER users_updated_at BEFORE UPDATE ON identity.users FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE identity.roles (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  code text NOT NULL UNIQUE CHECK (code IN ('SUPER_ADMIN','ADMIN','CONTENT_MANAGER','QUESTION_REVIEWER','STUDENT','GUARDIAN')),
  description text NOT NULL,
  requires_totp boolean NOT NULL
);

CREATE TABLE identity.user_roles (
  user_id uuid NOT NULL REFERENCES identity.users(id) ON DELETE CASCADE,
  role_id uuid NOT NULL REFERENCES identity.roles(id),
  granted_by uuid NULL REFERENCES identity.users(id),
  granted_at timestamptz NOT NULL DEFAULT now(),
  revoked_at timestamptz NULL,
  PRIMARY KEY (user_id, role_id)
);
CREATE INDEX user_roles_role_idx ON identity.user_roles (role_id) WHERE revoked_at IS NULL;
CREATE INDEX user_roles_granted_by_idx ON identity.user_roles (granted_by);

CREATE TABLE identity.user_devices (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id uuid NOT NULL REFERENCES identity.users(id) ON DELETE CASCADE,
  device_label text NOT NULL,
  platform text NOT NULL CHECK (platform IN ('ANDROID','IOS','WINDOWS','MACOS','LINUX','OTHER')),
  first_seen_at timestamptz NOT NULL,
  last_seen_at timestamptz NOT NULL,
  push_subscription_enc bytea NULL
);
CREATE INDEX user_devices_user_idx ON identity.user_devices (user_id);

CREATE TABLE identity.user_sessions (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id uuid NOT NULL REFERENCES identity.users(id) ON DELETE CASCADE,
  device_id uuid NULL REFERENCES identity.user_devices(id),
  refresh_token_hash bytea NOT NULL UNIQUE,
  previous_token_hash bytea NULL,
  family_id uuid NOT NULL,
  amr jsonb NOT NULL DEFAULT '["pwd"]',
  rotated_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  idle_expires_at timestamptz NOT NULL,
  revoked_at timestamptz NULL,
  revoke_reason text NULL CHECK (revoke_reason IN ('LOGOUT','REUSE_DETECTED','ADMIN','PASSWORD_CHANGE','EXPIRED','SESSION_LIMIT','USER')),
  ip_hash bytea NULL,
  user_agent_summary text NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX user_sessions_user_active_idx ON identity.user_sessions (user_id) WHERE revoked_at IS NULL;
CREATE INDEX user_sessions_family_idx ON identity.user_sessions (family_id);
CREATE INDEX user_sessions_prev_idx ON identity.user_sessions (previous_token_hash);
CREATE INDEX user_sessions_device_idx ON identity.user_sessions (device_id);

CREATE TABLE identity.guardians (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  child_user_id uuid NOT NULL REFERENCES identity.users(id),
  guardian_user_id uuid NULL REFERENCES identity.users(id),
  contact_email citext NULL,
  contact_phone_e164 text NULL,
  relationship text NOT NULL CHECK (relationship IN ('PARENT','LEGAL_GUARDIAN')),
  status text NOT NULL CHECK (status IN ('INVITED','VERIFYING','VERIFIED','CONSENT_GIVEN','CONSENT_WITHDRAWN','REJECTED','EXPIRED')),
  invite_token_hash bytea NULL UNIQUE,
  invite_expires_at timestamptz NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id),
  version integer NOT NULL DEFAULT 1,
  CHECK (contact_email IS NOT NULL OR contact_phone_e164 IS NOT NULL),
  CHECK (guardian_user_id IS NULL OR guardian_user_id <> child_user_id)
);
CREATE UNIQUE INDEX guardians_active_child_uq ON identity.guardians (child_user_id)
  WHERE status IN ('INVITED','VERIFYING','VERIFIED','CONSENT_GIVEN');
CREATE INDEX guardians_child_idx ON identity.guardians (child_user_id);
CREATE INDEX guardians_guardian_idx ON identity.guardians (guardian_user_id);
CREATE INDEX guardians_created_by_idx ON identity.guardians (created_by);
CREATE TRIGGER guardians_updated_at BEFORE UPDATE ON identity.guardians FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE identity.guardian_verifications (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  guardian_id uuid NOT NULL REFERENCES identity.guardians(id),
  method text NOT NULL CHECK (method IN ('EXISTING_VERIFIED_ADULT_ACCOUNT','DIGILOCKER_AGE_TOKEN','VIRTUAL_TOKEN_PROVIDER',
    'MANUAL_DOCUMENT_REVIEW','DEV_STUB')),
  outcome text NOT NULL CHECK (outcome IN ('PENDING','PASSED','FAILED')),
  evidence_ref text NULL,
  verified_by uuid NULL REFERENCES identity.users(id),
  verified_at timestamptz NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX guardian_verifications_guardian_idx ON identity.guardian_verifications (guardian_id);
CREATE INDEX guardian_verifications_verified_by_idx ON identity.guardian_verifications (verified_by);

CREATE TABLE identity.privacy_notices (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  notice_type text NOT NULL CHECK (notice_type IN ('GENERAL','CHILD_GUARDIAN','COOKIE','AI_PROCESSING')),
  language text NOT NULL CHECK (language IN ('en','hi')),
  version text NOT NULL,
  body_markdown text NOT NULL,
  effective_from timestamptz NOT NULL,
  retired_at timestamptz NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id),
  UNIQUE (notice_type, language, version)
);

CREATE TABLE identity.consent_records (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  data_principal_user_id uuid NOT NULL REFERENCES identity.users(id),
  given_by_user_id uuid NOT NULL REFERENCES identity.users(id),
  guardian_id uuid NULL REFERENCES identity.guardians(id),
  purpose text NOT NULL CHECK (purpose IN ('ACCOUNT','LEARNING_ANALYTICS','PRODUCT_ANALYTICS','EMAIL_UPDATES',
    'PRIVATE_UPLOAD_PROCESSING','AI_EXPLANATIONS')),
  action text NOT NULL CHECK (action IN ('GRANT','WITHDRAW')),
  notice_id uuid NOT NULL REFERENCES identity.privacy_notices(id),
  method text NOT NULL CHECK (method IN ('CHECKBOX','GUARDIAN_FLOW','SETTINGS_PAGE','ADMIN_ON_REQUEST')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX consent_records_principal_idx ON identity.consent_records (data_principal_user_id, purpose, created_at DESC);
CREATE INDEX consent_records_given_by_idx ON identity.consent_records (given_by_user_id);
CREATE INDEX consent_records_guardian_idx ON identity.consent_records (guardian_id);
CREATE INDEX consent_records_notice_idx ON identity.consent_records (notice_id);
CREATE TRIGGER consent_records_append_only BEFORE UPDATE OR DELETE ON identity.consent_records
  FOR EACH ROW EXECUTE FUNCTION platform.raise_immutable();

CREATE TABLE identity.data_subject_requests (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id uuid NOT NULL REFERENCES identity.users(id),
  requested_by_user_id uuid NOT NULL REFERENCES identity.users(id),
  request_type text NOT NULL CHECK (request_type IN ('ACCESS','CORRECTION','ERASURE','CONSENT_WITHDRAWAL','GRIEVANCE','NOMINATION')),
  status text NOT NULL CHECK (status IN ('RECEIVED','VERIFYING','IN_PROGRESS','COMPLETED','REJECTED')),
  details text NULL CHECK (details IS NULL OR char_length(details) <= 4000),
  due_at timestamptz NOT NULL,
  completed_at timestamptz NULL,
  export_object_key text NULL,
  rejection_reason text NULL,
  handled_by uuid NULL REFERENCES identity.users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id),
  version integer NOT NULL DEFAULT 1
);
CREATE INDEX dsr_status_due_idx ON identity.data_subject_requests (status, due_at);
CREATE INDEX dsr_user_idx ON identity.data_subject_requests (user_id);
CREATE INDEX dsr_requested_by_idx ON identity.data_subject_requests (requested_by_user_id);
CREATE INDEX dsr_handled_by_idx ON identity.data_subject_requests (handled_by);
CREATE INDEX dsr_created_by_idx ON identity.data_subject_requests (created_by);
CREATE TRIGGER dsr_updated_at BEFORE UPDATE ON identity.data_subject_requests FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

-- platform -----------------------------------------------------------------------------------------------------
CREATE TABLE platform.audit_logs (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
  occurred_at timestamptz NOT NULL DEFAULT now(),
  actor_user_id uuid NULL,
  actor_role text NULL,
  action text NOT NULL,
  entity_type text NOT NULL,
  entity_id uuid NULL,
  request_id text NULL,
  before jsonb NULL,
  after jsonb NULL,
  ip_hash bytea NULL,
  prev_hash bytea NULL,
  row_hash bytea NOT NULL
);
CREATE INDEX audit_logs_entity_idx ON platform.audit_logs (entity_type, entity_id, occurred_at DESC);
CREATE INDEX audit_logs_actor_idx ON platform.audit_logs (actor_user_id, occurred_at DESC);
CREATE INDEX audit_logs_occurred_idx ON platform.audit_logs (occurred_at);
CREATE TRIGGER audit_logs_no_mutation BEFORE UPDATE OR DELETE ON platform.audit_logs
  FOR EACH ROW EXECUTE FUNCTION platform.raise_immutable();
CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON platform.audit_logs
  FOR EACH STATEMENT EXECUTE FUNCTION platform.raise_immutable();

CREATE TABLE platform.feature_flags (
  key text PRIMARY KEY,
  enabled boolean NOT NULL,
  rules jsonb NULL,
  description text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id),
  version integer NOT NULL DEFAULT 1
);
CREATE TRIGGER feature_flags_updated_at BEFORE UPDATE ON platform.feature_flags FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE platform.system_settings (
  key text PRIMARY KEY,
  value jsonb NOT NULL,
  schema_version smallint NOT NULL,
  description text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id),
  version integer NOT NULL DEFAULT 1
);
CREATE TRIGGER system_settings_updated_at BEFORE UPDATE ON platform.system_settings FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE platform.notifications (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id uuid NOT NULL REFERENCES identity.users(id) ON DELETE CASCADE,
  channel text NOT NULL CHECK (channel IN ('EMAIL','IN_APP','PUSH')),
  template_key text NOT NULL,
  payload jsonb NOT NULL,
  status text NOT NULL CHECK (status IN ('QUEUED','SENT','FAILED','READ')),
  sent_at timestamptz NULL,
  read_at timestamptz NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notifications_user_idx ON platform.notifications (user_id, created_at DESC);
CREATE INDEX notifications_queued_idx ON platform.notifications (status) WHERE status = 'QUEUED';

CREATE TABLE platform.outbox_events (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  event_type text NOT NULL,
  aggregate_type text NOT NULL,
  aggregate_id uuid NOT NULL,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz NULL,
  attempts smallint NOT NULL DEFAULT 0
);
CREATE INDEX outbox_unpublished_idx ON platform.outbox_events (created_at) WHERE published_at IS NULL;
"""

GRANTS_SQL = r"""
GRANT USAGE ON SCHEMA identity, platform TO app_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA identity TO app_rw;
REVOKE UPDATE, DELETE ON identity.consent_records FROM app_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON platform.feature_flags, platform.system_settings, platform.notifications,
  platform.outbox_events TO app_rw;
GRANT SELECT, INSERT ON platform.audit_logs TO app_rw;
REVOKE UPDATE, DELETE, TRUNCATE ON platform.audit_logs FROM PUBLIC, app_rw, app_exam;
GRANT USAGE ON SCHEMA platform TO app_exam;
GRANT INSERT ON platform.audit_logs, platform.outbox_events TO app_exam;
GRANT SELECT ON platform.feature_flags TO app_exam;
"""


def _exec_script(sql: str) -> None:
    """asyncpg prepares each statement, so scripts are split on semicolons that end a line.
    Function bodies in this file keep their inner semicolons mid-line."""
    for stmt in re.split(r";\s*\n", sql):
        cleaned = "\n".join(line for line in stmt.splitlines() if not line.strip().startswith("--")).strip()
        if cleaned:
            op.execute(text(cleaned.rstrip(";")))


def _create_group_roles() -> None:
    for role in GROUP_ROLES:  # constant identifiers defined in this file, never user input
        op.execute(
            text(
                f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN "  # noqa: S608 - constant role names
                f"CREATE ROLE {role} NOLOGIN; END IF; END $$;"
            )
        )


def _uuid() -> str:
    return str(uuid.UUID(bytes=uuid_utils.uuid7().bytes))


def _seed() -> None:
    conn = op.get_bind()
    roles = [
        ("SUPER_ADMIN", "Owner: everything incl. role grants and system settings", True),
        ("ADMIN", "Operations lead: rights approval, takedowns, AI configuration, users", True),
        ("CONTENT_MANAGER", "Content operations: admin uploads, question editing, syllabi, coverage", False),
        ("QUESTION_REVIEWER", "Subject expert: review queues", False),
        ("STUDENT", "Learner", False),
        ("GUARDIAN", "Parent or legal guardian giving consent for a minor", False),
    ]
    for code, desc, totp in roles:
        conn.execute(
            text("INSERT INTO identity.roles (id, code, description, requires_totp) VALUES (:id, :c, :d, :t)"),
            {"id": _uuid(), "c": code, "d": desc, "t": totp},
        )
    flags = [
        (
            "identity.minor_registration.enabled",
            False,
            "Allow under-18 registration. Off by default; enable in development. Production stays off until the "
            "guardian verification method is approved (PROGRESS Q5).",
        ),
        (
            "ai.provider.gemini.enabled",
            False,
            "Kill switch for Gemini (ADR-014). Production also needs ai_providers.production_allowed.",
        ),
        (
            "analytics.public_exam.enabled",
            False,
            "Public exam analytics; off until counsel answers (CONTENT_RIGHTS_POLICY §10 Q3).",
        ),
    ]
    for key, enabled, desc in flags:
        conn.execute(
            text("INSERT INTO platform.feature_flags (key, enabled, description) VALUES (:k, :e, :d)"),
            {"k": key, "e": enabled, "d": desc},
        )
    for notice_type in ("GENERAL", "CHILD_GUARDIAN"):
        for lang in ("en", "hi"):
            body = (NOTICES_DIR / f"{notice_type}.{lang}.md").read_text(encoding="utf-8")
            conn.execute(
                text(
                    "INSERT INTO identity.privacy_notices (id, notice_type, language, version, body_markdown, effective_from) "
                    "VALUES (:id, :t, :l, '0.1-draft', :b, now())"
                ),
                {"id": _uuid(), "t": notice_type, "l": lang, "b": body},
            )


def upgrade() -> None:
    _create_group_roles()
    _exec_script(SCHEMA_SQL)
    _exec_script(GRANTS_SQL)
    _seed()


def downgrade() -> None:
    # Initial revision: removing it drops the foundation schemas. Never run against production data (project rules).
    op.execute(text("DROP SCHEMA IF EXISTS platform CASCADE"))
    op.execute(text("DROP SCHEMA IF EXISTS identity CASCADE"))
