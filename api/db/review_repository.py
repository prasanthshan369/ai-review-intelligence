from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import or_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.db.models import Brand, Review, ReviewAnalysisRecord, Store
from core.reviews import (
    compute_content_fingerprint,
    compute_content_hash,
    compute_location_key,
    fingerprint_review_id,
    index_reviews_by_id,
    scoped_review_id,
)
from core.schemas import ReviewInput, RowStatus


@dataclass(frozen=True)
class ReviewClassification:
    """Result of classifying an incoming batch against persisted reviews & analyses."""

    normalized_reviews: list[ReviewInput]
    new_reviews: list[ReviewInput]
    updated_reviews: list[ReviewInput]
    reused_reviews: list[ReviewInput]

    @property
    def reviews_to_process(self) -> list[ReviewInput]:
        return [*self.new_reviews, *self.updated_reviews]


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

    try:
        with session.begin_nested():
            brand = Brand(name=clean_name)
            session.add(brand)
            session.flush()
    except IntegrityError:
        existing_brand = session.scalar(select(Brand).where(Brand.name == clean_name))
        if existing_brand is None:
            raise
        brand = existing_brand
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

    try:
        with session.begin_nested():
            store = Store(
                brand_id=brand.id,
                business_name=review.business_name,
                business_category=review.business_category,
                gbp_location_id=review.gbp_location_id,
            )
            session.add(store)
            session.flush()
    except IntegrityError:
        existing_store = session.scalar(
            select(Store).where(
                Store.brand_id == brand.id,
                Store.business_name == review.business_name,
            )
        )
        if existing_store is None:
            raise
        store = existing_store
    cache[key] = store
    return store


def _resolve_identity(review: ReviewInput) -> tuple[str, str | None, str, str | None]:
    location_key = compute_location_key(
        review.gbp_location_id, review.brand_name, review.business_name
    )
    content_hash = compute_content_hash(review)
    fp = compute_content_fingerprint(
        location_key=location_key,
        review_text=review.review_text,
        star_rating=review.star_rating,
        reviewer_name=review.reviewer_name,
        review_date=review.review_date,
    )
    if review.review_id == fingerprint_review_id(fp):
        return location_key, None, content_hash, fp
    return location_key, review.review_id, content_hash, None


def _load_existing_index(
    session: Session,
    reviews: Sequence[ReviewInput],
) -> tuple[dict[tuple[str, str], Review], dict[str, Review], dict[str, Review]]:
    if not reviews:
        return {}, {}, {}

    location_ext_keys: list[tuple[str, str]] = []
    fingerprints: list[str] = []
    raw_ids: list[str] = []

    for review in reviews:
        location_key, ext_id, _, fp = _resolve_identity(review)
        raw_ids.append(review.review_id)
        if ext_id is not None:
            location_ext_keys.append((location_key, ext_id))
            raw_ids.append(scoped_review_id(location_key, ext_id))
        if fp is not None:
            fingerprints.append(fp)

    clauses = [Review.review_id.in_(raw_ids)]
    if location_ext_keys:
        clauses.append(
            tuple_(Review.location_key, Review.external_review_id).in_(location_ext_keys)
        )
    if fingerprints:
        clauses.append(Review.content_fingerprint.in_(fingerprints))

    found = list(session.scalars(select(Review).where(or_(*clauses))))
    by_loc_ext: dict[tuple[str, str], Review] = {}
    by_fp: dict[str, Review] = {}
    by_id: dict[str, Review] = {}
    for rec in found:
        by_id[rec.review_id] = rec
        if rec.external_review_id is not None:
            by_loc_ext[(rec.location_key, rec.external_review_id)] = rec
        if rec.content_fingerprint is not None:
            by_fp[rec.content_fingerprint] = rec
    return by_loc_ext, by_fp, by_id


def _match_existing(
    review: ReviewInput,
    by_loc_ext: dict[tuple[str, str], Review],
    by_fp: dict[str, Review],
    by_id: dict[str, Review],
) -> tuple[Review | None, str]:
    """Find matching persisted Review and resolve collision-safe `review_id`."""
    location_key, ext_id, _, fp = _resolve_identity(review)
    if fp is not None:
        existing = by_fp.get(fp) or by_id.get(review.review_id)
        return existing, existing.review_id if existing is not None else review.review_id

    assert ext_id is not None
    existing = by_loc_ext.get((location_key, ext_id))
    if existing is not None:
        return existing, existing.review_id

    # If the external Review ID already belongs to a different business/location,
    # scope this business's internal review_id so they never collide.
    collision = by_id.get(review.review_id)
    if collision is not None and collision.location_key != location_key:
        scoped_id = scoped_review_id(location_key, ext_id)
        return by_id.get(scoped_id), scoped_id

    return collision, review.review_id


