"""Shared builders and a scripted LLM for Agent 4 graph and runner tests (no network)."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

from pydantic import BaseModel
from qdrant_client import AsyncQdrantClient

from core.agents.response_generator import ResponseDependencies, ResponseVectorStore
from core.config import Settings
from core.embeddings import FakeEmbedder
from core.schemas import (
    Agent3Output,
    BrandVoice,
    GeneratedReply,
    LLMJudgeResult,
    ResponseRequest,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

T = TypeVar("T", bound=BaseModel)

DIMS = 64
COLLECTION = "responses_test"
NOW = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)

ReplyScript = Callable[[str], GeneratedReply | BaseException]


def settings(**overrides: Any) -> Settings:
    data: dict[str, Any] = {
        "llm_mode": "fake",
        "response_embedding_provider": "fake",
        "response_embedding_dimensions": DIMS,
        "response_qdrant_path": ":memory:",
        "response_qdrant_collection": COLLECTION,
        "response_max_attempts": 3,
        "response_llm_judge_enabled": True,
        "response_auto_approve_positive": False,
        "response_concurrency": 2,
        "response_examples_top_k": 3,
    }
    data.update(overrides)
    return Settings(_env_file=None, **data)  # type: ignore[call-arg]


def reply(text: str, **overrides: Any) -> GeneratedReply:
    data: dict[str, Any] = {
        "generated_response": text,
        "response_language": "en",
        "contextual_relevance": 0.9,
        "approval_required": False,
    }
    data.update(overrides)
    return GeneratedReply(**data)


def request(
    review_id: str = "R201",
    text: str = "Good Staff",
    *,
    brand: str = "ABC Cafe",
    stars: int = 5,
    sentiment: Sentiment = Sentiment.Positive,
    failed_error: str | None = None,
    brand_voice: BrandVoice | None = None,
) -> ResponseRequest:
    review = ReviewInput(
        review_id=review_id,
        brand_name=brand,
        business_name=f"{brand} - Anna Nagar",
        business_category="Restaurant / Hotel",
        review_text=text,
        star_rating=stars,
        gbp_location_id="locations/anna-nagar",
    )
    if failed_error is not None:
        analysis = Agent3Output(
            review_id=review_id, status=RowStatus.Failed, processing_date=NOW, error=failed_error
        )
    else:
        analysis = Agent3Output(
            review_id=review_id,
            status=RowStatus.Success,
            processing_date=NOW,
            analysis=ReviewAnalysis(
                overall_sentiment=sentiment,
                overall_confidence=0.9,
                customer_experience=f"{sentiment.value} visit",
                key_topics=[],
                positive_aspects=[text] if sentiment == Sentiment.Positive else [],
                negative_aspects=[text] if sentiment != Sentiment.Positive else [],
                complaint_categories=[],
                customer_intent="Feedback",
                ai_analysis="test",
            ),
        )
    return ResponseRequest(
        review=review, analysis=analysis, brand_voice=brand_voice or BrandVoice(brand_name=brand)
    )


class ScriptedLLM:
    """Replies come from `script(prompt)`; judge verdicts from `judge` (default: passed)."""

    def __init__(
        self,
        script: ReplyScript,
        *,
        judge: LLMJudgeResult | BaseException | None = None,
        delay: float = 0.0,
    ) -> None:
        self._script = script
        self._judge = judge or LLMJudgeResult(passed=True)
        self._delay = delay
        self.generation_prompts: list[str] = []
        self.judge_calls = 0
        self.in_flight = 0
        self.max_in_flight = 0

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        if response_model is LLMJudgeResult:
            self.judge_calls += 1
            if isinstance(self._judge, BaseException):
                raise self._judge
            return response_model.model_validate(self._judge.model_dump())
        assert response_model is GeneratedReply
        self.generation_prompts.append(prompt)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(self._delay)
            outcome = self._script(prompt)
        finally:
            self.in_flight -= 1
        if isinstance(outcome, BaseException):
            raise outcome
        return response_model.model_validate(outcome.model_dump())


def sequence(*outcomes: GeneratedReply | BaseException) -> ReplyScript:
    """Return the outcomes in order, one per generation call."""
    queue = list(outcomes)

    def _next(prompt: str) -> GeneratedReply | BaseException:
        return queue.pop(0)

    return _next


class CountingEmbedder(FakeEmbedder):
    """FakeEmbedder that records each embed() call's batch size, or fails on demand."""

    def __init__(self, dimensions: int = DIMS, *, fail: BaseException | None = None) -> None:
        super().__init__(dimensions)
        self.calls: list[int] = []
        self._fail = fail

    async def embed(self, texts: Any) -> list[list[float]]:
        self.calls.append(len(texts))
        if self._fail is not None:
            raise self._fail
        return await super().embed(texts)


def dependencies(llm: ScriptedLLM, embedder: FakeEmbedder | None = None) -> ResponseDependencies:
    store = ResponseVectorStore(
        AsyncQdrantClient(location=":memory:"), collection_name=COLLECTION, dimensions=DIMS
    )
    return ResponseDependencies(llm=llm, embedder=embedder or CountingEmbedder(), store=store)


async def point_count(deps: ResponseDependencies) -> int:
    result = await deps.store._client.count(COLLECTION)
    return result.count
