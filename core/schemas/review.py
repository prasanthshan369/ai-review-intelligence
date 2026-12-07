from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class ReviewInput(BaseModel):
    """Normalized input payload for a single Google Business Profile review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    review_id: str = Field(..., min_length=1)
    brand_name: str = Field(..., min_length=1)
    business_name: str = Field(..., min_length=1)
    business_category: str = Field(..., min_length=1)
    review_text: str = Field(..., min_length=1)
    star_rating: int = Field(..., ge=1, le=5)
    business_description: str | None = None
    gbp_location_id: str | None = None
    reviewer_name: str | None = None
    review_date: date | None = None

