from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from core.schemas import (
    SHEET1_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
    SHEET2_NAME,
    Agent3Output,
    AttributeDefinition,
    AttributeImportance,
    AttributeSentiment,
    AttributeSentimentRow,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    ReviewSummaryRow,
    RowStatus,
    Sentiment,
)


def _make_r101_analysis() -> ReviewAnalysis:
    return ReviewAnalysis(
        overall_sentiment=Sentiment.Mixed,
        overall_confidence=0.88,
        customer_experience=(
            "Friendly staff and smooth service, marred by cleanliness and pricing issues."
        ),
        key_topics=["staff", "service", "cleanliness", "pricing"],
        positive_aspects=["courteous staff", "quick service"],
        negative_aspects=["dirty waiting area", "high consultation fee"],
        complaint_categories=["Hygiene", "Pricing"],
        customer_intent="Appreciated staff but wants cleaner facilities and fairer pricing.",
        ai_analysis=(
            "Mixed review: positive staff and service interactions offset by "
            "poor cleanliness and high pricing."
        ),
    )


def _make_r101_attributes() -> list[AttributeSentiment]:
    return [
        AttributeSentiment(
            attribute_id="attr_staff",
            attribute="Staff",
            parent_attribute="Service Quality",
            attribute_category="People",
            sentiment=Sentiment.Positive,
            confidence=0.95,
            customer_feedback="Staff members were helpful and polite.",
            evidence="Staff were very polite",
            recommended_improvement_area=None,
            is_new=False,
        ),
        AttributeSentiment(
            attribute_id="attr_service",
            attribute="Service",
            parent_attribute="Service Quality",
            attribute_category="Operations",
            sentiment=Sentiment.Positive,
            confidence=0.92,
            customer_feedback="Check-in and service were fast.",
            evidence="service was quick",
            recommended_improvement_area=None,
            is_new=False,
        ),
        AttributeSentiment(
            attribute_id="attr_cleanliness",
            attribute="Cleanliness",
            parent_attribute="Facilities",
            attribute_category="Environment",
            sentiment=Sentiment.Negative,
            confidence=0.91,
            customer_feedback="Waiting area needed cleaning.",
            evidence="waiting room was dirty",
            recommended_improvement_area="Increase cleaning frequency in waiting area",
            is_new=False,
        ),
        AttributeSentiment(
            attribute_id="attr_pricing",
            attribute="Pricing",
            parent_attribute="Value",
            attribute_category="Cost",
            sentiment=Sentiment.Negative,
            confidence=0.87,
            customer_feedback="Fees felt too expensive.",
            evidence="charges are way too high",
            recommended_improvement_area="Review fee transparency and pricing tiers",
            is_new=False,
        ),
    ]


def test_valid_r101_end_to_end_schemas() -> None:
    review = ReviewInput(
        review_id="  R101  ",
        brand_name="ABC Clinic",
        business_name="ABC Clinic Chennai",
        business_category="Healthcare",
        review_text=(
            "Staff were very polite and service was quick, but waiting room was dirty "
            "and charges are way too high."
        ),
        star_rating=3,
        business_description="Multi-specialty outpatient clinic",
        gbp_location_id="loc_chennai_01",
        reviewer_name="Ananya",
        review_date=date(2026, 12, 1),
    )
    assert review.review_id == "R101"

    attr_def = AttributeDefinition(
        attribute_id="attr_cleanliness",
        name="Cleanliness",
        category="Environment",
        parent_id="attr_facilities",
    )
    assert attr_def.parent_id == "attr_facilities"

    analysis = _make_r101_analysis()
    attributes = _make_r101_attributes()

    success_output = Agent3Output(
        review_id="R101",
        status=RowStatus.Success,
        analysis=analysis,
        attributes=attributes,
        recommended_improvement_areas=[
            "Increase cleaning frequency in waiting area",
            "Review fee transparency and pricing tiers",
        ],
        processing_date=datetime(2026, 12, 7, 13, 30, tzinfo=UTC),
        error=None,
    )

    failed_output = Agent3Output(
        review_id="R102",
        status=RowStatus.Failed,
        analysis=None,
        attributes=[],
        recommended_improvement_areas=[],
        processing_date=datetime(2026, 12, 7, 13, 30, tzinfo=UTC),
        error="LLM output failed schema validation",
    )

    importance = AttributeImportance(
        attribute_id="attr_cleanliness",
        attribute="Cleanliness",
        mention_count=1,
        positive_count=0,
        negative_count=1,
        neutral_count=0,
        mixed_count=0,
        importance=0.85,
    )

    batch = BatchAnalysisResponse(
        results=[success_output, failed_output],
        attribute_importance=[importance],
        total=2,
        succeeded=1,
        failed=1,
    )
    assert batch.total == 2
    assert len(batch.results) == 2


