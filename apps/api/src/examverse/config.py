"""Settings, read from the environment (see .env.example)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://examverse:examverse_dev_only@localhost:5432/examverse"
    jwt_secret: str = Field(default="local-development-secret-change-me-0123456789", min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    secure_cookies: bool = False
    cors_origins: list[str] = []

    # Accounts
    adult_age: int = 18
    privacy_notice_version: str = "2026-12"

    # Documents (private uploads)
    max_upload_bytes: int = 10 * 1024 * 1024
    max_documents_per_user: int = 50

    # Review and similarity thresholds
    classification_review_threshold: float = 0.75
    near_threshold: float = 0.7
    concept_threshold: float = 0.2

    # AI gateway. The local provider needs no network and is the default.
    ai_provider: str = "local"
    ai_classify_model: str = "claude-haiku-5-5"
    ai_explain_model: str = "claude-sonnet-5-5"
    ai_monthly_token_budget: int = 2_000_000
    ai_timeout_seconds: float = 30.0

    # Development helpers
    expose_dev_outbox: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
