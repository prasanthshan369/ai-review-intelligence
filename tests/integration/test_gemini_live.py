import asyncio

import pytest
from pydantic import BaseModel, ConfigDict

from core.config import Settings
from core.llm import GeminiClient


class _LiveSmokeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sentiment: str
    ok: bool


@pytest.mark.live
def test_gemini_live_structured_json_schema() -> None:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")

    client = GeminiClient(settings)
    result = asyncio.run(
        client.generate_structured(
            "Return JSON with sentiment='Positive' and ok=true for: Great service!",
            _LiveSmokeModel,
        )
    )

    assert isinstance(result, _LiveSmokeModel)
    assert result.ok is True
    assert bool(result.sentiment)

