import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Protocol, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from core.config import Settings
from core.llm.errors import (
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMNetworkError,
    LLMRateLimitError,
    LLMResponseError,
    LLMServerError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)
SleepFn = Callable[[float], Awaitable[None]]


class _ResponseProtocol(Protocol):
    @property
    def text(self) -> str | None: ...


class _AsyncModelsProtocol(Protocol):
    async def generate_content(
        self,
        *,
        model: str,
        contents: str,
        config: genai_types.GenerateContentConfig,
    ) -> _ResponseProtocol: ...


class _AioProtocol(Protocol):
    @property
    def models(self) -> _AsyncModelsProtocol: ...


class GenAIClientProtocol(Protocol):
    """Structural protocol covering the async subset of `google.genai.Client`."""

    @property
    def aio(self) -> _AioProtocol: ...


def _build_exception_tuples() -> (
    tuple[tuple[type[BaseException], ...], tuple[type[BaseException], ...]]
):
    timeout_types: list[type[BaseException]] = [TimeoutError]
    network_types: list[type[BaseException]] = []

    # google-genai v3 defaults to httpx2, while httpx may be used in dev/tests.
    # TimeoutException inherits from TransportError, so callers catch timeouts first.
    try:
        import httpx

        timeout_types.append(httpx.TimeoutException)
        network_types.append(httpx.TransportError)
    except ImportError:
        pass

    try:
        import httpx2

        timeout_types.append(httpx2.TimeoutException)
        network_types.append(httpx2.TransportError)
    except ImportError:
        pass

    return tuple(timeout_types), tuple(network_types)


_TIMEOUT_EXCEPTIONS, _NETWORK_EXCEPTIONS = _build_exception_tuples()


def _map_api_error(exc: genai_errors.APIError) -> tuple[LLMError, bool]:
    """Map `google.genai.errors.APIError` to `(LLMError, is_retryable)`."""
    code = exc.code
    status = (exc.status or "").strip()
    summary = status or "API error"
    message = f"Gemini API error (code={code}): {summary}"

    if code in (401, 403):
        return LLMAuthError(message), False
    if code == 429:
        return LLMRateLimitError(message), True
    if code is not None and 500 <= code < 600:
        return LLMServerError(message), True
    return LLMError(message), False


class GeminiClient:
    """Async Gemini structured-output client with explicit retry and error mapping."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: GenAIClientProtocol | None = None,
        sleep: SleepFn = asyncio.sleep,
    ) -> None:
        api_key = settings.gemini_api_key.get_secret_value().strip()
        if not api_key:
            raise LLMConfigError("GEMINI_API_KEY is missing or blank")

        model = settings.gemini_model.strip()
        if not model:
            raise LLMConfigError("GEMINI_MODEL is missing or blank")

        self._settings = settings
        self._model = model
        self._sleep = sleep

        if client is not None:
            self._client: GenAIClientProtocol = client
        else:
            timeout_ms = max(1, int(settings.gemini_timeout_seconds * 1000))
            self._client = genai.Client(
                api_key=api_key,
                http_options=genai_types.HttpOptions(
                    timeout=timeout_ms,
                    # Disable SDK retries so GeminiClient owns backoff and safe logging.
                    retry_options=genai_types.HttpRetryOptions(attempts=1),
                ),
            )

    def _retry_delay(self, attempt: int) -> float:
        delay = self._settings.gemini_retry_base_delay * (2**attempt)
        return float(min(delay, self._settings.gemini_retry_max_delay))

    async def _call_with_transient_retries(
        self,
        *,
        prompt: str,
        config: genai_types.GenerateContentConfig,
    ) -> _ResponseProtocol:
        model = self._model
        max_retries = self._settings.gemini_max_retries

        for attempt in range(max_retries + 1):
            started = time.perf_counter()
            mapped_error: LLMError | None = None
            retryable = False
            cause: BaseException | None = None

            try:
                response = await self._client.aio.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=config,
                )
            except genai_errors.APIError as exc:
                mapped_error, retryable = _map_api_error(exc)
                cause = exc
            except _TIMEOUT_EXCEPTIONS as exc:
                mapped_error = LLMTimeoutError(f"Gemini request timed out: {type(exc).__name__}")
                retryable = True
                cause = exc
            except _NETWORK_EXCEPTIONS as exc:
                mapped_error = LLMNetworkError(
                    f"Gemini network error: {type(exc).__name__}"
                )
                retryable = True
                cause = exc
            else:
                latency_ms = (time.perf_counter() - started) * 1000.0
                logger.info(
                    "Gemini request succeeded model=%s attempt=%d latency_ms=%.1f",
                    model,
                    attempt + 1,
                    latency_ms,
                )
                return response

            latency_ms = (time.perf_counter() - started) * 1000.0
            if retryable and attempt < max_retries:
                delay = self._retry_delay(attempt)
                logger.warning(
                    "Gemini transient failure model=%s attempt=%d error_type=%s "
                    "latency_ms=%.1f retry_delay_s=%.2f",
                    model,
                    attempt + 1,
                    type(mapped_error).__name__,
                    latency_ms,
                    delay,
                )
                await self._sleep(delay)
                continue

            logger.error(
                "Gemini request failed model=%s attempt=%d error_type=%s latency_ms=%.1f",
                model,
                attempt + 1,
                type(mapped_error).__name__,
                latency_ms,
            )
            raise mapped_error from cause

        raise AssertionError("Unreachable retry loop termination")

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        """Generate and validate a Pydantic-structured JSON response from Gemini."""
        model = self._model
        config = genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=response_model.model_json_schema(),
            system_instruction=system_instruction,
            temperature=temperature,
        )

        parse_retries = self._settings.gemini_parse_retries
        for parse_attempt in range(parse_retries + 1):
            started = time.perf_counter()
            response = await self._call_with_transient_retries(prompt=prompt, config=config)
            raw_text = response.text

            if raw_text is None or not raw_text.strip():
                parse_exc: Exception = ValueError("Empty response text")
            else:
                try:
                    return response_model.model_validate_json(raw_text)
                except (ValidationError, ValueError) as exc:
                    parse_exc = exc

            latency_ms = (time.perf_counter() - started) * 1000.0
            response_error = LLMResponseError(
                f"Invalid structured response for {response_model.__name__}: {parse_exc}",
                raw_text=raw_text,
            )
            if parse_attempt < parse_retries:
                logger.warning(
                    "Gemini response parse failed model=%s attempt=%d error_type=%s "
                    "latency_ms=%.1f",
                    model,
                    parse_attempt + 1,
                    type(response_error).__name__,
                    latency_ms,
                )
                continue

            logger.error(
                "Gemini response parse exhausted model=%s attempt=%d error_type=%s "
                "latency_ms=%.1f",
                model,
                parse_attempt + 1,
                type(response_error).__name__,
                latency_ms,
            )
            raise response_error from parse_exc

        raise AssertionError("Unreachable parse retry loop termination")
