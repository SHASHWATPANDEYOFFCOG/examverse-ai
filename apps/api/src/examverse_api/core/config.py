"""Application settings. Every value comes from the environment (prefix EXAMVERSE_) or a local .env file.

Secrets are SecretStr so they never appear in reprs or logs. Production-only guards live in `_check_production`.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]
ApiRole = Literal["api", "exam"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EXAMVERSE_", env_file=".env", extra="ignore")

    environment: Environment = "development"
    api_role: ApiRole = "api"
    debug: bool = False

    # Database: the app connects as app_rw (api) or app_exam (exam pool); migrations use the owner URL.
    database_url: SecretStr
    database_public_url: SecretStr | None = None  # app_public_ro pool; public read paths arrive in M2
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

    # Observability
    otel_exporter_otlp_endpoint: str | None = None
    service_name: str = "examverse-api"

    @model_validator(mode="after")
    def _check_production(self) -> Self:
        if self.environment == "production":
            if self.debug:
                raise ValueError("debug must be off in production")
            if not self.cookie_secure:
                raise ValueError("cookie_secure must be on in production")
            if any(o.startswith("http://") for o in self.allowed_origins):
                raise ValueError("production origins must be https")
            if self.jwt_key_id.startswith("dev"):
                raise ValueError("production must not use a development signing key id")
        if not self.is_dev_like and self.rate_limit_multiplier != 1:
            raise ValueError("rate_limit_multiplier must be 1 outside development and test")
        return self

    @property
    def is_dev_like(self) -> bool:
        return self.environment in ("development", "test")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # values come from the environment
