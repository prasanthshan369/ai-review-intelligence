from pathlib import Path

import pytest
from pydantic import ValidationError

from core.config import Settings

_RESPONSE_FIELDS = [name for name in Settings.model_fields if name.startswith("response_")]
_AGENT3_ENV = [
    "REVIEW_INTELLIGENCE_CONCURRENCY",
    "AGENT3_CONCURRENCY",
    "EVIDENCE_CORRECTION_RETRIES",
    "RECURRING_MIN_MENTIONS",
]


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Empty cwd keeps the workspace `.env` from leaking into Settings().
    monkeypatch.chdir(tmp_path)
    for name in [field.upper() for field in _RESPONSE_FIELDS] + _AGENT3_ENV:
        monkeypatch.delenv(name, raising=False)


def test_response_defaults() -> None:
    settings = Settings()
    assert settings.response_similarity_threshold == 0.85
    assert settings.response_max_attempts == 3
    assert settings.response_auto_approve_positive is False
    assert settings.response_llm_judge_enabled is True
    assert settings.response_concurrency == 2
    assert settings.response_generation_temperature == 0.7
    assert settings.response_examples_top_k == 3
    assert settings.response_embedding_model == "gemini-embedding-2"
    assert settings.response_embedding_dimensions == 768
    assert settings.response_qdrant_path == "data/qdrant"
    assert settings.response_qdrant_url == ""
    assert settings.response_qdrant_collection == "responses"
    assert settings.response_embedding_provider == "gemini"


def test_response_settings_read_response_prefixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESPONSE_SIMILARITY_THRESHOLD", "0.9")
    monkeypatch.setenv("RESPONSE_AUTO_APPROVE_POSITIVE", "true")
    monkeypatch.setenv("RESPONSE_QDRANT_PATH", ":memory:")
    settings = Settings()
    assert settings.response_similarity_threshold == 0.9
    assert settings.response_auto_approve_positive is True
    assert settings.response_qdrant_path == ":memory:"


def test_response_settings_read_dotenv_file(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("RESPONSE_MAX_ATTEMPTS=5\n", encoding="utf-8")
    assert Settings().response_max_attempts == 5


@pytest.mark.parametrize(
    ("env_name", "value"),
    [
        ("RESPONSE_SIMILARITY_THRESHOLD", "0"),
        ("RESPONSE_SIMILARITY_THRESHOLD", "1.01"),
        ("RESPONSE_MAX_ATTEMPTS", "0"),
        ("RESPONSE_CONCURRENCY", "0"),
        ("RESPONSE_GENERATION_TEMPERATURE", "-0.1"),
        ("RESPONSE_EXAMPLES_TOP_K", "-1"),
        ("RESPONSE_EMBEDDING_DIMENSIONS", "0"),
        ("RESPONSE_QDRANT_PATH", ""),
        ("RESPONSE_QDRANT_COLLECTION", ""),
        ("RESPONSE_EMBEDDING_PROVIDER", "openai"),
    ],
)
def test_response_settings_reject_invalid_values(
    monkeypatch: pytest.MonkeyPatch, env_name: str, value: str
) -> None:
    monkeypatch.setenv(env_name, value)
    with pytest.raises(ValidationError):
        Settings()


def test_response_settings_do_not_change_agent3_settings() -> None:
    settings = Settings()
    assert settings.review_intelligence_concurrency == 2
    assert settings.evidence_correction_retries == 1
    assert settings.recurring_min_mentions == 2

