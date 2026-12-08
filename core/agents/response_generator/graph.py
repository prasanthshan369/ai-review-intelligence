import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TypedDict
from uuid import UUID, uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from core.agents.response_generator.attempts import (
    build_final_output,
    select_final_attempt,
    should_run_judge,
)
from core.agents.response_generator.errors import ContextUnavailableError, VectorStoreError
from core.agents.response_generator.feedback import build_combined_feedback
from core.agents.response_generator.nodes import (
    build_response_context,
    generate_reply,
    run_guardrail_judge,
)
from core.agents.response_generator.uniqueness import BatchMemory, UniquenessChecker
from core.agents.response_generator.vector_store import ResponseVectorStore
from core.config import Settings
from core.guardrails import check_reply
from core.llm.errors import LLMError
from core.llm.protocols import StructuredLLM
from core.schemas import (
    ApprovalStatus,
    AttemptRecord,
    GeneratedReply,
    GuardrailFinding,
    ResponseContext,
    ResponseOutput,
    ResponseRequest,
    StoredResponse,
)

logger = logging.getLogger(__name__)


class ResponseState(TypedDict, total=False):
    """LangGraph state for one review's generate -> evaluate -> regenerate loop."""

    request: ResponseRequest
    review_vector: list[float] | None
    batch: BatchMemory
    context: ResponseContext
    draft: GeneratedReply
    attempts: list[AttemptRecord]
    # Set when a regeneration call fails: the loop stops and keeps the earlier attempts.
    regeneration_error: str
    output: ResponseOutput
    error: str


ResponseGraph = CompiledStateGraph[ResponseState, None, ResponseState, ResponseState]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def recursion_limit(max_attempts: int) -> int:
    """LangGraph step budget: context + (generate + evaluate) per attempt + finalize + slack."""
    return 2 * max_attempts + 5


