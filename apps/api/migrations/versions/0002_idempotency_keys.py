"""Idempotency keys for non-idempotent writes (backend rules; API_DOCUMENTATION §1).

Revision ID: 0002_idempotency_keys
Revises: 0001_foundation
Create Date: 2026-12-15

Stored responses contain only what the endpoint already returned to the same caller, and expire after 48 hours.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "0002_idempotency_keys"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None

UPGRADE = (
    """
    CREATE TABLE platform.idempotency_keys (
      scope text NOT NULL CHECK (char_length(scope) BETWEEN 1 AND 100),
      route text NOT NULL CHECK (char_length(route) BETWEEN 1 AND 300),
      key text NOT NULL CHECK (key ~ '^[A-Za-z0-9_-]{16,64}$'),
      request_hash bytea NOT NULL CHECK (octet_length(request_hash) = 32),
      status_code smallint NOT NULL CHECK (status_code BETWEEN 200 AND 299),
      response_body jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      expires_at timestamptz NOT NULL,
      PRIMARY KEY (scope, route, key)
    )
    """,
    "CREATE INDEX ix_idempotency_keys_expires_at ON platform.idempotency_keys (expires_at)",
    "GRANT SELECT, INSERT, DELETE ON platform.idempotency_keys TO app_rw",
    # The exam pool needs it for attempt submission (M5).
    "GRANT SELECT, INSERT, DELETE ON platform.idempotency_keys TO app_exam",
)


def upgrade() -> None:
    for stmt in UPGRADE:
        op.execute(text(stmt))


def downgrade() -> None:
    op.execute(text("DROP TABLE platform.idempotency_keys"))
