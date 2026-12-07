class LLMError(Exception):
    """Base exception for all LLM client failures."""


class LLMConfigError(LLMError):
    """Raised when required LLM configuration (such as an API key) is missing or invalid."""


class LLMAuthError(LLMError):
    """Raised on authentication or authorization failures (HTTP 401/403)."""


class LLMRateLimitError(LLMError):
    """Raised when the LLM provider rejects a request due to rate limiting (HTTP 429)."""


class LLMServerError(LLMError):
    """Raised on transient upstream server failures (HTTP 5xx)."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM request times out."""


class LLMNetworkError(LLMError):
    """Raised when a network or transport failure interrupts an LLM request."""


class LLMResponseError(LLMError):
    """Raised when LLM output is empty, invalid JSON, or fails schema validation."""

    MAX_RAW_TEXT_CHARS = 500

    def __init__(self, message: str, *, raw_text: str | None = None) -> None:
        self.raw_text: str | None = (
            raw_text[: self.MAX_RAW_TEXT_CHARS] if raw_text is not None else None
        )
        super().__init__(message)
