from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Keeps construction by field name working for fields that declare env aliases.
        populate_by_name=True,
    )

    # "fake" swaps Gemini for a deterministic mock LLM (dev/UI testing only).
    llm_mode: Literal["gemini", "fake"] = "gemini"
    gemini_api_key: SecretStr = Field(default=SecretStr(""))
    gemini_model: str = Field(default="gemini-3.8-flash", min_length=1)
    gemini_timeout_seconds: float = Field(default=60.0, gt=0)
    gemini_max_retries: int = Field(default=3, ge=0)
    gemini_retry_base_delay: float = Field(default=1.0, ge=0.0)
    gemini_retry_max_delay: float = Field(default=20.0, ge=0.0)
    gemini_parse_retries: int = Field(default=1, ge=0)
    evidence_correction_retries: int = Field(default=1, ge=0)
    # AliasChoices order is precedence: the new name wins; AGENT3_CONCURRENCY is the
    # deprecated pre-rename name, still accepted so existing .env files keep working.
    review_intelligence_concurrency: int = Field(
        default=2,
        ge=1,
        validation_alias=AliasChoices("REVIEW_INTELLIGENCE_CONCURRENCY", "AGENT3_CONCURRENCY"),
    )
    recurring_min_mentions: int = Field(default=2, ge=1)
    log_level: str = "INFO"
    database_url: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
