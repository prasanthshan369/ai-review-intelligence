import asyncio
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import SecretStr

from core.agents.review_intelligence import build_review_intelligence_graph, run_agent3
from core.attributes import AttributeCatalog
from core.config import Settings, get_settings
from core.llm import (
    GeminiClient,
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMNetworkError,
    LLMRateLimitError,
    LLMResponseError,
    LLMServerError,
)
from core.schemas import ReviewAnalysis, ReviewInput, RowStatus, Sentiment

FAKE_KEY = "fake-secret-gemini-api-key-999"


@dataclass
class _FakeResponse:
    text: str | None


class _FakeAsyncModels:
    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def generate_content(
        self,
        *,
        model: str,
        contents: str,
        config: genai_types.GenerateContentConfig,
    ) -> _FakeResponse:
        self.calls.append({"model": model, "contents": contents, "config": config})
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        if isinstance(outcome, _FakeResponse):
            return outcome
        return _FakeResponse(text=str(outcome))


class _FakeAio:
    def __init__(self, models: _FakeAsyncModels) -> None:
        self.models = models


class _FakeClient:
    def __init__(self, outcomes: list[Any]) -> None:
        self.models = _FakeAsyncModels(outcomes)
        self.aio = _FakeAio(self.models)


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "gemini_api_key": SecretStr(FAKE_KEY),
        "gemini_model": "gemini-3.8-flash",
        "gemini_timeout_seconds": 30.0,
        "gemini_max_retries": 3,
        "gemini_retry_base_delay": 1.0,
        "gemini_retry_max_delay": 20.0,
        "gemini_parse_retries": 1,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _valid_review_analysis_json() -> str:
    return json.dumps(
        {
            "overall_sentiment": "Mixed",
            "overall_confidence": 0.88,
            "customer_experience": "Friendly staff, but waiting room was dirty.",
            "key_topics": ["staff", "cleanliness"],
            "positive_aspects": ["polite staff"],
            "negative_aspects": ["dirty waiting room"],
            "complaint_categories": ["Hygiene"],
            "customer_intent": "Wants cleaner waiting area.",
            "ai_analysis": "Mixed review praising staff and flagging cleanliness.",
        }
    )


def _make_api_error(code: int, message: str = "error") -> genai_errors.APIError:
    return genai_errors.APIError(
        code,
        {"error": {"code": code, "message": message, "status": "ERROR"}},
    )


def test_success_returns_review_analysis_and_passes_json_schema_config() -> None:
    fake_client = _FakeClient([_valid_review_analysis_json()])
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    client = GeminiClient(_make_settings(), client=fake_client, sleep=fake_sleep)
    result = asyncio.run(
        client.generate_structured(
            "Analyze this review",
            ReviewAnalysis,
            system_instruction="Be concise",
            temperature=0.1,
        )
    )

    assert isinstance(result, ReviewAnalysis)
    assert result.overall_sentiment == Sentiment.Mixed
    assert result.overall_confidence == 0.88
    assert delays == []
    assert len(fake_client.models.calls) == 1

    call = fake_client.models.calls[0]
    assert call["model"] == "gemini-3.8-flash"
    config = call["config"]
    assert isinstance(config, genai_types.GenerateContentConfig)
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == ReviewAnalysis.model_json_schema()
    assert config.system_instruction == "Be concise"
    assert config.temperature == 0.1


@pytest.mark.parametrize("bad_key", ["", "   "])
def test_missing_or_blank_key_raises_config_error(bad_key: str) -> None:
    fake_client = _FakeClient([])
    with pytest.raises(LLMConfigError):
        GeminiClient(
            _make_settings(gemini_api_key=SecretStr(bad_key)),
            client=fake_client,
        )


@pytest.mark.parametrize("bad_model", ["   ", "\t\n"])
def test_blank_model_raises_config_error(bad_model: str) -> None:
    fake_client = _FakeClient([])
    with pytest.raises(LLMConfigError):
        GeminiClient(
            _make_settings(gemini_model=bad_model),
            client=fake_client,
        )


def test_httpx2_timeout_and_network_errors_retried_then_succeed() -> None:
    fake_client = _FakeClient(
        [
            httpx2.ReadTimeout("read timeout"),
            httpx2.ConnectError("connection dropped"),
            _valid_review_analysis_json(),
        ]
    )
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    client = GeminiClient(_make_settings(), client=fake_client, sleep=fake_sleep)
    result = asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))

    assert result.overall_sentiment == Sentiment.Mixed
    assert len(fake_client.models.calls) == 3
    assert delays == [1.0, 2.0]


