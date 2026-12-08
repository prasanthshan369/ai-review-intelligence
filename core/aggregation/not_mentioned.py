"""PDF Agent 3 A.6: report configured attributes a review did not mention (no sentiment)."""

from collections.abc import Mapping, Sequence

from core.attributes.catalog import AttributeCatalog
from core.schemas.enums import RowStatus
from core.schemas.output import Agent3Output
from core.schemas.review import ReviewInput


def not_mentioned_attributes(
    review: ReviewInput, result: Agent3Output, catalog: AttributeCatalog
) -> list[str]:
    """Configured attribute names (category defaults + brand custom) with no extracted mention.

    Failed rows return [] because nothing was analysed. Model-proposed (`is_new`) attributes
    are mentions too, but they are not configured, so they never appear here.
    """
    if result.status != RowStatus.Success:
        return []
    category = catalog.resolve_category(review.business_category) or review.business_category
    configured = catalog.get_attributes(category, brand_id=review.brand_name)
    found = {attr.attribute_id for attr in result.attributes}
    return [attr.name for attr in configured if attr.attribute_id not in found]


def not_mentioned_by_review(
    reviews: Sequence[ReviewInput],
    results: Sequence[Agent3Output],
    catalog: AttributeCatalog,
) -> dict[str, list[str]]:
    """`not_mentioned_attributes` for every result, keyed by review_id."""
    by_id: Mapping[str, ReviewInput] = {review.review_id: review for review in reviews}
    return {
        result.review_id: not_mentioned_attributes(by_id[result.review_id], result, catalog)
        for result in results
        if result.review_id in by_id
    }
