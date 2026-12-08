import asyncio
import logging
from collections.abc import Sequence

from core.agents.response_generator.errors import ContextUnavailableError
from core.agents.response_generator.language import (
    detect_language_hint,
    resolve_target_language,
)
from core.agents.response_generator.vector_store import ResponseVectorStore
from core.guardrails import check_review, has_refund_request
from core.schemas import (
    MAX_CONTEXT_EXAMPLE_CHARS,
    ResponseContext,
    ResponseRequest,
    RowStatus,
    SimilarityHit,
)
from core.validation.evidence import normalize_for_match

logger = logging.getLogger(__name__)


def _cap(text: str) -> str:
    if len(text) <= MAX_CONTEXT_EXAMPLE_CHARS:
        return text
    return text[: MAX_CONTEXT_EXAMPLE_CHARS - 1].rstrip() + "…"


def _unique_texts(hits: Sequence[SimilarityHit], seen: set[str]) -> list[str]:
    """Capped texts in hit order, skipping any whose normalized form is already in `seen`."""
    texts: list[str] = []
    for hit in hits:
        key = normalize_for_match(hit.response.generated_response)
        if key in seen:
            continue
        seen.add(key)
        texts.append(_cap(hit.response.generated_response))
    return texts


async def _retrieve_examples(
    store: ResponseVectorStore,
    vector: Sequence[float],
    *,
    brand_name: str,
    review_id: str,
    top_k: int,
) -> tuple[list[str], list[str]]:
    history, approved = await asyncio.gather(
        store.search_brand_history(
            vector, brand_name=brand_name, limit=top_k, exclude_review_id=review_id
        ),
        store.search_approved_examples(
            vector, brand_name=brand_name, limit=top_k, exclude_review_id=review_id
        ),
    )
    # Approved replies also appear in history (Pending + Approved); keep them once, as
    # style examples, so the prompt does not quote the same reply twice.
    seen: set[str] = set()
    approved_examples = _unique_texts(approved, seen)
    previous_responses = _unique_texts(history, seen)
    return previous_responses, approved_examples


async def build_response_context(
    request: ResponseRequest,
    *,
    store: ResponseVectorStore,
    review_vector: Sequence[float] | None,
    top_k: int,
) -> ResponseContext:
    """Assemble the generation context for one review from Agent 3 output and history.

    `review_vector` is passed in rather than embedded here so the Step 7 runner can embed
    every review text of a batch in one embedding call. None (or `top_k == 0`) skips history.
    """
    if top_k < 0:
        raise ValueError("top_k must not be negative")
    agent3 = request.analysis
    # M6: Agent 4 never re-runs Agent 3; the runner turns this into a Failed ResponseOutput.
    if agent3.status == RowStatus.Failed or agent3.analysis is None:
        raise ContextUnavailableError(f"Agent 3 analysis failed: {agent3.error or 'no analysis'}")
    analysis = agent3.analysis
    review = request.review

    previous_responses: list[str] = []
    approved_examples: list[str] = []
    if review_vector is not None and top_k > 0:
        previous_responses, approved_examples = await _retrieve_examples(
            store,
            review_vector,
            brand_name=review.brand_name,
            review_id=review.review_id,
            top_k=top_k,
        )

    target_language = resolve_target_language(
        request.brand_voice, detect_language_hint(review.review_text)
    )
    context = ResponseContext(
        review=review,
        brand_voice=request.brand_voice,
        sentiment=analysis.overall_sentiment,
        customer_experience=analysis.customer_experience,
        positive_aspects=analysis.positive_aspects,
        negative_aspects=analysis.negative_aspects,
        key_topics=analysis.key_topics,
        complaint_categories=analysis.complaint_categories,
        customer_intent=analysis.customer_intent,
        target_language=target_language,
        refund_requested=has_refund_request(review.review_text),
        review_findings=check_review(review, agent3),
        previous_responses=previous_responses,
        approved_examples=approved_examples,
    )
    logger.info(
        "Response context built review_id=%s language=%s refund_requested=%s "
        "review_findings=%d previous=%d examples=%d",
        review.review_id,
        target_language,
        context.refund_requested,
        len(context.review_findings),
        len(previous_responses),
        len(approved_examples),
    )
    return context