def build_response_graph(
    llm: StructuredLLM,
    *,
    checker: UniquenessChecker,
    store: ResponseVectorStore,
    settings: Settings,
    now: Callable[[], datetime] = _utc_now,
    new_response_id: Callable[[], UUID] = uuid4,
) -> ResponseGraph:
    """Build and compile the single-review Agent 4 LangGraph workflow."""
    max_attempts = settings.response_max_attempts

    async def context_node(state: ResponseState) -> ResponseState:
        request = state["request"]
        try:
            context = await build_response_context(
                request,
                store=store,
                review_vector=state.get("review_vector"),
                top_k=settings.response_examples_top_k,
            )
        except ContextUnavailableError as exc:
            return {"error": str(exc)}
        except VectorStoreError as exc:
            return {"error": f"Context retrieval failed: {type(exc).__name__}"}
        return {"context": context, "attempts": []}

    async def generate_node(state: ResponseState) -> ResponseState:
        context = state["context"]
        attempts = state["attempts"]
        previous = attempts[-1] if attempts else None
        feedback = (
            build_combined_feedback(previous.uniqueness, previous.reply_findings)
            if previous
            else None
        )
        try:
            draft = await generate_reply(
                llm,
                context,
                previous_draft=previous.reply.generated_response if previous else None,
                feedback=feedback,
                temperature=settings.response_generation_temperature,
            )
        except LLMError as exc:
            logger.warning(
                "Agent 4 generation failed review_id=%s attempt=%d error_type=%s",
                context.review.review_id,
                len(attempts) + 1,
                type(exc).__name__,
            )
            if not attempts:
                return {"error": f"Generation failed: {type(exc).__name__}"}
            # A failed retry must not discard an earlier usable draft; finalize with it.
            return {"regeneration_error": type(exc).__name__}
        return {"draft": draft}

    async def evaluate_node(state: ResponseState) -> ResponseState:
        context = state["context"]
        review = context.review
        draft = state["draft"]
        try:
            uniqueness = await checker.check(
                draft.generated_response,
                review_id=review.review_id,
                brand_voice=context.brand_voice,
                brand_name=review.brand_name,
                gbp_location_id=review.gbp_location_id,
                batch=state["batch"],
            )
        except (LLMError, VectorStoreError) as exc:
            return {"error": f"Uniqueness check failed: {type(exc).__name__}"}

        findings: list[GuardrailFinding] = check_reply(
            draft.generated_response,
            review_text=review.review_text,
            reply_language=draft.response_language,
        )
        judge_error: str | None = None
        # Cheap checks first: the judge costs an LLM call, so it only sees drafts that would
        # otherwise be accepted. A draft that skips it is regenerated or, on the last attempt,
        # already requires approval.
        if (
            not uniqueness.needs_regeneration
            and not findings
            and should_run_judge(
                judge_enabled=settings.response_llm_judge_enabled,
                response_language=draft.response_language,
            )
        ):
            try:
                judge = await run_guardrail_judge(
                    llm, review=review, reply_text=draft.generated_response,
                    brand_voice=context.brand_voice,
                )  # fmt: skip
                findings.extend(judge.findings)
            except LLMError as exc:
                judge_error = type(exc).__name__

        attempt = AttemptRecord(
            attempt=len(state["attempts"]) + 1,
            reply=draft,
            uniqueness=uniqueness,
            reply_findings=findings,
            judge_error=judge_error,
        )
        logger.info(
            "Agent 4 attempt evaluated review_id=%s attempt=%d max_similarity=%.4f "
            "generic_phrases=%d reply_findings=%d judge_error=%s",
            review.review_id,
            attempt.attempt,
            uniqueness.result.max_similarity,
            len(uniqueness.generic_phrases),
            len(findings),
            judge_error,
        )
        return {"attempts": [*state["attempts"], attempt]}

    async def finalize_node(state: ResponseState) -> ResponseState:
        context = state["context"]
        review = context.review
        attempts = state["attempts"]
        final_index = select_final_attempt(attempts)
        final = attempts[final_index]
        response_id = new_response_id()
        output = build_final_output(
            context,
            attempts,
            final_index=final_index,
            response_id=response_id,
            default_auto_approve=settings.response_auto_approve_positive,
            processing_date=now(),
        )
        # Only the kept reply becomes history, once; intermediate drafts never do.
        stored = StoredResponse(
            response_id=response_id,
            review_id=review.review_id,
            brand_name=review.brand_name,
            business_name=review.business_name,
            gbp_location_id=review.gbp_location_id,
            approval_status=ApprovalStatus.Pending,
            generated_response=final.reply.generated_response,
            response_language=final.reply.response_language,
            created_at=output.processing_date,
        )
        try:
            await checker.remember(stored, final.uniqueness.vector, state["batch"])
        except VectorStoreError as exc:
            return {"error": f"Storing response failed: {type(exc).__name__}"}
        return {"output": output}

    def route_after_context(state: ResponseState) -> str:
        return END if state.get("error") else "generate"

    def route_after_generate(state: ResponseState) -> str:
        if state.get("error"):
            return END
        return "finalize" if state.get("regeneration_error") else "evaluate"

    def route_after_evaluate(state: ResponseState) -> str:
        if state.get("error"):
            return END
        attempts = state["attempts"]
        if attempts[-1].needs_regeneration and len(attempts) < max_attempts:
            return "generate"
        return "finalize"

    builder: StateGraph[ResponseState, None, ResponseState, ResponseState] = StateGraph(
        ResponseState
    )
    builder.add_node("context", context_node)
    builder.add_node("generate", generate_node)
    builder.add_node("evaluate", evaluate_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "context")
    builder.add_conditional_edges(
        "context", route_after_context, {"generate": "generate", END: END}
    )
    builder.add_conditional_edges(
        "generate",
        route_after_generate,
        {"evaluate": "evaluate", "finalize": "finalize", END: END},
    )
    builder.add_conditional_edges(
        "evaluate",
        route_after_evaluate,
        {"generate": "generate", "finalize": "finalize", END: END},
    )
    builder.add_edge("finalize", END)
    return builder.compile()
