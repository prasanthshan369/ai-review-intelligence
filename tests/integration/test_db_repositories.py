import os
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import OperationalError

from api.db import (
    AttributeSentimentRecord,
    Brand,
    BrandAttribute,
    JobStatus,
    Review,
    ReviewAnalysisRecord,
    Store,
    add_brand_attribute,
    create_job,
    finish_job,
    get_engine,
    get_session,
    load_batch_for_export,
    load_catalog,
    mark_job_running,
    save_agent3_results,
    upsert_reviews,
)
from core.aggregation import compute_attribute_importance, find_recurring
from core.attributes import AttributeCatalogError
from core.schemas import (
    Agent3Output,
    AttributeDefinition,
    AttributeSentiment,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

pytestmark = pytest.mark.db

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.fixture(scope="session")
def test_db_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured for DB integration tests")

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
    except OperationalError as exc:
        engine.dispose()
        pytest.skip(f"PostgreSQL unavailable for DB tests: {type(exc).__name__}")
    engine.dispose()

    cfg = _alembic_config(url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    try:
        yield url
    finally:
        get_engine.cache_clear()
        command.downgrade(cfg, "base")


@pytest.fixture()
def clean_db(test_db_url: str) -> str:
    with get_session(test_db_url) as session:
        session.execute(AttributeSentimentRecord.__table__.delete())
        session.execute(ReviewAnalysisRecord.__table__.delete())
        session.execute(Review.__table__.delete())
        session.execute(BrandAttribute.__table__.delete())
        session.execute(Store.__table__.delete())
        session.execute(Brand.__table__.delete())
    return test_db_url


def _make_review(
    review_id: str,
    *,
    brand_name: str = "Spice Garden",
    business_name: str = "Spice Garden T Nagar",
    review_text: str = "Staff were polite, prices were high.",
    star_rating: int = 3,
) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name=brand_name,
        business_name=business_name,
        business_category="Restaurant / Hotel",
        review_text=review_text,
        star_rating=star_rating,
        gbp_location_id="loc_1",
        reviewer_name="Ananya",
        review_date=date(2026, 12, 1),
        business_description="South Indian restaurant",
    )


def _make_batch(
    reviews: list[ReviewInput],
    *,
    failed_ids: set[str] | None = None,
) -> BatchAnalysisResponse:
    failed_ids = failed_ids or set()
    dt = datetime(2026, 12, 7, 17, 15, tzinfo=UTC)
    results: list[Agent3Output] = []
    for review in reviews:
        if review.review_id in failed_ids:
            results.append(
                Agent3Output(
                    review_id=review.review_id,
                    status=RowStatus.Failed,
                    analysis=None,
                    attributes=[],
                    processing_date=dt,
                    error="LLMServerError: 503 unavailable",
                )
            )
            continue
        results.append(
            Agent3Output(
                review_id=review.review_id,
                status=RowStatus.Success,
                analysis=ReviewAnalysis(
                    overall_sentiment=Sentiment.Mixed,
                    overall_confidence=0.9,
                    customer_experience="Polite staff, high prices.",
                    key_topics=["staff", "pricing"],
                    positive_aspects=["polite staff"],
                    negative_aspects=["high prices"],
                    complaint_categories=["Pricing"],
                    customer_intent="Lower prices.",
                    ai_analysis="Mixed review.",
                ),
                attributes=[
                    AttributeSentiment(
                        attribute_id="staff_behaviour",
                        attribute="Staff Behaviour",
                        parent_attribute=None,
                        attribute_category="Restaurant / Hotel",
                        sentiment=Sentiment.Positive,
                        confidence=0.95,
                        customer_feedback="Polite staff.",
                        evidence="Staff were polite",
                    ),
                    AttributeSentiment(
                        attribute_id="pricing",
                        attribute="Pricing",
                        parent_attribute=None,
                        attribute_category="Restaurant / Hotel",
                        sentiment=Sentiment.Negative,
                        confidence=0.88,
                        customer_feedback="High prices.",
                        evidence="prices were high",
                        recommended_improvement_area="Review pricing tiers",
                    ),
                ],
                evidence_issues=[],
                recommended_improvement_areas=["Review pricing tiers"],
                processing_date=dt,
            )
        )

    importances = compute_attribute_importance(reviews, results)
    rec_pos, rec_neg = find_recurring(importances, min_mentions=2)
    succeeded = sum(1 for r in results if r.status == RowStatus.Success)
    return BatchAnalysisResponse(
        results=results,
        attribute_importance=importances,
        recurring_positive=rec_pos,
        recurring_negative=rec_neg,
        total=len(results),
        succeeded=succeeded,
        failed=len(results) - succeeded,
    )


def test_upsert_brand_store_review_idempotent(clean_db: str) -> None:
    r1 = _make_review("R1", review_text="Original review.")
    r1_updated = _make_review("R1", review_text="Updated review text.", star_rating=5)

    with get_session(clean_db) as session:
        upsert_reviews(session, [r1])

    with get_session(clean_db) as session:
        upsert_reviews(session, [r1_updated])

    with get_session(clean_db) as session:
        brands = list(session.scalars(select(Brand)))
        stores = list(session.scalars(select(Store)))
        reviews = list(session.scalars(select(Review)))
        assert len(brands) == 1
        assert len(stores) == 1
        assert len(reviews) == 1
        assert reviews[0].review_text == "Updated review text."
        assert reviews[0].star_rating == 5


def test_save_and_reload_batch_with_failed_row_and_rerun_replacement(clean_db: str) -> None:
    reviews = [_make_review("R1"), _make_review("R2"), _make_review("R3")]
    batch1 = _make_batch(reviews, failed_ids={"R3"})

    with get_session(clean_db) as session:
        job = create_job(session, job_type="agent3", input_filename="sample.xlsx", total=3)
        mark_job_running(session, job.id)
        save_agent3_results(session, job.id, reviews, batch1)
        finish_job(session, job.id, batch1)
        job_id = job.id

    with get_session(clean_db) as session:
        loaded_reviews, loaded_batch = load_batch_for_export(
            session,
            job_id,
            recurring_min_mentions=2,
        )
        assert loaded_reviews == reviews
        assert loaded_batch == batch1
        assert loaded_batch.results[2].status == RowStatus.Failed
        assert loaded_batch.results[2].attributes == []
        job_rec = session.get(type(job), job_id)
        assert job_rec is not None
        assert job_rec.status == JobStatus.completed.value

    # Re-run same review_ids under a second job replaces prior analysis & attribute rows.
    batch2 = _make_batch([reviews[0]], failed_ids=set())
    batch2.results[0].attributes = [batch2.results[0].attributes[0]]
    batch2.attribute_importance = compute_attribute_importance([reviews[0]], batch2.results)
    batch2.recurring_positive, batch2.recurring_negative = find_recurring(
        batch2.attribute_importance,
        min_mentions=2,
    )

    with get_session(clean_db) as session:
        job2 = create_job(session, job_type="agent3", input_filename="rerun.xlsx", total=1)
        save_agent3_results(session, job2.id, [reviews[0]], batch2)
        finish_job(session, job2.id, batch2)
        job2_id = job2.id

    with get_session(clean_db) as session:
        r1_attrs = list(
            session.scalars(
                select(AttributeSentimentRecord).where(AttributeSentimentRecord.review_id == "R1")
            )
        )
        assert len(r1_attrs) == 1
        assert r1_attrs[0].attribute_id == "staff_behaviour"
        _, reloaded2 = load_batch_for_export(session, job2_id, recurring_min_mentions=2)
        assert reloaded2 == batch2


def test_rollback_preserves_existing_data_when_error_raised_mid_save(clean_db: str) -> None:
    reviews = [_make_review("R1")]
    batch1 = _make_batch(reviews)

    with get_session(clean_db) as session:
        job1 = create_job(session, job_type="agent3", input_filename="first.xlsx", total=1)
        save_agent3_results(session, job1.id, reviews, batch1)
        finish_job(session, job1.id, batch1)
        job1_id = job1.id

    with pytest.raises(RuntimeError, match="mid-save failure"):
        with get_session(clean_db) as session:
            job2 = create_job(session, job_type="agent3", input_filename="bad.xlsx", total=1)
            save_agent3_results(session, job2.id, reviews, batch1)
            raise RuntimeError("mid-save failure")

    with get_session(clean_db) as session:
        _, reloaded = load_batch_for_export(session, job1_id, recurring_min_mentions=2)
        assert reloaded == batch1


def test_custom_brand_attribute_persisted_and_scoped_by_brand(clean_db: str) -> None:
    custom = AttributeDefinition(
        attribute_id="valet_parking",
        name="Valet Parking",
        category="Restaurant / Hotel",
        parent_id="ambience",
    )
    bad_parent = AttributeDefinition(
        attribute_id="broken",
        name="Broken",
        category="Restaurant / Hotel",
        parent_id="nonexistent_parent",
    )

    with get_session(clean_db) as session:
        add_brand_attribute(session, "Brand A", custom)
        with pytest.raises(AttributeCatalogError):
            add_brand_attribute(session, "Brand A", bad_parent)

    with get_session(clean_db) as session:
        catalog = load_catalog(session)

    brand_a_ids = {a.attribute_id for a in catalog.get_attributes("Restaurant / Hotel", "Brand A")}
    brand_b_ids = {a.attribute_id for a in catalog.get_attributes("Restaurant / Hotel", "Brand B")}
    assert "valet_parking" in brand_a_ids
    assert "valet_parking" not in brand_b_ids


def test_alembic_downgrade_and_upgrade_clean(test_db_url: str) -> None:
    cfg = _alembic_config(test_db_url)
    command.downgrade(cfg, "base")

    engine = create_engine(test_db_url)
    try:
        assert "reviews" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    engine = create_engine(test_db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "brands",
            "stores",
            "brand_attributes",
            "jobs",
            "reviews",
            "review_analyses",
            "attribute_sentiments",
        }.issubset(tables)
    finally:
        engine.dispose()

