import logging

from core.agents.review_intelligence.prompts.review_level import (
    DEFAULT_SUPPORTED_LANGUAGES,
    REVIEW_LEVEL_SYSTEM_PROMPT,
    build_review_level_prompt,
)
from core.llm.protocols import StructuredLLM
from core.schemas.analysis import ReviewAnalysis
from core.schemas.review import ReviewInput

logger = logging.getLogger(__name__)


async def analyze_review(
    review: ReviewInput,
    llm: StructuredLLM,
    *,
    supported_languages: str = DEFAULT_SUPPORTED_LANGUAGES,
) -> ReviewAnalysis:
    """Run Node 1 review-level sentiment and intent analysis for a single review."""
    prompt = build_review_level_prompt(review, supported_languages=supported_languages)
    analysis = await llm.generate_structured(
        prompt,
        ReviewAnalysis,
        system_instruction=REVIEW_LEVEL_SYSTEM_PROMPT,
    )
    logger.info(
        "Review-level analysis completed review_id=%s sentiment=%s",
        review.review_id,
        analysis.overall_sentiment.value,
    )
    return analysis
