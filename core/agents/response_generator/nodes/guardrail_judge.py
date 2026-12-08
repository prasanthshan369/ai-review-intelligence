import logging

from core.agents.response_generator.prompts.guardrail_judge import (
    GUARDRAIL_JUDGE_SYSTEM_PROMPT,
    build_guardrail_judge_prompt,
)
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
    # The model may echo "rule"; judge findings are always attributed to the LLM.
    findings = [finding.model_copy(update={"source": "llm"}) for finding in result.findings]
    logger.info(
        "Guardrail judge completed review_id=%s passed=%s findings=%d",
        review.review_id,
        result.passed,
        len(findings),
    )
    return LLMJudgeResult(passed=result.passed, findings=findings)
