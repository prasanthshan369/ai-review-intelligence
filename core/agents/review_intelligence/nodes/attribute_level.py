import logging
from collections.abc import Sequence

from core.agents.review_intelligence.prompts.attribute_level import (
    ATTRIBUTE_LEVEL_SYSTEM_PROMPT,
    build_attribute_level_prompt,
)
from core.agents.review_intelligence.prompts.review_level import DEFAULT_SUPPORTED_LANGUAGES
from core.llm.protocols import StructuredLLM
from core.schemas.analysis import AttributeAnalysisResult, AttributeSentiment, ReviewAnalysis
from core.schemas.attributes import AttributeDefinition
from core.schemas.review import ReviewInput

logger = logging.getLogger(__name__)


def _normalize_attributes(
    items: Sequence[AttributeSentiment],
    catalog_attributes: Sequence[AttributeDefinition],
    *,
    category: str,
    review_id: str,
) -> list[AttributeSentiment]:
    # Catalog is the source of truth for names, hierarchy links, and known/new flags
    # because the LLM may drift on display names, parent labels, or category strings.
    by_id = {defn.attribute_id: defn for defn in catalog_attributes}
    deduped: dict[str, AttributeSentiment] = {}

    for item in items:
        defn = by_id.get(item.attribute_id)
        if defn is not None:
            parent_defn = by_id.get(defn.parent_id) if defn.parent_id is not None else None
            normalized = item.model_copy(
                update={
                    "attribute": defn.name,
                    "parent_attribute": parent_defn.name if parent_defn is not None else None,
                    "attribute_category": category,
                    "is_new": False,
                }
            )
        else:
            normalized = item.model_copy(
                update={
                    "attribute_category": category,
                    "is_new": True,
                }
            )

        existing = deduped.get(normalized.attribute_id)
        if existing is None:
            deduped[normalized.attribute_id] = normalized
        else:
            logger.warning(
                "Duplicate attribute_id in LLM output review_id=%s attribute_id=%s",
                review_id,
                normalized.attribute_id,
            )
            if normalized.confidence > existing.confidence:
                deduped[normalized.attribute_id] = normalized

    return list(deduped.values())


async def analyze_attributes(
    review: ReviewInput,
    review_analysis: ReviewAnalysis,
    attributes: Sequence[AttributeDefinition],
    llm: StructuredLLM,
    *,
    category: str,
    correction_note: str | None = None,
    supported_languages: str = DEFAULT_SUPPORTED_LANGUAGES,
) -> list[AttributeSentiment]:
    """Run Node 2 attribute-level sentiment extraction and normalize against the catalog."""
    prompt = build_attribute_level_prompt(
        review,
        review_analysis,
        attributes,
        correction_note=correction_note,
        supported_languages=supported_languages,
    )
    result = await llm.generate_structured(
        prompt,
        AttributeAnalysisResult,
        system_instruction=ATTRIBUTE_LEVEL_SYSTEM_PROMPT,
    )
    normalized = _normalize_attributes(
        result.attributes,
        attributes,
        category=category,
        review_id=review.review_id,
    )
    logger.info(
        "Attribute-level analysis completed review_id=%s attribute_count=%d",
        review.review_id,
        len(normalized),
    )
    return normalized
