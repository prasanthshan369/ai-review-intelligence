from collections.abc import Sequence

from core.schemas.review import ReviewInput


def index_reviews_by_id(
    reviews: Sequence[ReviewInput],
    *,
    context: str = "reviews",
) -> dict[str, ReviewInput]:
    """Build a `{review_id: ReviewInput}` lookup map, rejecting duplicate IDs."""
    reviews_by_id: dict[str, ReviewInput] = {}
    for review in reviews:
        if review.review_id in reviews_by_id:
            raise ValueError(f"Duplicate review_id in {context}: {review.review_id}")
        reviews_by_id[review.review_id] = review
    return reviews_by_id
