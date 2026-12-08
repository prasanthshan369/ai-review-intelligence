import asyncio
import logging
import math
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from core.config import Settings
from core.llm.errors import (
    LLMConfigError,
    LLMNetworkError,
    LLMResponseError,
    LLMTimeoutError,
)

# Reuse the Gemini client's error classification so both clients retry the same failures.
from core.llm.gemini_client import _NETWORK_EXCEPTIONS, _TIMEOUT_EXCEPTIONS, _map_api_error

logger = logging.getLogger(__name__)

SleepFn = Callable[[float], Awaitable[None]]

# Gemini's batch embedding endpoint accepts at most 100 inputs per request.
MAX_BATCH_SIZE = 100


class _AsyncEmbedModelsProtocol(Protocol):
    async def embed_content(
        self,
        *,
        model: str,
        contents: list[genai_types.Content],
        config: genai_types.EmbedContentConfig,
    ) -> genai_types.EmbedContentResponse: ...


class _EmbedAioProtocol(Protocol):
    @property
    def models(self) -> _AsyncEmbedModelsProtocol: ...


class GenAIEmbedClientProtocol(Protocol):
    """Structural protocol covering the async embedding subset of `google.genai.Client`."""

    @property
    def aio(self) -> _EmbedAioProtocol: ...


class GeminiEmbedder:
    """Async Gemini embedder with batching, transient retries and dimension validation."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: GenAIEmbedClientProtocol | None = None,
        sleep: SleepFn = asyncio.sleep,
    ) -> None:
        api_key = settings.gemini_api_key.get_secret_value().strip()
        if not api_key:
            raise LLMConfigError("GEMINI_API_KEY is missing or blank")

        model = settings.response_embedding_model.strip()
        if not model:
            raise LLMConfigError("RESPONSE_EMBEDDING_MODEL is missing or blank")

        self._settings = settings
        self._model = model
        self._dimensions = settings.response_embedding_dimensions
        self._sleep = sleep
        self._config = genai_types.EmbedContentConfig(output_dimensionality=self._dimensions)

        if client is not None:
            self._client: GenAIEmbedClientProtocol = client
        else:
            timeout_ms = max(1, int(settings.gemini_timeout_seconds * 1000))
            self._client = genai.Client(
                api_key=api_key,
                http_options=genai_types.HttpOptions(
                    timeout=timeout_ms,
                    # Disable SDK retries so this class owns backoff and safe logging.
                    retry_options=genai_types.HttpRetryOptions(attempts=1),
                ),
            )

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts in batches of `MAX_BATCH_SIZE`, preserving input order."""
        if any(not text.strip() for text in texts):
            raise ValueError("Cannot embed blank text")

        vectors: list[list[float]] = []
        for start in range(0, len(texts), MAX_BATCH_SIZE):
            batch = list(texts[start : start + MAX_BATCH_SIZE])
            response = await self._embed_with_retries(batch)
            vectors.extend(self._parse_vectors(response, expected_count=len(batch)))
        return vectors

    def _retry_delay(self, attempt: int) -> float:
        delay = self._settings.gemini_retry_base_delay * (2**attempt)
        return float(min(delay, self._settings.gemini_retry_max_delay))

    async def _embed_with_retries(self, batch: list[str]) -> genai_types.EmbedContentResponse:
        max_retries = self._settings.gemini_max_retries
        for attempt in range(max_retries + 1):
            started = time.perf_counter()
            try:
                return await self._client.aio.models.embed_content(
                    model=self._model, contents=_as_contents(batch), config=self._config
                )
            except genai_errors.APIError as exc:
                mapped_error, retryable = _map_api_error(exc)
                cause: BaseException = exc
            except _TIMEOUT_EXCEPTIONS as exc:
                mapped_error = LLMTimeoutError(f"Gemini embedding timed out: {type(exc).__name__}")
                retryable, cause = True, exc
            except _NETWORK_EXCEPTIONS as exc:
                mapped_error = LLMNetworkError(
                    f"Gemini embedding network error: {type(exc).__name__}"
                )
                retryable, cause = True, exc

            latency_ms = (time.perf_counter() - started) * 1000.0
            if retryable and attempt < max_retries:
                delay = self._retry_delay(attempt)
                logger.warning(
                    "Gemini embedding transient failure model=%s batch_size=%d attempt=%d "
                    "error_type=%s latency_ms=%.1f retry_delay_s=%.2f",
                    self._model,
                    len(batch),
                    attempt + 1,
                    type(mapped_error).__name__,
                    latency_ms,
                    delay,
                )
                await self._sleep(delay)
                continue

            logger.error(
                "Gemini embedding failed model=%s batch_size=%d attempt=%d error_type=%s",
                self._model,
                len(batch),
                attempt + 1,
                type(mapped_error).__name__,
            )
            raise mapped_error from cause

        raise AssertionError("Unreachable retry loop termination")

    def _parse_vectors(
        self, response: genai_types.EmbedContentResponse, *, expected_count: int
    ) -> list[list[float]]:
        embeddings = response.embeddings or []
        if len(embeddings) != expected_count:
            raise LLMResponseError(
                f"Expected {expected_count} embeddings, got {len(embeddings)}"
            )

        vectors: list[list[float]] = []
        for index, embedding in enumerate(embeddings):
            values = embedding.values
            if values is None or len(values) != self._dimensions:
                actual = 0 if values is None else len(values)
                raise LLMResponseError(
                    f"Embedding {index} has {actual} dimensions, expected {self._dimensions}"
                )
            if not all(math.isfinite(value) for value in values):
                raise LLMResponseError(f"Embedding {index} contains non-finite values")
            vectors.append(list(values))
        return vectors


def _as_contents(texts: list[str]) -> list[genai_types.Content]:
    # One Content per text: gemini-embedding-2 merges a plain list of strings into a single
    # embedding (observed in the live test), while separate Contents get one vector each.
    return [genai_types.Content(parts=[genai_types.Part(text=text)]) for text in texts]
