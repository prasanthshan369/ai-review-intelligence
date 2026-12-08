import asyncio
import logging
from typing import Any

import httpx
import pytest
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import SecretStr

from core.config import Settings
from core.embeddings import MAX_BATCH_SIZE, Embedder, GeminiEmbedder
from core.llm import (
    LLMAuthError,
    LLMConfigError,
    LLMNetworkError,
    LLMRateLimitError,
    LLMResponseError,
    LLMServerError,
    LLMTimeoutError,
)

FAKE_KEY = "test-key-never-logged"
DIMS = 4


def _vector(seed: float) -> list[float]:
    return [seed, seed + 0.1, seed + 0.2, seed + 0.3]


def _response(vectors: list[list[float] | None]) -> genai_types.EmbedContentResponse:
    return genai_types.EmbedContentResponse(
        embeddings=[genai_types.ContentEmbedding(values=v) for v in vectors]
    )


class _FakeEmbedModels:
    """Returns queued outcomes; a callable outcome builds the response from the batch."""

    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def embed_content(
        self,
        *,
        model: str,
        contents: list[genai_types.Content],
        config: genai_types.EmbedContentConfig,
    ) -> genai_types.EmbedContentResponse:
        texts = [part.text for content in contents for part in content.parts or []]
        self.calls.append({"model": model, "contents": texts, "config": config})
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        if callable(outcome):
            result: genai_types.EmbedContentResponse = outcome(texts)
            return result
        assert isinstance(outcome, genai_types.EmbedContentResponse)
        return outcome


class _FakeAio:
    def __init__(self, models: _FakeEmbedModels) -> None:
        self.models = models


class _FakeClient:
    def __init__(self, outcomes: list[Any]) -> None:
        self.models = _FakeEmbedModels(outcomes)
        self.aio = _FakeAio(self.models)


def _per_text(contents: list[str]) -> genai_types.EmbedContentResponse:
    # Receives the extracted texts (see _FakeEmbedModels).
    return _response([_vector(float(i)) for i in range(len(contents))])


def _settings(**overrides: Any) -> Settings:
    data: dict[str, Any] = {
        "gemini_api_key": SecretStr(FAKE_KEY),
        "gemini_max_retries": 2,
        "gemini_retry_base_delay": 1.0,
        "gemini_retry_max_delay": 20.0,
        "response_embedding_model": "gemini-embedding-2",
        "response_embedding_dimensions": DIMS,
    }
    data.update(overrides)
    return Settings(**data)


def _embedder(
    outcomes: list[Any], **overrides: Any
) -> tuple[GeminiEmbedder, _FakeClient, list[float]]:
    client = _FakeClient(outcomes)
    delays: list[float] = []

    async def _sleep(delay: float) -> None:
        delays.append(delay)

    embedder = GeminiEmbedder(_settings(**overrides), client=client, sleep=_sleep)
    return embedder, client, delays


def _api_error(code: int) -> genai_errors.APIError:
    return genai_errors.APIError(code, {"error": {"code": code, "message": "x", "status": "E"}})


def test_embedder_satisfies_protocol() -> None:
    embedder, _, _ = _embedder([])
    protocol_view: Embedder = embedder
    assert protocol_view.dimensions == DIMS


def test_embed_returns_vectors_in_order_and_passes_settings() -> None:
    embedder, client, _ = _embedder([_response([_vector(1.0), _vector(2.0)])])

    vectors = asyncio.run(embedder.embed(["Good staff", "Nice service"]))

    assert vectors == [_vector(1.0), _vector(2.0)]
    call = client.models.calls[0]
    assert call["model"] == "gemini-embedding-2"
    assert call["contents"] == ["Good staff", "Nice service"]
    assert call["config"].output_dimensionality == DIMS


def test_embed_splits_large_inputs_into_batches() -> None:
    total = MAX_BATCH_SIZE * 2 + 5
    embedder, client, _ = _embedder([_per_text, _per_text, _per_text])

    vectors = asyncio.run(embedder.embed([f"reply {i}" for i in range(total)]))

    assert len(vectors) == total
    assert [len(c["contents"]) for c in client.models.calls] == [MAX_BATCH_SIZE, MAX_BATCH_SIZE, 5]
    assert client.models.calls[1]["contents"][0] == f"reply {MAX_BATCH_SIZE}"


