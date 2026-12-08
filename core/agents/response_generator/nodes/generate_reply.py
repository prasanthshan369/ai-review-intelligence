import logging

from core.agents.response_generator.prompts.reply_generation import (
    SYSTEM_INSTRUCTION,
    build_generation_prompt,
)
from core.llm.errors import LLMResponseError
from core.llm.protocols import StructuredLLM
from core.schemas import GeneratedReply, ResponseContext
from core.validation.evidence import normalize_for_match

logger = logging.getLogger(__name__)


async def generate_reply(
    llm: StructuredLLM,
    context: ResponseContext,
    *,
    previous_draft: str | None = None,
    feedback: str | None = None,
    temperature: float,
) -> GeneratedReply:
    """Generate (or regenerate, with `previous_draft` + `feedback`) one reply.

    `LLMError` propagates; the Step 7 runner decides whether to retry or fail the row.
    The model's own `approval_required`/`manual_review_reason` is kept: Step 7 ORs it into
    the final approval decision (PDF D "Approval Required / Reason for Manual Review").
    """
    reply = await llm.generate_structured(
        build_generation_prompt(context, previous_draft=previous_draft, feedback=feedback),
        GeneratedReply,
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=temperature,
    )
    # A retry that repeats the rejected draft wastes an attempt; surface it as a bad response.
    if previous_draft is not None and normalize_for_match(
        reply.generated_response
    ) == normalize_for_match(previous_draft):
        raise LLMResponseError("regeneration returned the same draft")
    reply = reply.model_copy(
        update={"response_language": reply.response_language.strip().lower()}
    )
    logger.info(
        "Reply generated review_id=%s regeneration=%s language=%s relevance=%.2f "
        "model_approval_required=%s chars=%d",
        context.review.review_id,
        previous_draft is not None,
        reply.response_language,
        reply.contextual_relevance,
        reply.approval_required,
        len(reply.generated_response),
    )
    return reply
