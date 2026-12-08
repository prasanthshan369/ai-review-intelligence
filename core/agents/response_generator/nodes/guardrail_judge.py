import logging

from core.agents.response_generator.prompts.guardrail_judge import (
    GUARDRAIL_JUDGE_SYSTEM_PROMPT,
    build_guardrail_judge_prompt,
)
from core.guardrails import REVIEW_ONLY_CATEGORIES
from core.llm.protocols import StructuredLLM
from core.schemas import BrandVoice, LLMJudgeResult, ReviewInput

logger = logging.getLogger(__name__)

# Deterministic judging: the same reply should get the same verdict.
_JUDGE_TEMPERATURE = 0.0


async def run_guardrail_judge(
    llm: StructuredLLM,
    *,
    review: ReviewInput,
    reply_text: str,
    brand_voice: BrandVoice,
) -> LLMJudgeResult:
    """Ask the LLM to judge one reply. `LLMError` propagates; the caller records it as
    `judge_error` so the response goes to human approval instead of passing silently."""
    result = await llm.generate_structured(
        build_guardrail_judge_prompt(review, reply_text, brand_voice),
        LLMJudgeResult,
        system_instruction=GUARDRAIL_JUDGE_SYSTEM_PROMPT,
        temperature=_JUDGE_TEMPERATURE,
    )
    # Legal/medical/financial describe the customer's complaint, not the reply: review rules
    # already flag them, and as judge findings they would block every reply to such a review
    # (observed live in Step 5). The model may echo "rule"; findings are attributed to the LLM.
    findings = [
        finding.model_copy(update={"source": "llm"})
        for finding in result.findings
        if finding.category not in REVIEW_ONLY_CATEGORIES
    ]
    dropped = len(result.findings) - len(findings)
    logger.info(
        "Guardrail judge completed review_id=%s passed=%s findings=%d dropped_review_only=%d",
        review.review_id,
        not findings,
        len(findings),
        dropped,
    )
    return LLMJudgeResult(passed=not findings, findings=findings)