def test_embed_empty_input_makes_no_call() -> None:
    embedder, client, _ = _embedder([])
    assert asyncio.run(embedder.embed([])) == []
    assert client.models.calls == []


def test_embed_rejects_blank_text_before_calling_api() -> None:
    embedder, client, _ = _embedder([])
    with pytest.raises(ValueError, match="blank"):
        asyncio.run(embedder.embed(["ok", "   "]))
    assert client.models.calls == []


@pytest.mark.parametrize(
    "response",
    [
        _response([[0.1, 0.2]]),
        _response([None]),
        _response([[0.1, float("nan"), 0.2, 0.3]]),
        _response([_vector(1.0), _vector(2.0)]),
        genai_types.EmbedContentResponse(embeddings=None),
    ],
    ids=["wrong-dimensions", "missing-values", "non-finite", "extra-vector", "no-embeddings"],
)
def test_embed_rejects_invalid_responses(response: genai_types.EmbedContentResponse) -> None:
    embedder, _, _ = _embedder([response])
    with pytest.raises(LLMResponseError):
        asyncio.run(embedder.embed(["Good"]))


def test_embed_retries_transient_errors_then_succeeds() -> None:
    embedder, client, delays = _embedder(
        [_api_error(429), httpx.ReadTimeout("slow"), _response([_vector(1.0)])]
    )

    assert asyncio.run(embedder.embed(["Good"])) == [_vector(1.0)]
    assert len(client.models.calls) == 3
    assert delays == [1.0, 2.0]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (_api_error(429), LLMRateLimitError),
        (httpx.ReadTimeout("slow"), LLMTimeoutError),
        (httpx.ConnectError("down"), LLMNetworkError),
    ],
)
def test_embed_raises_mapped_error_after_retries_exhausted(
    error: BaseException, expected: type[Exception]
) -> None:
    embedder, client, _ = _embedder([error, error, error])
    with pytest.raises(expected):
        asyncio.run(embedder.embed(["Good"]))
    assert len(client.models.calls) == 3


def test_embed_does_not_retry_auth_errors() -> None:
    embedder, client, delays = _embedder([_api_error(401)])
    with pytest.raises(LLMAuthError):
        asyncio.run(embedder.embed(["Good"]))
    assert len(client.models.calls) == 1
    assert delays == []


def test_missing_api_key_raises_config_error() -> None:
    with pytest.raises(LLMConfigError, match="GEMINI_API_KEY"):
        GeminiEmbedder(_settings(gemini_api_key=SecretStr("  ")), client=_FakeClient([]))


def test_blank_model_raises_config_error() -> None:
    with pytest.raises(LLMConfigError, match="RESPONSE_EMBEDDING_MODEL"):
        GeminiEmbedder(_settings(response_embedding_model="   "), client=_FakeClient([]))


def test_failure_logs_never_include_key_or_text(caplog: pytest.LogCaptureFixture) -> None:
    embedder, _, _ = _embedder([_api_error(500), _api_error(500), _api_error(500)])
    with caplog.at_level(logging.DEBUG), pytest.raises(LLMServerError):
        asyncio.run(embedder.embed(["Customer phone 98400 12345"]))
    assert FAKE_KEY not in caplog.text
    assert "98400" not in caplog.text


def test_each_text_is_sent_as_its_own_content() -> None:
    # gemini-embedding-2 merges a plain list of strings into one embedding (live finding).
    captured: list[list[genai_types.Content]] = []

    class _CapturingModels(_FakeEmbedModels):
        async def embed_content(
            self,
            *,
            model: str,
            contents: list[genai_types.Content],
            config: genai_types.EmbedContentConfig,
        ) -> genai_types.EmbedContentResponse:
            captured.append(contents)
            return await super().embed_content(model=model, contents=contents, config=config)

    client = _FakeClient([_response([_vector(1.0), _vector(2.0)])])
    client.models = _CapturingModels([_response([_vector(1.0), _vector(2.0)])])
    client.aio = _FakeAio(client.models)
    embedder = GeminiEmbedder(_settings(), client=client)

    asyncio.run(embedder.embed(["Good staff", "Nice service"]))

    assert len(captured[0]) == 2
    assert all(isinstance(content, genai_types.Content) for content in captured[0])