def test_llm_output_schemas_exclude_metadata_fields() -> None:
    forbidden = {
        "review_id",
        "business_name",
        "business_category",
        "brand_name",
        "review_date",
        "processing_date",
    }
    assert forbidden.isdisjoint(ReviewAnalysis.model_fields.keys())
    assert forbidden.isdisjoint(AttributeSentiment.model_fields.keys())


def test_mixed_attribute_allows_improvement_area() -> None:
    attr = AttributeSentiment(
        attribute_id="attr_wait",
        attribute="Waiting Time",
        attribute_category="Operations",
        sentiment=Sentiment.Mixed,
        confidence=0.75,
        customer_feedback="Fast registration but slow doctor wait.",
        evidence="waited 45 minutes after quick check-in",
        recommended_improvement_area="Optimize appointment scheduling",
    )
    assert attr.recommended_improvement_area == "Optimize appointment scheduling"


@pytest.mark.parametrize("confidence", [-0.1, 1.2])
def test_invalid_confidence_rejected(confidence: float) -> None:
    with pytest.raises(ValidationError):
        ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=confidence,
            customer_experience="Good",
            key_topics=["service"],
            positive_aspects=["quick"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Praise",
            ai_analysis="Positive review",
        )

    with pytest.raises(ValidationError):
        AttributeSentiment(
            attribute_id="attr_staff",
            attribute="Staff",
            attribute_category="People",
            sentiment=Sentiment.Positive,
            confidence=confidence,
            customer_feedback="Polite staff",
            evidence="Staff were polite",
        )


@pytest.mark.parametrize("star_rating", [0, 6])
def test_invalid_star_rating_rejected(star_rating: int) -> None:
    with pytest.raises(ValidationError):
        ReviewInput(
            review_id="R101",
            brand_name="ABC Clinic",
            business_name="ABC Clinic Chennai",
            business_category="Healthcare",
            review_text="Good staff",
            star_rating=star_rating,
        )


@pytest.mark.parametrize("review_text", ["", "   "])
def test_empty_review_text_rejected(review_text: str) -> None:
    with pytest.raises(ValidationError):
        ReviewInput(
            review_id="R101",
            brand_name="ABC Clinic",
            business_name="ABC Clinic Chennai",
            business_category="Healthcare",
            review_text=review_text,
            star_rating=4,
        )


def test_extra_field_forbidden_across_models() -> None:
    with pytest.raises(ValidationError):
        ReviewInput(
            review_id="R101",
            brand_name="ABC Clinic",
            business_name="ABC Clinic Chennai",
            business_category="Healthcare",
            review_text="Great care",
            star_rating=5,
            unexpected="boom",  # type: ignore[call-arg]
        )


@pytest.mark.parametrize("sentiment", [Sentiment.Positive, Sentiment.Neutral])
def test_improvement_area_forbidden_on_positive_or_neutral_attribute(
    sentiment: Sentiment,
) -> None:
    with pytest.raises(ValidationError):
        AttributeSentiment(
            attribute_id="attr_staff",
            attribute="Staff",
            attribute_category="People",
            sentiment=sentiment,
            confidence=0.9,
            customer_feedback="Staff were polite.",
            evidence="Staff were very polite",
            recommended_improvement_area="Should not be set",
        )


def test_success_without_analysis_and_failed_without_error_rejected() -> None:
    with pytest.raises(ValidationError):
        Agent3Output(
            review_id="R101",
            status=RowStatus.Success,
            analysis=None,
            processing_date=datetime(2026, 12, 7, 13, 30, tzinfo=UTC),
        )

    with pytest.raises(ValidationError):
        Agent3Output(
            review_id="R102",
            status=RowStatus.Failed,
            analysis=None,
            processing_date=datetime(2026, 12, 7, 13, 30, tzinfo=UTC),
            error=None,
        )


