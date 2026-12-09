import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from api.db.job_repository import get_job_or_raise
from api.db.mappers import (
    analysis_to_record,
    attribute_sentiment_to_record,
    reconstruct_batch_response,
    record_to_agent3_output,
    record_to_review_input,
)
from api.db.models import (
    AttributeSentimentRecord,
    Brand,
    JobReview,
    Review,
    ReviewAnalysisRecord,
    Store,
)
from api.db.review_repository import upsert_reviews
from core.reviews import index_reviews_by_id
from core.schemas import (
    BatchAnalysisResponse,
    ReviewInput,
    RowStatus,
)


def _delete_existing_batch_records(session: Session, target_ids: Sequence[str]) -> None:
    session.execute(
        delete(AttributeSentimentRecord).where(AttributeSentimentRecord.review_id.in_(target_ids))
    )
    session.execute(
        delete(ReviewAnalysisRecord).where(ReviewAnalysisRecord.review_id.in_(target_ids))
    )
    session.flush()


def _insert_batch_records(
    session: Session,
    job_id: uuid.UUID,
    reviews_by_id: Mapping[str, ReviewInput],
    batch: BatchAnalysisResponse,
) -> None:
    importance_lookup: dict[tuple[str, str], float] = {
        (item.business_name, item.attribute_id): item.importance
        for item in batch.attribute_importance
    }

    for result in batch.results:
        matched_review = reviews_by_id[result.review_id]
        session.add(analysis_to_record(result, job_id=job_id))
        if result.status != RowStatus.Success:
            continue
        for attr in result.attributes:
            importance = importance_lookup.get(
                (matched_review.business_name, attr.attribute_id),
                0.0,
            )
            session.add(
                attribute_sentiment_to_record(
                    attr,
                    review_id=result.review_id,
                    importance=importance,
                )
            )


def _load_attributes_by_review(
    session: Session,
    review_ids: Sequence[str],
) -> dict[str, list[AttributeSentimentRecord]]:
    attr_records = list(
        session.scalars(
            select(AttributeSentimentRecord)
            .where(AttributeSentimentRecord.review_id.in_(review_ids))
            .order_by(AttributeSentimentRecord.id)
        )
    )
    attrs_by_review: dict[str, list[AttributeSentimentRecord]] = defaultdict(list)
    for attr_rec in attr_records:
        attrs_by_review[attr_rec.review_id].append(attr_rec)
    return attrs_by_review


def record_job_reviews(
    session: Session,
    job_id: uuid.UUID,
    review_dispositions: Mapping[str, str],
) -> None:
    """Persist `(job_id, review_id, disposition)` associations without overwriting other jobs."""
    if not review_dispositions:
        return
    existing = {
        rec.review_id: rec
        for rec in session.scalars(
            select(JobReview).where(
                JobReview.job_id == job_id,
                JobReview.review_id.in_(list(review_dispositions.keys())),
            )
        )
    }
    for review_id, disposition in review_dispositions.items():
        rec = existing.get(review_id)
        if rec is None:
            session.add(JobReview(job_id=job_id, review_id=review_id, disposition=disposition))
        else:
            rec.disposition = disposition
    session.flush()


def load_job_dispositions(session: Session, job_id: uuid.UUID) -> dict[str, str]:
    """Return `{review_id: disposition}` for a job from `job_reviews`."""
    rows = session.execute(
        select(JobReview.review_id, JobReview.disposition).where(JobReview.job_id == job_id)
    ).all()
    return {review_id: disposition for review_id, disposition in rows}


def save_agent3_results(
    session: Session,
    job_id: uuid.UUID,
    reviews: Sequence[ReviewInput],
    batch: BatchAnalysisResponse,
) -> None:
    """Replace existing Agent 3 analysis and attribute rows atomically for a batch."""
    get_job_or_raise(session, job_id)
    reviews_by_id = index_reviews_by_id(reviews)

    for result in batch.results:
        if result.review_id not in reviews_by_id:
            raise ValueError(f"Missing ReviewInput for review_id: {result.review_id}")

    upsert_reviews(session, reviews)

    if not batch.results:
        return

    target_ids = [result.review_id for result in batch.results]
    _delete_existing_batch_records(session, target_ids)
    _insert_batch_records(session, job_id, reviews_by_id, batch)

    # Record job_reviews for any rows not already recorded (e.g. direct/legacy callers).
    existing_dispositions = load_job_dispositions(session, job_id)
    missing_dispositions: dict[str, str] = {}
    for result in batch.results:
        if result.review_id not in existing_dispositions:
            missing_dispositions[result.review_id] = (
                "new" if result.status == RowStatus.Success else "failed"
            )
        elif result.status != RowStatus.Success:
            missing_dispositions[result.review_id] = "failed"
    record_job_reviews(session, job_id, missing_dispositions)
    session.flush()


def load_batch_for_export(
    session: Session,
    job_id: uuid.UUID,
    *,
    recurring_min_mentions: int = 2,
) -> tuple[list[ReviewInput], BatchAnalysisResponse]:
    """Load persisted reviews and reconstruct `BatchAnalysisResponse` for a job."""
    get_job_or_raise(session, job_id)

    rows = session.execute(
        select(ReviewAnalysisRecord, Review, Store, Brand)
        .join(JobReview, JobReview.review_id == ReviewAnalysisRecord.review_id)
        .join(Review, ReviewAnalysisRecord.review_id == Review.review_id)
        .join(Store, Review.store_id == Store.id)
        .join(Brand, Store.brand_id == Brand.id)
        .where(JobReview.job_id == job_id)
        .order_by(ReviewAnalysisRecord.processed_at, ReviewAnalysisRecord.review_id)
    ).all()

    if not rows:
        # Fallback for legacy jobs created before job_reviews existed.
        rows = session.execute(
            select(ReviewAnalysisRecord, Review, Store, Brand)
            .join(Review, ReviewAnalysisRecord.review_id == Review.review_id)
            .join(Store, Review.store_id == Store.id)
            .join(Brand, Store.brand_id == Brand.id)
            .where(ReviewAnalysisRecord.job_id == job_id)
            .order_by(ReviewAnalysisRecord.processed_at, ReviewAnalysisRecord.review_id)
        ).all()

    if not rows:
        return [], reconstruct_batch_response(
            [],
            [],
            recurring_min_mentions=recurring_min_mentions,
        )

    review_ids = [analysis_rec.review_id for analysis_rec, _, _, _ in rows]
    attrs_by_review = _load_attributes_by_review(session, review_ids)

    reviews: list[ReviewInput] = []
    outputs = []
    for analysis_rec, review_rec, store_rec, brand_rec in rows:
        reviews.append(
            record_to_review_input(
                review_rec,
                brand_name=brand_rec.name,
                business_name=store_rec.business_name,
                business_category=store_rec.business_category,
                gbp_location_id=store_rec.gbp_location_id,
            )
        )
        outputs.append(
            record_to_agent3_output(
                analysis_rec,
                attrs_by_review.get(analysis_rec.review_id, ()),
            )
        )

    batch = reconstruct_batch_response(
        reviews,
        outputs,
        recurring_min_mentions=recurring_min_mentions,
    )
    return reviews, batch
