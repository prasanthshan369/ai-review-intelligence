from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db.models import Brand, Review, Store
from core.reviews import index_reviews_by_id
from core.schemas import ReviewInput


def get_or_create_brand(
    session: Session,
    brand_name: str,
    cache: dict[str, Brand],
) -> Brand:
    """Return an existing `Brand` by stripped name or insert and flush a new row."""
    clean_name = brand_name.strip()
    if not clean_name:
        raise ValueError("brand_name must be a non-empty string")
    cached = cache.get(clean_name)
    if cached is not None:
        return cached

    existing = session.scalar(select(Brand).where(Brand.name == clean_name))
    if existing is not None:
        cache[clean_name] = existing
        return existing

    brand = Brand(name=clean_name)
    session.add(brand)
    session.flush()
    cache[clean_name] = brand
    return brand


def _get_or_create_store(
    session: Session,
    brand: Brand,
    review: ReviewInput,
    cache: dict[tuple[int, str], Store],
) -> Store:
    key = (brand.id, review.business_name)
    cached = cache.get(key)
    if cached is not None:
        return cached

    existing = session.scalar(
        select(Store).where(
            Store.brand_id == brand.id,
            Store.business_name == review.business_name,
        )
    )
    if existing is not None:
        existing.business_category = review.business_category
        if review.gbp_location_id is not None:
            existing.gbp_location_id = review.gbp_location_id
        cache[key] = existing
        return existing

    store = Store(
        brand_id=brand.id,
        business_name=review.business_name,
        business_category=review.business_category,
        gbp_location_id=review.gbp_location_id,
    )
    session.add(store)
    session.flush()
    cache[key] = store
    return store


def upsert_reviews(session: Session, reviews: Sequence[ReviewInput]) -> list[Review]:
    """Create missing brands/stores and insert or update normalized review rows."""
    if not reviews:
        return []

    index_reviews_by_id(reviews, context="upsert batch")

    brand_cache: dict[str, Brand] = {}
    store_cache: dict[tuple[int, str], Store] = {}
    existing_reviews = {
        rec.review_id: rec
        for rec in session.scalars(
            select(Review).where(Review.review_id.in_([r.review_id for r in reviews]))
        )
    }

    persisted: list[Review] = []
    for review in reviews:
        brand = get_or_create_brand(session, review.brand_name, brand_cache)
        store = _get_or_create_store(session, brand, review, store_cache)
        record = existing_reviews.get(review.review_id)
        if record is None:
            record = Review(
                review_id=review.review_id,
                store_id=store.id,
                review_text=review.review_text,
                star_rating=review.star_rating,
                reviewer_name=review.reviewer_name,
                review_date=review.review_date,
                business_description=review.business_description,
            )
            session.add(record)
        else:
            record.store_id = store.id
            record.review_text = review.review_text
            record.star_rating = review.star_rating
            record.reviewer_name = review.reviewer_name
            record.review_date = review.review_date
            record.business_description = review.business_description
        persisted.append(record)

    session.flush()
    return persisted