def test_invalid_json_retried_once_then_raises_response_error() -> None:
    long_bad_json = "{not-valid-json " + ("x" * 600)
    fake_client = _FakeClient([long_bad_json, long_bad_json])
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    client = GeminiClient(
        _make_settings(gemini_parse_retries=1),
        client=fake_client,
        sleep=fake_sleep,
    )
    with pytest.raises(LLMResponseError) as exc_info:
        asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))

    assert len(fake_client.models.calls) == 2
    assert delays == []
    assert exc_info.value.raw_text is not None
    assert len(exc_info.value.raw_text) == 500


def test_schema_failure_retried_once_then_raises_response_error() -> None:
    invalid_schema_json = json.dumps({"overall_sentiment": "Positive"})
    fake_client = _FakeClient([invalid_schema_json, invalid_schema_json])

    client = GeminiClient(_make_settings(gemini_parse_retries=1), client=fake_client)
    with pytest.raises(LLMResponseError):
        asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))

    assert len(fake_client.models.calls) == 2


def test_empty_text_counts_as_invalid_and_retries() -> None:
    fake_client = _FakeClient([_FakeResponse(text="   "), _valid_review_analysis_json()])
    client = GeminiClient(_make_settings(gemini_parse_retries=1), client=fake_client)

    result = asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))
    assert result.overall_sentiment == Sentiment.Mixed
    assert len(fake_client.models.calls) == 2


def test_timeout_and_network_errors_retried_then_succeed() -> None:
    fake_client = _FakeClient(
        [
            httpx.ReadTimeout("read timeout"),
            httpx.ConnectError("connection dropped"),
            _valid_review_analysis_json(),
        ]
    )
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    client = GeminiClient(_make_settings(), client=fake_client, sleep=fake_sleep)
    result = asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))

    assert result.overall_sentiment == Sentiment.Mixed
    assert len(fake_client.models.calls) == 3
    assert delays == [1.0, 2.0]


@pytest.mark.parametrize(
    ("status_code", "expected_exc"),
    [
        (429, LLMRateLimitError),
        (503, LLMServerError),
    ],
)
def test_429_and_503_retried_with_exponential_backoff_until_limit(
    status_code: int,
    expected_exc: type[LLMError],
) -> None:
    err = _make_api_error(status_code, "transient failure")
    fake_client = _FakeClient([err, err, err, err])
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    settings = _make_settings(
        gemini_max_retries=3,
        gemini_retry_base_delay=1.0,
        gemini_retry_max_delay=20.0,
    )
    client = GeminiClient(settings, client=fake_client, sleep=fake_sleep)

    with pytest.raises(expected_exc):
        asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))

    assert len(fake_client.models.calls) == settings.gemini_max_retries + 1
    assert delays == [1.0, 2.0, 4.0]


@pytest.mark.parametrize(
    ("status_code", "expected_exc"),
    [
        (401, LLMAuthError),
        (403, LLMAuthError),
        (400, LLMError),
    ],
)
def test_non_retryable_client_errors_stop_after_one_call(
    status_code: int,
    expected_exc: type[LLMError],
) -> None:
    fake_client = _FakeClient([_make_api_error(status_code, "client error")])
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    client = GeminiClient(_make_settings(), client=fake_client, sleep=fake_sleep)
    with pytest.raises(expected_exc):
        asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))

    assert len(fake_client.models.calls) == 1
    assert delays == []


def test_network_error_exhausts_max_retries() -> None:
    net_err = httpx.ConnectError("unreachable")
    fake_client = _FakeClient([net_err, net_err, net_err])
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    settings = _make_settings(
        gemini_max_retries=2,
        gemini_retry_base_delay=1.0,
        gemini_retry_max_delay=1.5,
    )
    client = GeminiClient(settings, client=fake_client, sleep=fake_sleep)

    with pytest.raises(LLMNetworkError):
        asyncio.run(client.generate_structured("Analyze", ReviewAnalysis))

    assert len(fake_client.models.calls) == 3
    assert delays == [1.0, 1.5]


def test_api_key_and_prompt_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    prompt = "SENSITIVE_PROMPT_TEXT_DO_NOT_LOG: Staff were great."
    fake_client = _FakeClient(
        [
            _make_api_error(429, f"rate limit {FAKE_KEY}"),
            _valid_review_analysis_json(),
        ]
    )

    async def fake_sleep(_: float) -> None:
        return None

    client = GeminiClient(_make_settings(), client=fake_client, sleep=fake_sleep)
    with caplog.at_level(logging.DEBUG, logger="core.llm.gemini_client"):
        asyncio.run(client.generate_structured(prompt, ReviewAnalysis))

    assert caplog.records
    for record in caplog.records:
        message = record.getMessage()
        assert FAKE_KEY not in message
        assert prompt not in message
        assert "gemini-3.8-flash" in message
        assert "latency_ms=" in message


