"""Application settings. Every value comes from the environment (prefix EXAMVERSE_) or a local .env file.

Secrets are SecretStr so they never appear in reprs or logs. Guards for deployed environments (staging and
production) live in `_check_deployed`. EXAMVERSE_ENVIRONMENT has no default: a deploy that forgets it must fail to
start, not quietly run as "development" with the dev mailbox and the stub guardian verifier switched on.
"""

from __future__ import annotations

import binascii
from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]
ApiRole = Literal["api", "exam"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EXAMVERSE_", env_file=".env", extra="ignore")

    environment: Environment
    api_role: ApiRole = "api"
    debug: bool = False

    # Database: the app connects as app_rw (api) or app_exam (exam pool); migrations use the owner URL.
    database_url: SecretStr
    # app_public_ro pool (read-only, row-level security): every public content read. Required for the api role in
    # deployed environments. Never falls back to the read-write pool.
    database_public_url: SecretStr | None = None
    db_public_pool_size: int = Field(default=10, ge=1, le=200)
    db_pool_size: int = Field(default=10, ge=1, le=200)
    db_statement_timeout_ms: int = Field(default=5000, ge=100)

    valkey_url: SecretStr | None = None

    # Tokens
    jwt_private_key_pem: SecretStr
    jwt_key_id: str = "dev-1"
    jwt_issuer: str = "examverse"
    jwt_audience: str = "examverse-api"
    access_token_ttl_seconds: int = Field(default=600, ge=60, le=900)
    student_session_idle_seconds: int = 7 * 24 * 3600
    student_session_absolute_seconds: int = 30 * 24 * 3600
    staff_session_idle_seconds: int = 30 * 60
    staff_session_absolute_seconds: int = 12 * 3600
    max_sessions_student: int = 5
    max_sessions_staff: int = 2

    # Keys for app-level crypto (base64url, 32 bytes each)
    data_encryption_key: SecretStr  # AES-256-GCM for TOTP secrets
    hmac_key: SecretStr  # CSRF tokens, IP hashing, cursors

    # Password hashing (Argon2id). Tests lower memory to stay fast; production values are benchmarked in M1 report.
    argon2_time_cost: int = Field(default=3, ge=1)
    argon2_memory_kib: int = Field(default=65536, ge=1024)
    argon2_parallelism: int = Field(default=1, ge=1)
    breached_password_check: Literal["off", "hibp_range"] = "off"  # noqa: S105 - a mode name

    # Web
    public_base_url: str = "http://localhost:3000"
    allowed_origins: list[str] = ["http://localhost:3000"]
    cookie_secure: bool = True

    # Login protection
    login_max_failures: int = 5
    login_lockout_base_seconds: int = 30
    # Scales every per-IP rate limit. Only the local end-to-end stack raises it (many accounts from one IP);
    # it must stay 1 outside development and test.
    rate_limit_multiplier: int = Field(default=1, ge=1, le=1000)
    # Per signed-in user, across every authenticated endpoint (spec J1: limits per user, IP and endpoint). Generous
    # for a person, tight for a script scraping through one account.
    user_rate_limit: int = Field(default=600, ge=10)
    user_rate_window_seconds: int = Field(default=300, ge=10)

    # Development-only routes (the dev mailbox). A second, explicit opt-in on top of a dev-like environment.
    enable_dev_routes: bool = False

    # Observability
    otel_exporter_otlp_endpoint: str | None = None
    service_name: str = "examverse-api"

    @model_validator(mode="after")
    def _check_deployed(self) -> Self:
        if not self.is_dev_like:
            problems = _deployed_problems(self)
            if problems:
                raise ValueError(f"{self.environment} settings refused: " + "; ".join(problems))
        return self

    @property
    def is_dev_like(self) -> bool:
        return self.environment in ("development", "test")


def _key_bytes(secret: SecretStr) -> int:
    from examverse_api.core.crypto import b64url_decode

    try:
        return len(b64url_decode(secret.get_secret_value()))
    except (binascii.Error, ValueError):
        return 0


def _deployed_problems(s: Settings) -> list[str]:
    """Everything that must hold in staging and production. Each message names the setting, never its value."""
    out: list[str] = []
    if s.debug:
        out.append("debug must be off")
    if not s.cookie_secure:
        out.append("cookie_secure must be on")
    if any(not o.startswith("https://") for o in s.allowed_origins):
        out.append("allowed_origins must be https")
    if not s.public_base_url.startswith("https://"):
        out.append("public_base_url must be https (it is used in emailed links)")
    if s.jwt_key_id.startswith("dev"):
        out.append("must not use a development signing key id")
    if s.valkey_url is None:
        out.append("valkey_url is required (in-process rate limits multiply by the number of workers)")
    if s.breached_password_check == "off":  # noqa: S105 - a mode name
        out.append("breached_password_check must be on")
    if _key_bytes(s.hmac_key) != 32:
        out.append("hmac_key must be 32 bytes, base64url")
    if _key_bytes(s.data_encryption_key) != 32:
        out.append("data_encryption_key must be 32 bytes, base64url")
    if s.rate_limit_multiplier != 1:
        out.append("rate_limit_multiplier must be 1")
    if s.api_role == "api" and s.database_public_url is None:
        out.append("database_public_url is required (public content is read only through the app_public_ro pool)")
    if s.enable_dev_routes:
        out.append("enable_dev_routes is for development and test only")
    return out


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # values come from the environment
