import logging
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from core.agents.review_intelligence.nodes import (
    analyze_attributes,
    analyze_review,
    validate_and_correct,
)
from core.agents.review_intelligence.prompts.review_level import DEFAULT_SUPPORTED_LANGUAGES
from core.llm.errors import LLMError, LLMResponseError
from core.llm.protocols import StructuredLLM
from core.schemas.analysis import AttributeSentiment, ReviewAnalysis
from core.schemas.attributes import AttributeDefinition
from core.schemas.review import ReviewInput
from core.validation.evidence import EvidenceCheck

logger = logging.getLogger(__name__)


class Agent3State(TypedDict, total=False):
    """LangGraph state shared across Agent 3 nodes for a single review."""

    review: ReviewInput
    category: str
    catalog_attributes: list[AttributeDefinition]
    review_analysis: ReviewAnalysis
    attributes: list[AttributeSentiment]
    evidence_issues: list[str]
    correction_attempts: int
    error: str


ReviewIntelligenceGraph = CompiledStateGraph[Agent3State, None, Agent3State, Agent3State]


def _format_llm_error(exc: LLMError, review_text: str) -> str:
    """Format `LLMError` as `<ErrorType>: <message>` without leaking review text."""
    if isinstance(exc, LLMResponseError):
        prefix = " ".join(str(exc).split(":", 1)[0].split()) or "Invalid structured response"
        return f"{type(exc).__name__}: {prefix}"

    message = " ".join(str(exc).split()) or "LLM request failed"
    collapsed_review = " ".join(review_text.split())
    if collapsed_review and collapsed_review in message:
        message = message.replace(collapsed_review, "[REDACTED]")
    if review_text and review_text in message:
        message = message.replace(review_text, "[REDACTED]")
    return f"{type(exc).__name__}: {message}"


def _format_evidence_issue(check: EvidenceCheck) -> str:
    if check.reason:
        return f"{check.attribute_id}: {check.status.value} ({check.reason})"
    return f"{check.attribute_id}: {check.status.value}"


def build_review_intelligence_graph(
    llm: StructuredLLM,
    *,
    max_corrections: int = 1,
    supported_languages: str = DEFAULT_SUPPORTED_LANGUAGES,
) -> ReviewIntelligenceGraph:
    """Build and compile the single-review Agent 3 LangGraph workflow."""
    if max_corrections < 0:
        raise ValueError("max_corrections must be >= 0")

    async def review_level_node(state: Agent3State) -> Agent3State:
        review = state["review"]
        # Catch only expected LLMError failures so row-level errors short-circuit cleanly
        # while programming bugs (e.g. RuntimeError, TypeError) propagate loudly.
        try:
            analysis = await analyze_review(
                review, llm, supported_languages=supported_languages
            )
        except LLMError as exc:
            logger.warning(
                "Agent 3 node failed node=review_level review_id=%s error_type=%s",
                review.review_id,
                type(exc).__name__,
            )
            return {"error": _format_llm_error(exc, review.review_text)}
        return {"review_analysis": analysis}

    async def attribute_level_node(state: Agent3State) -> Agent3State:
        review = state["review"]
        # Catch only expected LLMError failures so row-level errors short-circuit cleanly
        # while programming bugs propagate instead of being masked as row failures.
        try:
            attributes = await analyze_attributes(
                review,
                state["review_analysis"],
                state["catalog_attributes"],
                llm,
                category=state["category"],
                supported_languages=supported_languages,
            )
        except LLMError as exc:
            logger.warning(
                "Agent 3 node failed node=attribute_level review_id=%s error_type=%s",
                review.review_id,
                type(exc).__name__,
            )
            return {"error": _format_llm_error(exc, review.review_text)}
        return {"attributes": attributes}

    async def evidence_check_node(state: Agent3State) -> Agent3State:
        outcome = await validate_and_correct(
            state["review"],
            state["review_analysis"],
            state["catalog_attributes"],
            state["attributes"],
            llm,
            category=state["category"],
            max_corrections=max_corrections,
            supported_languages=supported_languages,
        )
        return {
            "attributes": outcome.attributes,
            "evidence_issues": [_format_evidence_issue(check) for check in outcome.dropped],
            "correction_attempts": outcome.correction_attempts,
        }

    def route_after_review(state: Agent3State) -> str:
        return END if state.get("error") else "attribute_level"

    def route_after_attributes(state: Agent3State) -> str:
        return END if state.get("error") else "evidence_check"

    builder: StateGraph[Agent3State, None, Agent3State, Agent3State] = StateGraph(Agent3State)
    builder.add_node("review_level", review_level_node)
    builder.add_node("attribute_level", attribute_level_node)
    builder.add_node("evidence_check", evidence_check_node)

    builder.add_edge(START, "review_level")
    builder.add_conditional_edges(
        "review_level",
        route_after_review,
        {"attribute_level": "attribute_level", END: END},
    )
    builder.add_conditional_edges(
        "attribute_level",
        route_after_attributes,
        {"evidence_check": "evidence_check", END: END},
    )
    builder.add_edge("evidence_check", END)

    return builder.compile()
