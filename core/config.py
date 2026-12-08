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
    # PDF Agent 3 prompt INPUT "Supported Language"; output fields stay English.
    review_intelligence_supported_languages: str = Field(
        default="English, Tamil, Hindi", min_length=1
    )

    # Review Response Intelligence Agent (Agent 4). Env names are the upper-cased field names.
    # PDF B.5/B.10 require a configurable threshold; 0.85 cosine similarity is our default.
    response_similarity_threshold: float = Field(default=0.85, gt=0.0, le=1.0)
    # Total generation attempts per review, including the first one.
    response_max_attempts: int = Field(default=3, ge=1)
    # Off by default so every response passes through visible human approval (PDF FR 12).
    response_auto_approve_positive: bool = False
    response_llm_judge_enabled: bool = True
    response_concurrency: int = Field(default=2, ge=1)
    # Higher than Agent 3's analysis temperature to encourage varied wording (PDF B.6).
    response_generation_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    response_examples_top_k: int = Field(default=3, ge=0)
    # "fake" swaps Gemini embeddings for the deterministic FakeEmbedder (dev/test only, Mock).
    response_embedding_provider: Literal["gemini", "fake"] = "gemini"
    response_embedding_model: str = Field(default="gemini-embedding-2", min_length=1)
    response_embedding_dimensions: int = Field(default=768, ge=1)
    # Local file mode by default; ":memory:" gives an in-process store (tests).
    response_qdrant_path: str = Field(default="data/qdrant", min_length=1)
    # When non-empty, a Qdrant server URL is used instead of response_qdrant_path.
    response_qdrant_url: str = ""
    response_qdrant_api_key: SecretStr = Field(default=SecretStr(""))
    response_qdrant_collection: str = Field(default="responses", min_length=1)
    # Mock GBP review source (FR1 "GBP integration"): local JSON in the reviews.list shape.
    response_gbp_mock_file: str = Field(
        default="data/samples/mock_gbp_reviews.json", min_length=1
    )

    # Deployment, upload limits, CORS, and shared demo-passcode JWT authentication.
    cors_origins: str = ""
    max_upload_rows: int = Field(default=500, ge=1)
    demo_access_token: SecretStr = Field(default=SecretStr(""))
    jwt_secret_key: SecretStr = Field(default=SecretStr(""))
    jwt_expire_minutes: int = Field(default=7 * 24 * 60, ge=1)

    log_level: str = "INFO"
    database_url: str = ""

    def cors_origin_list(self) -> list[str]:
        """Return explicit, trimmed CORS origin strings."""
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
