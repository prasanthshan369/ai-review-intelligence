import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime

from core.agents.review_intelligence.graph import ReviewIntelligenceGraph
from core.agents.review_intelligence.runner import run_agent3
from core.aggregation.attributes import compute_attribute_importance, find_recurring
from core.attributes.catalog import AttributeCatalog
from core.schemas.enums import RowStatus
from core.schemas.output import Agent3Output, BatchAnalysisResponse
from core.schemas.review import ReviewInput

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


async def run_agent3_batch(
    reviews: Sequence[ReviewInput],
    catalog: AttributeCatalog,
    graph: ReviewIntelligenceGraph,
    *,
    concurrency: int = 2,
    recurring_min_mentions: int = 2,
    now: Callable[[], datetime] = _utc_now,
    on_review_complete: Callable[[Agent3Output], Awaitable[None] | None] | None = None,
) -> BatchAnalysisResponse:
    """Run Agent 3 across a batch of reviews with bounded concurrency and aggregation."""
    if concurrency < 1:
        raise ValueError("concurrency must be >= 1")
    if recurring_min_mentions < 1:
        raise ValueError("recurring_min_mentions must be >= 1")

    seen_ids: set[str] = set()
    for review in reviews:
        if review.review_id in seen_ids:
            raise ValueError(f"Duplicate review_id in batch: {review.review_id}")
        seen_ids.add(review.review_id)

    if not reviews:
        logger.info("Agent 3 batch completed total=0 succeeded=0 failed=0")
        return BatchAnalysisResponse(
            results=[],
            attribute_importance=[],
            recurring_positive=[],
            recurring_negative=[],
            total=0,
            succeeded=0,
            failed=0,
        )

    semaphore = asyncio.Semaphore(concurrency)

    async def _process_one(review: ReviewInput) -> Agent3Output:
        async with semaphore:
            try:
                result = await run_agent3(review, catalog, graph, now=now)
            except Exception as exc:
                # One bad row must not kill a bulk job, so record it as Failed and
                # log only review_id and error_type (no exc_info) to avoid leaking review text.
                logger.error(
                    "Unexpected Agent 3 batch error review_id=%s error_type=%s",
                    review.review_id,
                    type(exc).__name__,
                )
                result = Agent3Output(
                    review_id=review.review_id,
                    status=RowStatus.Failed,
                    analysis=None,
                    attributes=[],
                    evidence_issues=[],
                    recommended_improvement_areas=[],
                    processing_date=now(),
                    error=f"Unexpected error: {type(exc).__name__}",
                )
            if on_review_complete is not None:
                maybe_awaitable = on_review_complete(result)
                if inspect.isawaitable(maybe_awaitable):
                    await maybe_awaitable
            return result

    results = list(await asyncio.gather(*(_process_one(review) for review in reviews)))
    attribute_importance = compute_attribute_importance(reviews, results)
    recurring_positive, recurring_negative = find_recurring(
        attribute_importance,
        min_mentions=recurring_min_mentions,
    )

    succeeded = sum(1 for item in results if item.status == RowStatus.Success)
    failed = len(results) - succeeded
    logger.info(
        "Agent 3 batch completed total=%d succeeded=%d failed=%d "
        "importance_count=%d recurring_positive=%d recurring_negative=%d",
        len(results),
        succeeded,
        failed,
        len(attribute_importance),
        len(recurring_positive),
        len(recurring_negative),
    )
    return BatchAnalysisResponse(
        results=results,
        attribute_importance=attribute_importance,
        recurring_positive=recurring_positive,
        recurring_negative=recurring_negative,
        total=len(results),
        succeeded=succeeded,
        failed=failed,
    )
