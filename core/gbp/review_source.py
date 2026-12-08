"""GBP review input channel (PDF Agent 4 FR1 "or GBP integration").

`ReviewSource` is the seam for a real Google Business Profile adapter. Only
`MockGBPReviewSource` exists today (Mock): it reads GBP-API-shaped reviews from a local JSON
file and makes no network call. `gbp_review_to_input` maps the GBP `reviews.list` shape
(reviewId, starRating "ONE".."FIVE", comment, reviewer.displayName, createTime) to
`ReviewInput`, so a real adapter can reuse it.
"""

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from core.schemas import ReviewInput

_STAR_RATINGS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}


class GBPReviewSourceError(Exception):
    """Raised when GBP review data is unreadable or does not match the expected shape."""


class UnknownLocationError(LookupError):
    """Raised when a requested GBP location is not available from the source."""


class ReviewSource(Protocol):
    """Fetches the reviews of GBP locations as validated `ReviewInput` rows."""

    async def fetch_reviews(self, location_ids: Sequence[str]) -> list[ReviewInput]: ...


def _review_date(create_time: object) -> str | None:
    if not isinstance(create_time, str) or not create_time.strip():
        return None
    try:
        return datetime.fromisoformat(create_time.replace("Z", "+00:00")).date().isoformat()
    except ValueError as exc:
        raise GBPReviewSourceError(f"Invalid createTime: {create_time!r}") from exc


def gbp_review_to_input(
    review: Mapping[str, Any], *, location_id: str, location: Mapping[str, Any]
) -> ReviewInput:
    """Map one GBP API review plus its location metadata to `ReviewInput`."""
    rating = _STAR_RATINGS.get(str(review.get("starRating", "")).upper())
    if rating is None:
        raise GBPReviewSourceError(f"Unsupported starRating: {review.get('starRating')!r}")
    reviewer = review.get("reviewer")
    reviewer_name = reviewer.get("displayName") if isinstance(reviewer, Mapping) else None
    try:
        return ReviewInput.model_validate(
            {
                "review_id": review.get("reviewId"),
                "gbp_location_id": location_id,
                "business_name": location.get("business_name"),
                "brand_name": location.get("brand_name"),
                "business_category": location.get("business_category"),
                "business_description": location.get("business_description"),
                # GBP returns rating-only reviews without a comment; there is nothing to
                # analyse or answer, so they fail validation here and are reported.
                "review_text": review.get("comment") or "",
                "star_rating": rating,
                "reviewer_name": reviewer_name,
                "review_date": _review_date(review.get("createTime")),
            }
        )
    except ValidationError as exc:
        fields = ", ".join(".".join(str(p) for p in err["loc"]) for err in exc.errors())
        raise GBPReviewSourceError(
            f"Review {review.get('reviewId')!r} at {location_id} is invalid: {fields}"
        ) from exc


class MockGBPReviewSource:
    """Mock GBP review source backed by a JSON fixture (no Google API call)."""

    def __init__(self, locations: Mapping[str, Mapping[str, Any]]) -> None:
        self._locations = dict(locations)

    @classmethod
    def from_file(cls, path: Path) -> "MockGBPReviewSource":
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise GBPReviewSourceError(f"{path}: cannot read mock GBP reviews: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise GBPReviewSourceError(f"{path}: invalid JSON: {exc}") from exc
        locations = payload.get("locations") if isinstance(payload, dict) else None
        if not isinstance(locations, dict):
            raise GBPReviewSourceError(f"{path}: expected an object with 'locations'")
        return cls(locations)

    @property
    def location_ids(self) -> list[str]:
        return sorted(self._locations)

    async def fetch_reviews(self, location_ids: Sequence[str]) -> list[ReviewInput]:
        reviews: list[ReviewInput] = []
        for location_id in location_ids:
            location = self._locations.get(location_id)
            if location is None:
                raise UnknownLocationError(f"Unknown GBP location: {location_id}")
            raw_reviews = location.get("reviews", [])
            if not isinstance(raw_reviews, list):
                raise GBPReviewSourceError(f"{location_id}: 'reviews' must be a list")
            reviews.extend(
                gbp_review_to_input(raw, location_id=location_id, location=location)
                for raw in raw_reviews
            )
        return reviews