def test_default_sdk_client_sets_timeout_ms_and_disables_sdk_retries() -> None:
    settings = _make_settings(gemini_timeout_seconds=12.5)
    client = GeminiClient(settings)

    assert isinstance(client._client, genai.Client)
    http_options = client._client._api_client._http_options
    assert http_options.timeout == 12500
    assert http_options.retry_options is not None
    assert http_options.retry_options.attempts == 1


def test_sub_millisecond_timeout_clamps_to_at_least_one_ms() -> None:
    settings = _make_settings(gemini_timeout_seconds=0.0001)
    client = GeminiClient(settings)

    assert isinstance(client._client, genai.Client)
    assert client._client._api_client._http_options.timeout == 1


def test_get_settings_defaults_and_lru_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    get_settings.cache_clear()
    env_vars = {
        *(name for name in os.environ if name.startswith("GEMINI_")),
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "GEMINI_TIMEOUT_SECONDS",
        "GEMINI_MAX_RETRIES",
        "GEMINI_RETRY_BASE_DELAY",
        "GEMINI_RETRY_MAX_DELAY",
        "GEMINI_PARSE_RETRIES",
        "EVIDENCE_CORRECTION_RETRIES",
        "REVIEW_INTELLIGENCE_CONCURRENCY",
        "AGENT3_CONCURRENCY",
        "RECURRING_MIN_MENTIONS",
        "LOG_LEVEL",
        "DATABASE_URL",
    }
    for var_name in env_vars:
        monkeypatch.delenv(var_name, raising=False)

    defaults = Settings(_env_file=None)
    assert defaults.gemini_api_key.get_secret_value() == ""
    assert defaults.gemini_model == "gemini-3.8-flash"
    assert defaults.gemini_timeout_seconds == 60.0
    assert defaults.gemini_max_retries == 3
    assert defaults.gemini_retry_base_delay == 1.0
    assert defaults.gemini_retry_max_delay == 20.0
    assert defaults.gemini_parse_retries == 1
    assert defaults.evidence_correction_retries == 1
    assert defaults.review_intelligence_concurrency == 2
    assert defaults.recurring_min_mentions == 2
    assert defaults.log_level == "INFO"
    assert defaults.database_url == ""

    # Run in an empty temp dir so get_settings does not load the workspace .env file.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    try:
        first = get_settings()
        second = get_settings()
        assert first is second
        assert first.gemini_model == "gemini-3.8-flash"
        assert first.gemini_timeout_seconds == 60.0
        assert first.gemini_max_retries == 3
        assert first.gemini_retry_base_delay == 1.0
        assert first.gemini_retry_max_delay == 20.0
        assert first.gemini_parse_retries == 1
        assert first.evidence_correction_retries == 1
        assert first.review_intelligence_concurrency == 2
        assert first.recurring_min_mentions == 2
        assert first.log_level == "INFO"
        assert first.database_url == ""
    finally:
        get_settings.cache_clear()


def test_api_error_message_with_key_and_review_excluded_from_llm_error_output_and_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_review = "CONFIDENTIAL_REVIEW_BODY_IN_API_ERROR_999"
    api_err = _make_api_error(400, f"invalid key {FAKE_KEY} on review {secret_review}")
    no_status_err = genai_errors.APIError(
        502,
        {"error": {"code": 502, "message": f"upstream failed {FAKE_KEY} {secret_review}"}},
    )

    direct_client = GeminiClient(_make_settings(), client=_FakeClient([api_err]))
    with pytest.raises(LLMError) as direct_exc:
        asyncio.run(direct_client.generate_structured("Analyze", ReviewAnalysis))
    assert str(direct_exc.value) == "Gemini API error (code=400): ERROR"
    assert FAKE_KEY not in str(direct_exc.value)
    assert secret_review not in str(direct_exc.value)

    no_status_client = GeminiClient(
        _make_settings(gemini_max_retries=0),
        client=_FakeClient([no_status_err]),
    )
    with pytest.raises(LLMServerError) as server_exc:
        asyncio.run(no_status_client.generate_structured("Analyze", ReviewAnalysis))
    assert str(server_exc.value) == "Gemini API error (code=502): API error"
    assert FAKE_KEY not in str(server_exc.value)
    assert secret_review not in str(server_exc.value)

    graph_client = GeminiClient(_make_settings(), client=_FakeClient([api_err]))
    graph = build_review_intelligence_graph(graph_client, max_corrections=1)
    review = ReviewInput(
        review_id="R_API_ERR",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text=secret_review,
        star_rating=2,
    )

    with caplog.at_level(logging.DEBUG, logger="core"):
        output = asyncio.run(run_agent3(review, AttributeCatalog(), graph))

    assert output.status == RowStatus.Failed
    assert output.error == "LLMError: Gemini API error (code=400): ERROR"
    assert FAKE_KEY not in output.error
    assert secret_review not in output.error
    assert caplog.records
    assert FAKE_KEY not in caplog.text
    assert secret_review not in caplog.text

