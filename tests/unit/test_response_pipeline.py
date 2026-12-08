"""Agent 3 -> Agent 4 pipeline with the fake LLM, FakeEmbedder and in-memory Qdrant."""

import asyncio
from typing import TypeVar

import pytest
from pydantic import BaseModel
from qdrant_client import AsyncQdrantClient

from core.agents.response_generator import (
    ResponseDependencies,
    ResponseVectorStore,
    build_response_requests,
    run_review_response_pipeline,
)
from core.agents.review_intelligence import build_review_intelligence_graph
from core.attributes import AttributeCatalog
from core.llm import FakeStructuredLLM, LLMRateLimitError
from core.schemas import (
    BatchAnalysisResponse,
    BrandVoice,
    GeneratedReply,
    ResponseBatchResult,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
)
from tests.unit.response_helpers import COLLECTION, DIMS, CountingEmbedder, settings

T = TypeVar("T", bound=BaseModel)
FAIL_MARKER = "FAIL-AGENT3"


class _RecordingLLM:
    """FakeStructuredLLM that fails Agent 3 for marked reviews and records reply prompts."""

    def __init__(self) -> None:
        self._inner = FakeStructuredLLM()
        self.reply_prompts: list[str] = []

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        if response_model is ReviewAnalysis and FAIL_MARKER in prompt:
            raise LLMRateLimitError("Gemini API error (code=429): RESOURCE_EXHAUSTED")
        if response_model is GeneratedReply:
            self.reply_prompts.append(prompt)
        return await self._inner.generate_structured(
            prompt, response_model, system_instruction=system_instruction, temperature=temperature
        )


def _review(review_id: str, text: str, brand: str = "ABC Cafe") -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name=brand,
        business_name=f"{brand} - Anna Nagar",
        business_category="Restaurant / Hotel",
        review_text=text,
        star_rating=4,
        gbp_location_id="locations/anna-nagar",
    )


def _run(
    reviews: list[ReviewInput], voices: dict[str, BrandVoice], llm: _RecordingLLM
) -> tuple[BatchAnalysisResponse, ResponseBatchResult]:
    config = settings()

    async def _main() -> tuple[BatchAnalysisResponse, ResponseBatchResult]:
        store = ResponseVectorStore(
            AsyncQdrantClient(location=":memory:"), collection_name=COLLECTION, dimensions=DIMS
        )
        deps = ResponseDependencies(llm=llm, embedder=CountingEmbedder(), store=store)
        try:
            return await run_review_response_pipeline(
                reviews,
                brand_voices=voices,
                review_intelligence_graph=build_review_intelligence_graph(llm),
                catalog=AttributeCatalog(),
                response_deps=deps,
                settings=config,
            )
        finally:
            await deps.close()

    return asyncio.run(_main())


def test_failed_agent3_row_becomes_failed_agent4_row_and_order_is_kept() -> None:
    reviews = [
        _review("R201", "Good Staff"),
        _review("R202", f"Food was fine {FAIL_MARKER}"),
        _review("B101", "Nice branch", brand="ABC Bank"),
        _review("R203", "Excellent coffee"),
    ]
    analysis, responses = _run(reviews, {}, _RecordingLLM())

    assert analysis.failed == 1
    assert [r.review_id for r in responses.results] == ["R201", "R202", "B101", "R203"]
    failed = responses.results[1]
    assert failed.status == RowStatus.Failed
    assert failed.error_details is not None
    assert failed.error_details.startswith("Agent 3 analysis failed")
    assert responses.succeeded == 3


def test_brand_voice_is_applied_to_generation_prompt() -> None:
    voices = {"ABC Cafe": BrandVoice(brand_name="ABC Cafe", tone="cheerful-sunny-tone")}
    llm = _RecordingLLM()
    _run([_review("R201", "Good Staff")], voices, llm)
    assert llm.reply_prompts
    assert "cheerful-sunny-tone" in llm.reply_prompts[0]


def test_build_requests_rejects_missing_agent3_result() -> None:
    reviews = [_review("R201", "Good Staff")]
    analysis = BatchAnalysisResponse(
        results=[],
        attribute_importance=[],
        recurring_positive=[],
        recurring_negative=[],
        total=0,
        succeeded=0,
        failed=0,
    )
    with pytest.raises(ValueError, match="Missing Agent 3 result"):
        build_response_requests(reviews, analysis, {})
