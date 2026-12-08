"""PDF Agent 3 A.6: configured attributes a review did not mention."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from api.services import review_intelligence_jobs as jobs_service
from core.aggregation import not_mentioned_attributes, not_mentioned_by_review
from core.attributes import AttributeCatalog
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

NOW = datetime(2026, 12, 8, tzinfo=UTC)


def _review(review_id: str = "R1", category: str = "Restaurant / Hotel") -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="ABC Cafe",
        business_name="ABC Cafe - Adyar",
        business_category=category,
        review_text="Staff were friendly",
        star_rating=5,
    )


def _result(review_id: str = "R1", attribute_ids: tuple[str, ...] = ()) -> Agent3Output:
    return Agent3Output(
        review_id=review_id,
        status=RowStatus.Success,
        processing_date=NOW,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.9,
            customer_experience="ok",
            key_topics=[],
            positive_aspects=[],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Praise",
            ai_analysis="ok",
        ),
        attributes=[
            AttributeSentiment(
                attribute_id=attr_id,
                attribute=attr_id,
                attribute_category="Restaurant / Hotel",
                sentiment=Sentiment.Positive,
                confidence=0.9,
                customer_feedback="good",
                evidence="Staff were friendly",
            )
            for attr_id in attribute_ids
        ],
    )


def _catalog() -> AttributeCatalog:
    return AttributeCatalog()


def test_lists_configured_attributes_without_a_mention() -> None:
    catalog = _catalog()
    configured = catalog.get_attributes("Restaurant / Hotel", brand_id="ABC Cafe")
    mentioned = configured[0].attribute_id
    missing = not_mentioned_attributes(_review(), _result(attribute_ids=(mentioned,)), catalog)
    assert configured[0].name not in missing
    assert missing == [attr.name for attr in configured[1:]]


def test_includes_brand_custom_attributes_and_ignores_new_ones() -> None:
    catalog = _catalog()
    catalog.add_custom_attribute(
        "ABC Cafe",
        AttributeDefinition(attribute_id="wifi", name="Wi-Fi", category="Restaurant / Hotel"),
    )
    missing = not_mentioned_attributes(_review(), _result(attribute_ids=("parking_new",)), catalog)
    assert "Wi-Fi" in missing
    assert "parking_new" not in missing


def test_failed_rows_and_unknown_categories() -> None:
    failed = Agent3Output(review_id="R1", status=RowStatus.Failed, processing_date=NOW, error="x")
    assert not_mentioned_attributes(_review(), failed, _catalog()) == []
    assert not_mentioned_attributes(_review(category="Pet Spa"), _result(), _catalog()) == []


def test_by_review_keys_and_skips_unknown_ids() -> None:
    result = not_mentioned_by_review([_review("R1")], [_result("R1"), _result("R9")], _catalog())
    assert list(result) == ["R1"]


def test_results_endpoint_service_includes_not_mentioned(monkeypatch: pytest.MonkeyPatch) -> None:
    review = _review()
    batch = BatchAnalysisResponse(
        results=[_result()],
        attribute_importance=[],
        recurring_positive=[],
        recurring_negative=[],
        total=1,
        succeeded=1,
        failed=0,
    )
    monkeypatch.setattr(jobs_service, "_require_completed_job", lambda *_a: SimpleNamespace())
    monkeypatch.setattr(jobs_service, "load_batch_for_export", lambda *_a, **_k: ([review], batch))
    monkeypatch.setattr(jobs_service, "load_catalog", lambda *_a, **_k: _catalog())
    response = jobs_service.get_completed_job_results(object(), uuid.uuid4())  # type: ignore[arg-type]
    expected = [a.name for a in _catalog().get_attributes("Restaurant / Hotel")]
    assert response.not_mentioned_attributes == {"R1": expected}
