import hashlib
import json
from datetime import date

from core.schemas.review import ReviewInput


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.split())


def compute_location_key(
    gbp_location_id: str | None,
    brand_name: str,
    business_name: str,
) -> str:
    """Return a stable, business-scoped location key.

    Prefers normalized `GBP Location ID` when present; otherwise falls back to
    `brand_name::business_name` so different businesses never share identities.
    """
    if gbp_location_id and gbp_location_id.strip():
        return f"gbp:{gbp_location_id.strip().casefold()}"
    brand = _normalize_text(brand_name).casefold()
    business = _normalize_text(business_name).casefold()
    return f"biz:{brand}::{business}"


def compute_content_hash_fields(
    *,
    business_name: str,
    brand_name: str,
    business_category: str,
    review_text: str,
    star_rating: int,
    reviewer_name: str | None,
    review_date: date | None,
    business_description: str | None,
) -> str:
    """Compute a SHA-256 hex digest of normalized review content fields."""
    payload = {
        "brand_name": _normalize_text(brand_name),
        "business_name": _normalize_text(business_name),
        "business_category": _normalize_text(business_category),
        "review_text": _normalize_text(review_text),
        "star_rating": star_rating,
        "reviewer_name": _normalize_text(reviewer_name),
        "review_date": review_date.isoformat() if review_date else "",
        "business_description": _normalize_text(business_description),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_content_hash(review: ReviewInput) -> str:
    """Compute the normalized content SHA-256 hash for a `ReviewInput`."""
    return compute_content_hash_fields(
        business_name=review.business_name,
        brand_name=review.brand_name,
        business_category=review.business_category,
        review_text=review.review_text,
        star_rating=review.star_rating,
        reviewer_name=review.reviewer_name,
        review_date=review.review_date,
        business_description=review.business_description,
    )


def compute_content_fingerprint(
    *,
    location_key: str,
    review_text: str,
    star_rating: int,
    reviewer_name: str | None,
    review_date: date | None,
) -> str:
    """Deterministic business-scoped fingerprint for reviews without a `Review ID`."""
    payload = {
        "location_key": location_key,
        "review_text": _normalize_text(review_text),
        "star_rating": star_rating,
        "reviewer_name": _normalize_text(reviewer_name),
        "review_date": review_date.isoformat() if review_date else "",
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def fingerprint_review_id(fingerprint: str) -> str:
    """Format a deterministic `review_id` for ID-less reviews."""
    return f"fp-{fingerprint[:16]}"


def scoped_review_id(location_key: str, external_review_id: str) -> str:
    """Scope an external `Review ID` to a `location_key` when a cross-business collision occurs."""
    suffix = hashlib.sha256(location_key.encode("utf-8")).hexdigest()[:8]
    return f"{external_review_id}@{suffix}"

