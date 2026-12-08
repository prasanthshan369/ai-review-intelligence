"""Mock GBP review source (Mock): GBP reviews.list shape -> ReviewInput."""

import asyncio
import json
from datetime import date
from pathlib import Path

import pytest

from core.gbp import (
    GBPReviewSourceError,
    MockGBPReviewSource,
    UnknownLocationError,
    gbp_review_to_input,
)

LOCATION = {
    "business_name": "ABC Cafe - Velachery",
    "brand_name": "ABC Cafe",
    "business_category": "Restaurant / Hotel",
}
SAMPLE = Path(__file__).resolve().parents[2] / "data" / "samples" / "mock_gbp_reviews.json"


def _review(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "reviewId": "GBP-1",
        "reviewer": {"displayName": "Kavya"},
        "starRating": "FIVE",
        "comment": "Lovely coffee",
        "createTime": "2026-12-06T10:15:00Z",
    }
    data.update(overrides)
    return data


def test_maps_gbp_fields_to_review_input() -> None:
    review = gbp_review_to_input(_review(), location_id="locations/v", location=LOCATION)
    assert review.review_id == "GBP-1"
    assert review.star_rating == 5
    assert review.gbp_location_id == "locations/v"
    assert review.reviewer_name == "Kavya"
    assert review.review_date == date(2026, 12, 6)
    assert review.brand_name == "ABC Cafe"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"starRating": "STAR_RATING_UNSPECIFIED"}, "starRating"),
        ({"comment": None}, "review_text"),
        ({"createTime": "yesterday"}, "createTime"),
        ({"reviewId": None}, "review_id"),
    ],
)
def test_invalid_reviews_raise(overrides: dict[str, object], message: str) -> None:
    with pytest.raises(GBPReviewSourceError, match=message):
        gbp_review_to_input(_review(**overrides), location_id="locations/v", location=LOCATION)


def test_sample_file_loads_and_fetches_in_order() -> None:
    source = MockGBPReviewSource.from_file(SAMPLE)
    assert source.location_ids == ["locations/abc-bank-tnagar", "locations/abc-cafe-velachery"]
    reviews = asyncio.run(
        source.fetch_reviews(["locations/abc-cafe-velachery", "locations/abc-bank-tnagar"])
    )
    assert [r.review_id for r in reviews] == ["GBP-V-001", "GBP-V-002", "GBP-V-003", "GBP-B-001"]
    assert reviews[2].review_text.startswith("சாப்பாடு")


def test_unknown_location_raises() -> None:
    source = MockGBPReviewSource({})
    with pytest.raises(UnknownLocationError):
        asyncio.run(source.fetch_reviews(["locations/nope"]))


@pytest.mark.parametrize("content", ["{bad", json.dumps([1]), json.dumps({"x": 1})])
def test_bad_files_raise(tmp_path: Path, content: str) -> None:
    path = tmp_path / "gbp.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(GBPReviewSourceError):
        MockGBPReviewSource.from_file(path)
    with pytest.raises(GBPReviewSourceError, match="cannot read"):
        MockGBPReviewSource.from_file(tmp_path / "missing.json")
