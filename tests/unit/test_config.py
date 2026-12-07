from pathlib import Path

import pytest
from pydantic import ValidationError

from core.config import Settings

_NEW_ENV = "REVIEW_INTELLIGENCE_CONCURRENCY"
_LEGACY_ENV = "AGENT3_CONCURRENCY"


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Empty cwd keeps the workspace `.env` from leaking into Settings().
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(_NEW_ENV, raising=False)
    monkeypatch.delenv(_LEGACY_ENV, raising=False)


def test_concurrency_defaults_to_two_when_unset() -> None:
    assert Settings().review_intelligence_concurrency == 2


def test_concurrency_reads_new_env_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_NEW_ENV, "7")
    assert Settings().review_intelligence_concurrency == 7


def test_concurrency_falls_back_to_legacy_env_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_LEGACY_ENV, "5")
    assert Settings().review_intelligence_concurrency == 5


def test_new_env_name_takes_precedence_over_legacy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_LEGACY_ENV, "5")
    monkeypatch.setenv(_NEW_ENV, "7")
    assert Settings().review_intelligence_concurrency == 7


def test_concurrency_from_dotenv_file_supports_legacy_name(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(f"{_LEGACY_ENV}=4\n", encoding="utf-8")
    assert Settings().review_intelligence_concurrency == 4


def test_dotenv_new_name_takes_precedence_over_legacy(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(f"{_LEGACY_ENV}=4\n{_NEW_ENV}=6\n", encoding="utf-8")
    assert Settings().review_intelligence_concurrency == 6


def test_concurrency_by_field_name_still_constructs() -> None:
    settings = Settings(review_intelligence_concurrency=3)
    assert settings.review_intelligence_concurrency == 3


@pytest.mark.parametrize("env_name", [_NEW_ENV, _LEGACY_ENV])
def test_concurrency_rejects_values_below_one(
    monkeypatch: pytest.MonkeyPatch, env_name: str
) -> None:
    monkeypatch.setenv(env_name, "0")
    with pytest.raises(ValidationError):
        Settings()
