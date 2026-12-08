import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import cast

from core.agents.response_generator.graph import ResponseGraph, ResponseState, recursion_limit
from core.agents.response_generator.uniqueness import BatchMemory
from core.schemas import ResponseOutput, ResponseRequest, RowStatus

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def failed_output(
    request: ResponseRequest, error: str, *, processing_date: datetime
) -> ResponseOutput:
    """Failed row for the PDF Agent 4 output; nothing was stored in Qdrant for it."""
    analysis = request.analysis.analysis
    return ResponseOutput(
        review_id=request.review.review_id,
        business_name=request.review.business_name,
        review_sentiment=analysis.overall_sentiment if analysis else None,
        status=RowStatus.Failed,
        error_details=error,
        processing_date=processing_date,
    )


async def run_response(
    request: ResponseRequest,
    graph: ResponseGraph,
    *,
    review_vector: Sequence[float] | None,
    batch: BatchMemory,
    max_attempts: int,
    now: Callable[[], datetime] = _utc_now,
) -> ResponseOutput:
    """Run the compiled single-review Agent 4 graph and return a `ResponseOutput`."""
    initial_state: ResponseState = {
        "request": request,
        "review_vector": list(review_vector) if review_vector is not None else None,
        "batch": batch,
    }
    final_state = cast(
        ResponseState,
        await graph.ainvoke(
            initial_state, config={"recursion_limit": recursion_limit(max_attempts)}
        ),
    )
    error = final_state.get("error")
    output = (
        failed_output(request, error, processing_date=now()) if error else final_state["output"]
    )
    logger.info(
        "Agent 4 completed review_id=%s status=%s attempts=%d guardrail_status=%s "
        "approval_required=%s",
        output.review_id,
        output.status.value,
        output.attempts,
        output.guardrail_status.value if output.guardrail_status else None,
        output.approval_required,
    )
    return output
