"""One upload, both agents: Agent 3 analysis first, then Agent 4 replies for the same reviews."""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime

from core.agents.response_generator.batch import run_response_batch
from core.agents.response_generator.brand_config import voice_for
from core.agents.response_generator.dependencies import ResponseDependencies
from core.agents.review_intelligence import ReviewIntelligenceGraph, run_agent3_batch
from core.attributes import AttributeCatalog
from core.config import Settings
from core.schemas import (
    BatchAnalysisResponse,
    BrandVoice,
    ResponseBatchResult,
    ResponseRequest,
    ReviewInput,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def build_response_requests(
    reviews: Sequence[ReviewInput],
    analysis: BatchAnalysisResponse,
    brand_voices: Mapping[str, BrandVoice],
) -> list[ResponseRequest]:
    """Pair each review with its Agent 3 result and brand voice, keeping input order.

    A Failed Agent 3 row is still passed on: the Agent 4 context node then fails it with
    "Agent 3 analysis failed: ..." so every input review has an output row.
    """
    by_id = {result.review_id: result for result in analysis.results}
    requests: list[ResponseRequest] = []
    for review in reviews:
        result = by_id.get(review.review_id)
        if result is None:
            raise ValueError(f"Missing Agent 3 result for review_id: {review.review_id}")
        requests.append(
            ResponseRequest(
                review=review,
                analysis=result,
                brand_voice=voice_for(review.brand_name, brand_voices),
            )
        )
    return requests


async def run_review_response_pipeline(
    reviews: Sequence[ReviewInput],
    *,
    brand_voices: Mapping[str, BrandVoice],
    review_intelligence_graph: ReviewIntelligenceGraph,
    catalog: AttributeCatalog,
    response_deps: ResponseDependencies,
    settings: Settings,
    now: Callable[[], datetime] = _utc_now,
) -> tuple[BatchAnalysisResponse, ResponseBatchResult]:
    """Run Agent 3 on the batch, then Agent 4 on the same reviews (architecture section 4).

    This re-runs Agent 3 on every call; the DB/API step reuses stored Agent 3 results instead.
    """
    analysis = await run_agent3_batch(
        reviews,
        catalog,
        review_intelligence_graph,
        concurrency=settings.review_intelligence_concurrency,
        recurring_min_mentions=settings.recurring_min_mentions,
        now=now,
    )
    requests = build_response_requests(reviews, analysis, brand_voices)
    responses = await run_response_batch(
        requests, deps=response_deps, settings=settings, now=now
    )
    return analysis, responses
