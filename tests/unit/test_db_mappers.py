import uuid
from datetime import UTC, date, datetime

import pytest

from api.db.mappers import (
    analysis_to_record,
    attribute_sentiment_to_record,
    brand_attribute_to_definition,
    reconstruct_batch_response,
    record_to_agent3_output,
    record_to_attribute_sentiment,
    record_to_review_input,
)
from api.db.models import (
    AttributeSentimentRecord,
    BrandAttribute,
    Review,
    ReviewAnalysisRecord,
)
from core.schemas import (
    Agent3Output,
    AttributeDefinition,
    AttributeSentiment,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)


def test_brand_attribute_and_review_record_round_trip() -> None:
    attr_rec = BrandAttribute(
        id=1,
        brand_id=10,
        attribute_id="valet_parking",
        name="Valet Parking",
        category="Restaurant / Hotel",
        parent_id="ambience",
    )
    defn = brand_attribute_to_definition(attr_rec)
    assert defn == AttributeDefinition(
        attribute_id="valet_parking",
        name="Valet Parking",
        category="Restaurant / Hotel",
        parent_id="ambience",
    )

    review_rec = Review(
        review_id="R101",
        store_id=20,
        review_text="Polite staff, dirty waiting room.",
        star_rating=3,
        reviewer_name="Ananya",
        review_date=date(2026, 12, 1),
        business_description="Outpatient clinic",
    )
    review_input = record_to_review_input(
        review_rec,
        brand_name="CarePlus",
        business_name="CarePlus Adyar",
        business_category="Hospital / Healthcare",
        gbp_location_id="loc_adyar_01",
    )
    assert review_input == ReviewInput(
        review_id="R101",
        brand_name="CarePlus",
        business_name="CarePlus Adyar",
        business_category="Hospital / Healthcare",
        review_text="Polite staff, dirty waiting room.",
        star_rating=3,
        business_description="Outpatient clinic",
        gbp_location_id="loc_adyar_01",
        reviewer_name="Ananya",
        review_date=date(2026, 12, 1),
    )


def test_success_and_failed_agent3_output_round_trip_and_batch_reconstruction() -> None:
    job_id = uuid.uuid4()
    processed = datetime(2026, 12, 7, 17, 0, tzinfo=UTC)

    r1 = ReviewInput(
        review_id="R1",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Friendly staff, pricey menu.",
        star_rating=3,
    )
    r2 = ReviewInput(
        review_id="R2",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Great food, high bill.",
        star_rating=4,
    )
    r3 = ReviewInput(
        review_id="R3",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Timed out review.",
        star_rating=2,
    )

    attr_pos = AttributeSentiment(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        parent_attribute=None,
        attribute_category="Restaurant / Hotel",
        sentiment=Sentiment.Positive,
        confidence=0.95,
        customer_feedback="Polite staff.",
        evidence="Friendly staff",
    )
    attr_neg = AttributeSentiment(
        attribute_id="pricing",
        attribute="Pricing",
        parent_attribute=None,
        attribute_category="Restaurant / Hotel",
        sentiment=Sentiment.Negative,
        confidence=0.88,
        customer_feedback="Pricey menu.",
        evidence="pricey menu",
        recommended_improvement_area="Review combo pricing",
    )
    out1 = Agent3Output(
        review_id="R1",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Mixed,
            overall_confidence=0.9,
            customer_experience="Friendly staff, pricey menu.",
            key_topics=["staff", "pricing"],
            positive_aspects=["friendly staff"],
            negative_aspects=["pricey menu"],
            complaint_categories=["Pricing"],
            customer_intent="Wants fairer prices.",
            ai_analysis="Mixed review.",
        ),
        attributes=[attr_pos, attr_neg],
        evidence_issues=["ambience: Invalid (not found in review)"],
        recommended_improvement_areas=["Review combo pricing"],
        processing_date=processed,
    )
    out2 = Agent3Output(
        review_id="R2",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Mixed,
            overall_confidence=0.85,
            customer_experience="Great food, high bill.",
            key_topics=["food", "pricing"],
            positive_aspects=["great food"],
            negative_aspects=["high bill"],
            complaint_categories=["Pricing"],
            customer_intent="Lower prices.",
            ai_analysis="Mixed review.",
        ),
        attributes=[
            attr_neg.model_copy(update={"evidence": "high bill"}),
        ],
        recommended_improvement_areas=["Review combo pricing"],
        processing_date=processed,
    )
    out3 = Agent3Output(
        review_id="R3",
        status=RowStatus.Failed,
        analysis=None,
        attributes=[],
        processing_date=processed,
        error="LLMServerError: 503 unavailable",
    )

    rec1 = analysis_to_record(out1, job_id=job_id)
    attr_rec_pos = attribute_sentiment_to_record(attr_pos, review_id="R1", importance=0.5)
    attr_rec_neg = attribute_sentiment_to_record(attr_neg, review_id="R1", importance=1.0)
    assert attr_rec_neg.importance == 1.0
    assert record_to_attribute_sentiment(attr_rec_pos) == attr_pos

    rebuilt1 = record_to_agent3_output(rec1, [attr_rec_pos, attr_rec_neg])
    assert rebuilt1 == out1

    rec3 = analysis_to_record(out3, job_id=job_id)
    rebuilt3 = record_to_agent3_output(rec3, [])
    assert rebuilt3 == out3

    batch = reconstruct_batch_response(
        [r1, r2, r3],
        [out1, out2, out3],
        recurring_min_mentions=2,
    )
    assert batch.total == 3
    assert batch.succeeded == 2
    assert batch.failed == 1
    assert [item.attribute_id for item in batch.recurring_negative] == ["pricing"]
    assert batch.recurring_negative[0].importance == 1.0


def test_corrupt_success_record_without_sentiment_raises() -> None:
    bad_rec = ReviewAnalysisRecord(
        review_id="R_BAD",
        job_id=None,
        status=RowStatus.Success.value,
        overall_sentiment=None,
        overall_confidence=None,
        processed_at=datetime(2026, 12, 7, 17, 0, tzinfo=UTC),
    )
    with pytest.raises(ValueError, match="missing sentiment fields"):
        record_to_agent3_output(bad_rec, [AttributeSentimentRecord()])

