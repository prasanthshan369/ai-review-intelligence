import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import cast

from core.agents.review_intelligence.graph import Agent3State, ReviewIntelligenceGraph
from core.attributes.catalog import AttributeCatalog
from core.schemas.analysis import AttributeSentiment
from core.schemas.enums import RowStatus, Sentiment
from core.schemas.output import Agent3Output
from core.schemas.review import ReviewInput

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _collect_improvement_areas(attributes: Sequence[AttributeSentiment]) -> list[str]:
    seen: set[str] = set()
    areas: list[str] = []
    for attr in attributes:
        if attr.sentiment not in (Sentiment.Negative, Sentiment.Mixed):
            continue
        area = (attr.recommended_improvement_area or "").strip()
        if not area or area in seen:
            continue
        seen.add(area)
        areas.append(area)
    return areas


async def run_agent3(
    review: ReviewInput,
    catalog: AttributeCatalog,
    graph: ReviewIntelligenceGraph,
    *,
    now: Callable[[], datetime] = _utc_now,
) -> Agent3Output:
    """Run the compiled single-review Agent 3 graph and return a structured `Agent3Output`."""
    category = catalog.resolve_category(review.business_category) or review.business_category
    # brand_name is the brand key until DB brand ids exist.
    catalog_attributes = catalog.get_attributes(category, brand_id=review.brand_name)

    initial_state: Agent3State = {
        "review": review,
        "category": category,
        "catalog_attributes": catalog_attributes,
    }
    final_state = cast(Agent3State, await graph.ainvoke(initial_state))

    error = final_state.get("error")
    if error:
        output = Agent3Output(
            review_id=review.review_id,
            status=RowStatus.Failed,
            analysis=None,
            attributes=[],
            evidence_issues=[],
            recommended_improvement_areas=[],
            processing_date=now(),
            error=error,
        )
    else:
        attributes = final_state.get("attributes", [])
        output = Agent3Output(
            review_id=review.review_id,
            status=RowStatus.Success,
            analysis=final_state["review_analysis"],
            attributes=attributes,
            evidence_issues=final_state.get("evidence_issues", []),
            recommended_improvement_areas=_collect_improvement_areas(attributes),
            processing_date=now(),
            error=None,
        )

    logger.info(
        "Agent 3 completed review_id=%s status=%s attribute_count=%d",
        output.review_id,
        output.status.value,
        len(output.attributes),
    )
    return output
