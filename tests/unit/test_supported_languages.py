"""PDF Agent 3 prompt INPUT "Supported Language": default, override, and graph wiring."""

import asyncio
from typing import TypeVar

from pydantic import BaseModel

from core.agents.review_intelligence import build_review_intelligence_graph, run_agent3
from core.agents.review_intelligence.prompts.attribute_level import build_attribute_level_prompt
from core.agents.review_intelligence.prompts.review_level import (
    DEFAULT_SUPPORTED_LANGUAGES,
    build_review_level_prompt,
)
from core.attributes import AttributeCatalog
from core.config import Settings
from core.llm import FakeStructuredLLM
from core.schemas import ReviewAnalysis, ReviewInput, Sentiment

T = TypeVar("T", bound=BaseModel)

REVIEW = ReviewInput(
    review_id="R1",
    brand_name="ABC Cafe",
    business_name="ABC Cafe - Adyar",
    business_category="Restaurant / Hotel",
    review_text="காபி சூப்பர், staff were friendly",
    star_rating=5,
)
ANALYSIS = ReviewAnalysis(
    overall_sentiment=Sentiment.Positive,
    overall_confidence=0.9,
    customer_experience="Good",
    key_topics=[],
    positive_aspects=[],
    negative_aspects=[],
    complaint_categories=[],
    customer_intent="Praise",
    ai_analysis="ok",
)


class _RecordingLLM(FakeStructuredLLM):
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        self.prompts.append(prompt)
        return await super().generate_structured(
            prompt, response_model, system_instruction=system_instruction, temperature=temperature
        )


def test_default_languages_in_both_prompts() -> None:
    assert DEFAULT_SUPPORTED_LANGUAGES == "English, Tamil, Hindi"
    assert "Supported Languages: English, Tamil, Hindi" in build_review_level_prompt(REVIEW)
    node2 = build_attribute_level_prompt(REVIEW, ANALYSIS, [])
    assert "Supported Languages: English, Tamil, Hindi" in node2
    assert "Brand Name: ABC Cafe" in node2 and "Business Name: ABC Cafe - Adyar" in node2


def test_graph_passes_configured_languages_to_every_call() -> None:
    llm = _RecordingLLM()
    graph = build_review_intelligence_graph(llm, supported_languages="English, Tamil, Telugu")
    result = asyncio.run(run_agent3(REVIEW, AttributeCatalog(), graph))
    assert result.status.value == "Success"
    assert len(llm.prompts) >= 2
    assert all("Supported Languages: English, Tamil, Telugu" in p for p in llm.prompts)


def test_setting_default_and_env_override() -> None:
    assert Settings(_env_file=None).review_intelligence_supported_languages == (  # type: ignore[call-arg]
        "English, Tamil, Hindi"
    )
    custom = Settings(  # type: ignore[call-arg]
        _env_file=None, review_intelligence_supported_languages="English, Malayalam"
    )
    assert custom.review_intelligence_supported_languages == "English, Malayalam"