def test_wrong_batch_counts_rejected() -> None:
    output = Agent3Output(
        review_id="R101",
        status=RowStatus.Success,
        analysis=_make_r101_analysis(),
        attributes=_make_r101_attributes(),
        processing_date=datetime(2026, 12, 7, 13, 30, tzinfo=UTC),
    )

    with pytest.raises(ValidationError):
        BatchAnalysisResponse(
            results=[output],
            attribute_importance=[],
            total=2,
            succeeded=1,
            failed=1,
        )

    with pytest.raises(ValidationError):
        BatchAnalysisResponse(
            results=[output],
            attribute_importance=[],
            total=1,
            succeeded=1,
            failed=1,
        )


@pytest.mark.parametrize("field_name", ["brand_name", "business_name", "business_category"])
def test_empty_review_metadata_fields_rejected(field_name: str) -> None:
    payload: dict[str, object] = {
        "review_id": "R101",
        "brand_name": "ABC Clinic",
        "business_name": "ABC Clinic Chennai",
        "business_category": "Healthcare",
        "review_text": "Good staff",
        "star_rating": 4,
    }
    payload[field_name] = "   "
    with pytest.raises(ValidationError):
        ReviewInput.model_validate(payload)


def test_batch_status_count_mismatch_rejected() -> None:
    success_output = Agent3Output(
        review_id="R101",
        status=RowStatus.Success,
        analysis=_make_r101_analysis(),
        attributes=_make_r101_attributes(),
        processing_date=datetime(2026, 12, 7, 13, 30, tzinfo=UTC),
    )

    with pytest.raises(ValidationError):
        BatchAnalysisResponse(
            results=[success_output],
            attribute_importance=[],
            total=1,
            succeeded=0,
            failed=1,
        )


def test_attribute_importance_mention_count_mismatch_rejected() -> None:
    with pytest.raises(ValidationError):
        AttributeImportance(
            attribute_id="attr_cleanliness",
            attribute="Cleanliness",
            mention_count=3,
            positive_count=1,
            negative_count=1,
            neutral_count=0,
            mixed_count=0,
            importance=0.85,
        )


def test_excel_row_aliases_match_pdf_columns_in_order() -> None:
    assert SHEET1_NAME == "Review Summary"
    assert SHEET2_NAME == "Attribute-Level Sentiment"

    sheet1_aliases = [field.alias for field in ReviewSummaryRow.model_fields.values()]
    sheet2_aliases = [field.alias for field in AttributeSentimentRow.model_fields.values()]

    assert sheet1_aliases == SHEET1_COLUMNS
    assert sheet2_aliases == SHEET2_COLUMNS

    row1 = ReviewSummaryRow(
        review_id="R101",
        business_name="ABC Clinic Chennai",
        business_category="Healthcare",
        overall_sentiment="Mixed",
        overall_sentiment_score=0.88,
        customer_experience="Friendly staff, dirty waiting room",
        key_topics="staff, service, cleanliness, pricing",
        positive_aspects="courteous staff, quick service",
        negative_aspects="dirty waiting area, high fee",
        customer_intent="Wants cleaner waiting area and fairer pricing",
        complaint_category="Hygiene, Pricing",
        ai_analysis="Mixed review summary",
        processing_date="2026-12-07T13:30:00Z",
    )
    assert list(row1.model_dump(by_alias=True).keys()) == SHEET1_COLUMNS

    row2 = AttributeSentimentRow(
        review_id="R101",
        attribute="Cleanliness",
        sentiment="Negative",
        customer_feedback="Waiting area needed cleaning.",
        attribute_id="attr_cleanliness",
        parent_attribute="Facilities",
        attribute_category="Environment",
        sentiment_confidence=0.91,
        evidence_review_text="waiting room was dirty",
        attribute_importance=0.85,
        recommended_improvement_area="Increase cleaning frequency",
    )
    assert list(row2.model_dump(by_alias=True).keys()) == SHEET2_COLUMNS

