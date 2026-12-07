import logging
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

import scripts.run_review_intelligence_excel as run_review_intelligence_excel
from core.config import Settings
from core.excel import ReadResult
from core.logging_config import configure_logging


def test_configure_logging_applies_level_and_unknown_fallback() -> None:
    root = logging.getLogger()
    previous_level = root.level
    try:
        configure_logging(level="DEBUG")
        assert root.level == logging.DEBUG

        configure_logging("  warning  ")
        assert root.level == logging.WARNING

        configure_logging("UNKNOWN_LEVEL")
        assert root.level == logging.INFO
    finally:
        root.setLevel(previous_level)


def test_configure_logging_calls_basic_config_with_simple_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = logging.getLogger()
    previous_level = root.level
    captured: dict[str, Any] = {}

    def fake_basic_config(**kwargs: Any) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(logging, "basicConfig", fake_basic_config)
    try:
        configure_logging("ERROR")
        assert captured["level"] == logging.ERROR
        assert "%(levelname)s" in captured["format"]
        assert "%(message)s" in captured["format"]
        assert root.level == logging.ERROR
    finally:
        root.setLevel(previous_level)


def test_run_agent3_excel_main_applies_settings_log_level(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = logging.getLogger()
    previous_level = root.level
    input_xlsx = tmp_path / "in.xlsx"
    output_xlsx = tmp_path / "out.xlsx"

    monkeypatch.setattr(
        sys,
        "argv",
        ["run_review_intelligence_excel.py", str(input_xlsx), str(output_xlsx)],
    )
    monkeypatch.setattr(
        "core.config.get_settings",
        lambda: Settings(log_level="DEBUG", gemini_api_key=SecretStr("fake-key-for-test")),
    )
    monkeypatch.setattr(
        "core.excel.read_reviews_excel",
        lambda _: ReadResult(reviews=[], errors=[]),
    )

    try:
        exit_code = run_review_intelligence_excel.main()
        assert exit_code == 1
        assert root.level == logging.DEBUG
    finally:
        root.setLevel(previous_level)
