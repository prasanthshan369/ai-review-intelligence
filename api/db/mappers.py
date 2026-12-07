import uuid
from collections.abc import Sequence

from api.db.models import (
    AttributeSentimentRecord,
    BrandAttribute,
    Review,
    ReviewAnalysisRecord,
)
from core.aggregation import compute_attribute_importance, find_recurring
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


def brand_attribute_to_definition(record: BrandAttribute) -> AttributeDefinition:
    """Convert an ORM `BrandAttribute` row into a domain `AttributeDefinition`."""
    return AttributeDefinition(
        attribute_id=record.attribute_id,
        name=record.name,
        category=record.category,
        parent_id=record.parent_id,
    )


def record_to_review_input(
    record: Review,
    *,
    brand_name: str,
    business_name: str,
    business_category: str,
    gbp_location_id: str | None,
) -> ReviewInput:
    """Reconstruct a domain `ReviewInput` from ORM `Review`, `Store`, and `Brand` fields."""
    return ReviewInput(
        review_id=record.review_id,
        brand_name=brand_name,
        business_name=business_name,
        business_category=business_category,
        review_text=record.review_text,
        star_rating=record.star_rating,
        business_description=record.business_description,
        gbp_location_id=gbp_location_id,
        reviewer_name=record.reviewer_name,
        review_date=record.review_date,
    )


def analysis_to_record(result: Agent3Output, *, job_id: uuid.UUID) -> ReviewAnalysisRecord:
    """Convert an `Agent3Output` row into a `ReviewAnalysisRecord` ORM entity."""
    if result.status == RowStatus.Success and result.analysis is not None:
        analysis = result.analysis
        return ReviewAnalysisRecord(
            review_id=result.review_id,
            job_id=job_id,
            status=result.status.value,
            error=None,
            overall_sentiment=analysis.overall_sentiment.value,
            overall_confidence=analysis.overall_confidence,
            customer_experience=analysis.customer_experience,
            key_topics=list(analysis.key_topics),
            positive_aspects=list(analysis.positive_aspects),
            negative_aspects=list(analysis.negative_aspects),
            complaint_categories=list(analysis.complaint_categories),
            recommended_improvement_areas=list(result.recommended_improvement_areas),
            evidence_issues=list(result.evidence_issues),
            customer_intent=analysis.customer_intent,
            ai_analysis=analysis.ai_analysis,
            processed_at=result.processing_date,
        )

    return ReviewAnalysisRecord(
        review_id=result.review_id,
        job_id=job_id,
        status=RowStatus.Failed.value,
        error=result.error,
        overall_sentiment=None,
        overall_confidence=None,
        customer_experience="",
        key_topics=[],
        positive_aspects=[],
        negative_aspects=[],
        complaint_categories=[],
        recommended_improvement_areas=[],
        evidence_issues=list(result.evidence_issues),
        customer_intent="",
        ai_analysis="",
        processed_at=result.processing_date,
    )


def attribute_sentiment_to_record(
    attr: AttributeSentiment,
    *,
    review_id: str,
    importance: float,
) -> AttributeSentimentRecord:
    """Convert a domain `AttributeSentiment` into an `AttributeSentimentRecord` ORM entity."""
    return AttributeSentimentRecord(
        review_id=review_id,
        attribute_id=attr.attribute_id,
        attribute=attr.attribute,
        parent_attribute=attr.parent_attribute,
        attribute_category=attr.attribute_category,
        sentiment=attr.sentiment.value,
        confidence=attr.confidence,
        customer_feedback=attr.customer_feedback,
        evidence=attr.evidence,
        recommended_improvement_area=attr.recommended_improvement_area,
        is_new=attr.is_new,
        importance=importance,
    )


def record_to_attribute_sentiment(record: AttributeSentimentRecord) -> AttributeSentiment:
    """Convert an `AttributeSentimentRecord` ORM entity back to `AttributeSentiment`."""
    return AttributeSentiment(
        attribute_id=record.attribute_id,
        attribute=record.attribute,
        parent_attribute=record.parent_attribute,
        attribute_category=record.attribute_category,
        sentiment=Sentiment(record.sentiment),
        confidence=record.confidence,
        customer_feedback=record.customer_feedback,
        evidence=record.evidence,
        recommended_improvement_area=record.recommended_improvement_area,
        is_new=record.is_new,
    )


def record_to_agent3_output(
    analysis_record: ReviewAnalysisRecord,
    attribute_records: Sequence[AttributeSentimentRecord],
) -> Agent3Output:
    """Reconstruct an `Agent3Output` from persisted analysis and attribute rows."""
    status = RowStatus(analysis_record.status)
    if status == RowStatus.Failed:
        return Agent3Output(
            review_id=analysis_record.review_id,
            status=RowStatus.Failed,
            analysis=None,
            attributes=[],
            evidence_issues=list(analysis_record.evidence_issues),
            recommended_improvement_areas=[],
            processing_date=analysis_record.processed_at,
            error=analysis_record.error or "Unknown error",
        )

    if analysis_record.overall_sentiment is None or analysis_record.overall_confidence is None:
        raise ValueError(
            f"Success analysis record missing sentiment fields for review_id="
            f"'{analysis_record.review_id}'"
        )

    review_analysis = ReviewAnalysis(
        overall_sentiment=Sentiment(analysis_record.overall_sentiment),
        overall_confidence=analysis_record.overall_confidence,
        customer_experience=analysis_record.customer_experience,
        key_topics=list(analysis_record.key_topics),
        positive_aspects=list(analysis_record.positive_aspects),
        negative_aspects=list(analysis_record.negative_aspects),
        complaint_categories=list(analysis_record.complaint_categories),
        customer_intent=analysis_record.customer_intent,
        ai_analysis=analysis_record.ai_analysis,
    )
    attributes = [record_to_attribute_sentiment(rec) for rec in attribute_records]
    return Agent3Output(
        review_id=analysis_record.review_id,
        status=RowStatus.Success,
        analysis=review_analysis,
        attributes=attributes,
        evidence_issues=list(analysis_record.evidence_issues),
        recommended_improvement_areas=list(analysis_record.recommended_improvement_areas),
        processing_date=analysis_record.processed_at,
        error=None,
    )


def reconstruct_batch_response(
    reviews: Sequence[ReviewInput],
    results: Sequence[Agent3Output],
    *,
    recurring_min_mentions: int = 2,
) -> BatchAnalysisResponse:
    """Rebuild `BatchAnalysisResponse` by reusing core aggregation rules."""
    attribute_importance = compute_attribute_importance(reviews, results)
    recurring_positive, recurring_negative = find_recurring(
        attribute_importance,
        min_mentions=recurring_min_mentions,
    )
    succeeded = sum(1 for item in results if item.status == RowStatus.Success)
    failed = len(results) - succeeded
    return BatchAnalysisResponse(
        results=list(results),
        attribute_importance=attribute_importance,
        recurring_positive=recurring_positive,
        recurring_negative=recurring_negative,
        total=len(results),
        succeeded=succeeded,
        failed=failed,
    )

