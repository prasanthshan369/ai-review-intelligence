import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime

from core.agents.response_generator.dependencies import ResponseDependencies
from core.agents.response_generator.graph import ResponseGraph, build_response_graph
from core.agents.response_generator.runner import failed_output, run_response
from core.agents.response_generator.uniqueness import BatchMemory, UniquenessChecker
from core.config import Settings
from core.llm.errors import LLMError
from core.schemas import ResponseBatchResult, ResponseOutput, ResponseRequest

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _reject_duplicate_ids(requests: Sequence[ResponseRequest]) -> None:
    seen: set[str] = set()
    for request in requests:
        review_id = request.review.review_id
        if review_id in seen:
            raise ValueError(f"Duplicate review_id in batch: {review_id}")
        seen.add(review_id)


def _group_by_brand(requests: Sequence[ResponseRequest]) -> dict[str, list[int]]:
    """Input indexes per brand, in input order."""
    groups: dict[str, list[int]] = {}
    for index, request in enumerate(requests):
        groups.setdefault(request.review.brand_name, []).append(index)
    return groups


async def _embed_reviews(
    deps: ResponseDependencies, requests: Sequence[ResponseRequest]
) -> list[list[float]]:
    # One embedder call for the whole batch (it batches internally), not one per review.
    vectors = await deps.embedder.embed([request.review.review_text for request in requests])
    if len(vectors) != len(requests):
        raise LLMError(f"Expected {len(requests)} review embeddings, got {len(vectors)}")
    return vectors


async def run_response_batch(
    requests: Sequence[ResponseRequest],
    *,
    deps: ResponseDependencies,
    settings: Settings,
    now: Callable[[], datetime] = _utc_now,
    graph: ResponseGraph | None = None,
    on_response_complete: Callable[[ResponseOutput], Awaitable[None] | None] | None = None,
) -> ResponseBatchResult:
    """Generate replies for a batch: one review embedding call, same-brand reviews in order,
    different brands concurrently (RESPONSE_CONCURRENCY). Results keep input order."""
    _reject_duplicate_ids(requests)
    if not requests:
        return ResponseBatchResult.from_results([])

    await deps.store.ensure_collection()
    checker = UniquenessChecker(
        deps.embedder, deps.store, settings.response_similarity_threshold
    )
    graph = graph or build_response_graph(
        deps.llm, checker=checker, store=deps.store, settings=settings, now=now
    )

    try:
        vectors = await _embed_reviews(deps, requests)
    except (LLMError, ValueError) as exc:
        logger.error("Agent 4 review embedding failed error_type=%s", type(exc).__name__)
        error = f"Embedding failed: {type(exc).__name__}"
        return ResponseBatchResult.from_results(
            [failed_output(request, error, processing_date=now()) for request in requests]
        )

    memory = BatchMemory()
    results: list[ResponseOutput | None] = [None] * len(requests)
    semaphore = asyncio.Semaphore(settings.response_concurrency)

    async def _process_one(index: int) -> ResponseOutput:
        request = requests[index]
        try:
            result = await run_response(
                request,
                graph,
                review_vector=vectors[index],
                batch=memory,
                max_attempts=settings.response_max_attempts,
                now=now,
            )
        except Exception as exc:
            # One bad row must not kill a bulk job; log only review_id and the error type.
            logger.error(
                "Unexpected Agent 4 batch error review_id=%s error_type=%s",
                request.review.review_id,
                type(exc).__name__,
            )
            result = failed_output(
                request, f"Unexpected error: {type(exc).__name__}", processing_date=now()
            )
        if on_response_complete is not None:
            maybe_awaitable = on_response_complete(result)
            if inspect.isawaitable(maybe_awaitable):
                await maybe_awaitable
        return result

    async def _process_brand(indexes: list[int]) -> None:
        # Same-brand reviews run one by one: BatchMemory is not concurrency-safe, and each
        # reply must see the brand's earlier replies from this batch to stay unique.
        async with semaphore:
            for index in indexes:
                results[index] = await _process_one(index)

    await asyncio.gather(*(_process_brand(group) for group in _group_by_brand(requests).values()))
    batch_result = ResponseBatchResult.from_results([r for r in results if r is not None])
    logger.info(
        "Agent 4 batch completed total=%d succeeded=%d failed=%d flagged=%d "
        "approval_required=%d auto_approved=%d low_uniqueness=%d",
        batch_result.total,
        batch_result.succeeded,
        batch_result.failed,
        batch_result.flagged,
        batch_result.approval_required,
        batch_result.auto_approved,
        batch_result.low_uniqueness,
    )
    return batch_result