def classify_reviews_for_upload(
    session: Session,
    reviews: Sequence[ReviewInput],
) -> ReviewClassification:
    """Classify reviews as new, updated (changed/failed), or reused (unchanged Success)."""
    if not reviews:
        return ReviewClassification([], [], [], [])

    by_loc_ext, by_fp, by_id = _load_existing_index(session, reviews)
    matched_ids = [rec.review_id for rec in by_id.values()]
    analyses_by_id: dict[str, ReviewAnalysisRecord] = {}
    if matched_ids:
        analyses_by_id = {
            rec.review_id: rec
            for rec in session.scalars(
                select(ReviewAnalysisRecord).where(ReviewAnalysisRecord.review_id.in_(matched_ids))
            )
        }

    normalized_reviews: list[ReviewInput] = []
    new_reviews: list[ReviewInput] = []
    updated_reviews: list[ReviewInput] = []
    reused_reviews: list[ReviewInput] = []

    for review in reviews:
        existing, resolved_id = _match_existing(review, by_loc_ext, by_fp, by_id)
        normalized = (
            review
            if resolved_id == review.review_id
            else review.model_copy(update={"review_id": resolved_id})
        )
        normalized_reviews.append(normalized)

        if existing is None:
            new_reviews.append(normalized)
            continue

        _, _, content_hash, _ = _resolve_identity(review)
        analysis = analyses_by_id.get(existing.review_id)
        is_unchanged = (
            existing.content_hash == content_hash
            and analysis is not None
            and analysis.status == RowStatus.Success.value
        )
        if is_unchanged:
            reused_reviews.append(normalized)
        else:
            updated_reviews.append(normalized)

    return ReviewClassification(
        normalized_reviews=normalized_reviews,
        new_reviews=new_reviews,
        updated_reviews=updated_reviews,
        reused_reviews=reused_reviews,
    )


def _apply_review_fields(
    record: Review,
    *,
    store_id: int,
    review: ReviewInput,
    location_key: str,
    ext_id: str | None,
    content_hash: str,
    fp: str | None,
) -> None:
    record.store_id = store_id
    record.external_review_id = ext_id
    record.location_key = location_key
    record.content_hash = content_hash
    record.content_fingerprint = fp
    record.review_text = review.review_text
    record.star_rating = review.star_rating
    record.reviewer_name = review.reviewer_name
    record.review_date = review.review_date
    record.business_description = review.business_description


def upsert_reviews(session: Session, reviews: Sequence[ReviewInput]) -> list[Review]:
    """Create missing brands/stores and concurrency-safely insert or update reviews."""
    if not reviews:
        return []

    index_reviews_by_id(reviews, context="upsert batch")

    brand_cache: dict[str, Brand] = {}
    store_cache: dict[tuple[int, str], Store] = {}
    by_loc_ext, by_fp, by_id = _load_existing_index(session, reviews)

    persisted: list[Review] = []
    for review in reviews:
        brand = get_or_create_brand(session, review.brand_name, brand_cache)
        store = _get_or_create_store(session, brand, review, store_cache)
        location_key, ext_id, content_hash, fp = _resolve_identity(review)
        record, resolved_id = _match_existing(review, by_loc_ext, by_fp, by_id)

        if record is not None:
            _apply_review_fields(
                record,
                store_id=store.id,
                review=review,
                location_key=location_key,
                ext_id=ext_id,
                content_hash=content_hash,
                fp=fp,
            )
            persisted.append(record)
            continue

        new_record = Review(
            review_id=resolved_id,
            store_id=store.id,
            external_review_id=ext_id,
            location_key=location_key,
            content_hash=content_hash,
            content_fingerprint=fp,
            review_text=review.review_text,
            star_rating=review.star_rating,
            reviewer_name=review.reviewer_name,
            review_date=review.review_date,
            business_description=review.business_description,
        )
        try:
            with session.begin_nested():
                session.add(new_record)
                session.flush()
            record = new_record
        except IntegrityError:
            # Concurrent transaction inserted the same review first; load and update it.
            by_loc_ext, by_fp, by_id = _load_existing_index(session, [review])
            record, _ = _match_existing(review, by_loc_ext, by_fp, by_id)
            if record is None:
                raise
            _apply_review_fields(
                record,
                store_id=store.id,
                review=review,
                location_key=location_key,
                ext_id=ext_id,
                content_hash=content_hash,
                fp=fp,
            )
        persisted.append(record)

    session.flush()
    return persisted
