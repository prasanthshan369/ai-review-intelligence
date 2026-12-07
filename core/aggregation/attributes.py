from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.reviews import index_reviews_by_id
from core.schemas.enums import RowStatus, Sentiment
from core.schemas.output import Agent3Output, AttributeImportance
from core.schemas.review import ReviewInput


@dataclass
class _AttributeAccumulator:
    attribute: str
    positive_count: int = 0
    negative_count: int = 0
    neutral_count: int = 0
    mixed_count: int = 0

    @property
    def mention_count(self) -> int:
        return (
            self.positive_count
            + self.negative_count
            + self.neutral_count
            + self.mixed_count
        )

    def add(self, sentiment: Sentiment) -> None:
        if sentiment == Sentiment.Positive:
            self.positive_count += 1
        elif sentiment == Sentiment.Negative:
            self.negative_count += 1
        elif sentiment == Sentiment.Neutral:
            self.neutral_count += 1
        elif sentiment == Sentiment.Mixed:
            self.mixed_count += 1


def _accumulate_attribute_mentions(
    reviews_by_id: Mapping[str, ReviewInput],
    results: Sequence[Agent3Output],
) -> tuple[dict[str, int], dict[tuple[str, str], _AttributeAccumulator]]:
    seen_result_ids: set[str] = set()
    success_counts_by_business: dict[str, int] = defaultdict(int)
    grouped: dict[tuple[str, str], _AttributeAccumulator] = {}

    for result in results:
        if result.review_id in seen_result_ids:
            raise ValueError(f"Duplicate review_id in results: {result.review_id}")
        seen_result_ids.add(result.review_id)

        matched_review = reviews_by_id.get(result.review_id)
        if matched_review is None:
            raise ValueError(f"Missing ReviewInput for review_id: {result.review_id}")

        if result.status != RowStatus.Success:
            continue

        business_name = matched_review.business_name
        success_counts_by_business[business_name] += 1

        seen_in_review: set[str] = set()
        for attr in result.attributes:
            if attr.attribute_id in seen_in_review:
                continue
            seen_in_review.add(attr.attribute_id)

            key = (business_name, attr.attribute_id)
            acc = grouped.get(key)
            if acc is None:
                acc = _AttributeAccumulator(attribute=attr.attribute)
                grouped[key] = acc
            acc.add(attr.sentiment)

    return success_counts_by_business, grouped


def _build_attribute_importances(
    success_counts_by_business: Mapping[str, int],
    grouped: Mapping[tuple[str, str], _AttributeAccumulator],
) -> list[AttributeImportance]:
    # The ProManage PDF does not define an Attribute Importance formula; mention frequency
    # across successful reviews per business is deterministic, bounded in [0, 1], and
    # surfaces the attributes driving customer feedback most often.
    importances: list[AttributeImportance] = []
    for (business_name, attribute_id), acc in grouped.items():
        denominator = success_counts_by_business[business_name]
        importance = round(acc.mention_count / denominator, 4)
        importances.append(
            AttributeImportance(
                business_name=business_name,
                attribute_id=attribute_id,
                attribute=acc.attribute,
                mention_count=acc.mention_count,
                positive_count=acc.positive_count,
                negative_count=acc.negative_count,
                neutral_count=acc.neutral_count,
                mixed_count=acc.mixed_count,
                importance=importance,
            )
        )

    importances.sort(key=lambda item: (item.business_name, -item.importance, item.attribute_id))
    return importances


def compute_attribute_importance(
    reviews: Sequence[ReviewInput],
    results: Sequence[Agent3Output],
) -> list[AttributeImportance]:
    """Aggregate per-business attribute counts and importance across Success rows."""
    reviews_by_id = index_reviews_by_id(reviews)
    success_counts_by_business, grouped = _accumulate_attribute_mentions(reviews_by_id, results)
    return _build_attribute_importances(success_counts_by_business, grouped)


def find_recurring(
    importances: Sequence[AttributeImportance],
    *,
    min_mentions: int = 2,
) -> tuple[list[AttributeImportance], list[AttributeImportance]]:
    """Return `(recurring_positive, recurring_negative)` meeting `min_mentions`."""
    if min_mentions < 1:
        raise ValueError("min_mentions must be >= 1")

    recurring_positive = [
        item for item in importances if item.positive_count >= min_mentions
    ]
    recurring_negative = [
        item for item in importances if item.negative_count >= min_mentions
    ]
    return recurring_positive, recurring_negative
