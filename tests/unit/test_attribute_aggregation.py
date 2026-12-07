from datetime import UTC, datetime

import pytest

from core.aggregation import compute_attribute_importance, find_recurring
from core.schemas import (
    Agent3Output,
    AttributeSentiment,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

FIXED_DT = datetime(2026, 12, 7, 16, 25, tzinfo=UTC)


def _make_review(
    review_id: str,
    *,
    business_name: str = "Spice Garden T Nagar",
) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="Spice Garden",
        business_name=business_name,
        business_category="Restaurant / Hotel",
        review_text="Staff were polite and prices felt fair.",
        star_rating=4,
    )


def _make_analysis(sentiment: Sentiment = Sentiment.Positive) -> ReviewAnalysis:
    return ReviewAnalysis(
        overall_sentiment=sentiment,
        overall_confidence=0.9,
        customer_experience="Summary",
        key_topics=["staff"],
        positive_aspects=["polite staff"],
        negative_aspects=[],
        complaint_categories=[],
        customer_intent="Share feedback.",
        ai_analysis="Overall analysis.",
    )


def _make_attr(
    attribute_id: str,
    attribute: str,
    sentiment: Sentiment,
    *,
    is_new: bool = False,
) -> AttributeSentiment:
    improvement = (
        f"Improve {attribute_id}"
        if sentiment in (Sentiment.Negative, Sentiment.Mixed)
        else None
    )
    return AttributeSentiment(
        attribute_id=attribute_id,
        attribute=attribute,
        parent_attribute=None,
        attribute_category="Restaurant / Hotel",
        sentiment=sentiment,
        confidence=0.9,
        customer_feedback=f"Feedback on {attribute_id}.",
        evidence="Staff were polite",
        recommended_improvement_area=improvement,
        is_new=is_new,
    )


def _make_success(review_id: str, attrs: list[AttributeSentiment]) -> Agent3Output:
    return Agent3Output(
        review_id=review_id,
        status=RowStatus.Success,
        analysis=_make_analysis(),
        attributes=attrs,
        processing_date=FIXED_DT,
    )


def _make_failed(review_id: str) -> Agent3Output:
    return Agent3Output(
        review_id=review_id,
        status=RowStatus.Failed,
        analysis=None,
        attributes=[],
        processing_date=FIXED_DT,
        error="LLMRateLimitError: 429",
    )


def test_counts_per_sentiment_and_importance_math_and_sorting() -> None:
    reviews = [_make_review(f"R{i}") for i in range(1, 9)]
    sentiments_for_staff = [
        Sentiment.Positive,
        Sentiment.Positive,
        Sentiment.Negative,
        Sentiment.Neutral,
        Sentiment.Mixed,
        Sentiment.Positive,
    ]
    results = [
        _make_success(
            f"R{i}",
            [
                _make_attr("staff_behaviour", "Staff Behaviour", sentiments_for_staff[i - 1]),
                _make_attr("pricing", "Pricing", Sentiment.Negative),
            ]
            if i <= 6
            else (
                [_make_attr("cleanliness", "Cleanliness", Sentiment.Positive)]
                if i == 7
                else []
            ),
        )
        for i in range(1, 9)
    ]

    importances = compute_attribute_importance(reviews, results)

    # 6 of 8 -> 0.75 for pricing & staff_behaviour (tie broken by attribute_id), then 1/8.
    assert [item.attribute_id for item in importances] == [
        "pricing",
        "staff_behaviour",
        "cleanliness",
    ]
    staff = importances[1]
    assert staff.business_name == "Spice Garden T Nagar"
    assert staff.mention_count == 6
    assert staff.positive_count == 3
    assert staff.negative_count == 1
    assert staff.neutral_count == 1
    assert staff.mixed_count == 1
    assert staff.importance == 0.75
    assert importances[2].importance == 0.125


def test_two_businesses_kept_separate() -> None:
    reviews = [
        _make_review("A1", business_name="Branch Alpha"),
        _make_review("A2", business_name="Branch Alpha"),
        _make_review("B1", business_name="Branch Beta"),
    ]
    results = [
        _make_success("A1", [_make_attr("pricing", "Pricing", Sentiment.Negative)]),
        _make_success("A2", []),
        _make_success("B1", [_make_attr("pricing", "Pricing", Sentiment.Positive)]),
    ]

    importances = compute_attribute_importance(reviews, results)

    assert len(importances) == 2
    assert importances[0].business_name == "Branch Alpha"
    assert importances[0].importance == 0.5
    assert importances[0].negative_count == 1
    assert importances[1].business_name == "Branch Beta"
    assert importances[1].importance == 1.0
    assert importances[1].positive_count == 1


def test_failed_rows_excluded_from_numerator_and_denominator_and_is_new_included() -> None:
    reviews = [_make_review("R1"), _make_review("R2"), _make_review("R3")]
    results = [
        _make_success(
            "R1",
            [_make_attr("valet_parking", "Valet Parking", Sentiment.Positive, is_new=True)],
        ),
        _make_success("R2", []),
        _make_failed("R3"),
    ]

    importances = compute_attribute_importance(reviews, results)

    assert len(importances) == 1
    item = importances[0]
    assert item.attribute_id == "valet_parking"
    assert item.mention_count == 1
    # Denominator is 2 successful reviews (R1, R2), not 3 total.
    assert item.importance == 0.5


def test_find_recurring_thresholds() -> None:
    reviews = [_make_review(f"R{i}") for i in range(1, 5)]
    results = [
        _make_success(
            "R1",
            [
                _make_attr("staff_behaviour", "Staff Behaviour", Sentiment.Positive),
                _make_attr("pricing", "Pricing", Sentiment.Negative),
                _make_attr("ambience", "Ambience", Sentiment.Positive),
                _make_attr("cleanliness", "Cleanliness", Sentiment.Mixed),
            ],
        ),
        _make_success(
            "R2",
            [
                _make_attr("staff_behaviour", "Staff Behaviour", Sentiment.Positive),
                _make_attr("pricing", "Pricing", Sentiment.Negative),
                _make_attr("cleanliness", "Cleanliness", Sentiment.Negative),
            ],
        ),
        _make_success("R3", [_make_attr("pricing", "Pricing", Sentiment.Negative)]),
        _make_success("R4", []),
    ]
    importances = compute_attribute_importance(reviews, results)

    recurring_pos, recurring_neg = find_recurring(importances, min_mentions=2)

    # staff_behaviour has positive_count=2 (exact threshold), ambience=1 (excluded).
    assert [item.attribute_id for item in recurring_pos] == ["staff_behaviour"]
    # pricing has negative_count=3 (included), cleanliness has mixed=1 + negative=1 (excluded).
    assert [item.attribute_id for item in recurring_neg] == ["pricing"]


def test_empty_inputs_and_validation_errors() -> None:
    assert compute_attribute_importance([], []) == []
    assert find_recurring([], min_mentions=2) == ([], [])

    with pytest.raises(ValueError, match="min_mentions"):
        find_recurring([], min_mentions=0)

    with pytest.raises(ValueError, match="Missing ReviewInput"):
        compute_attribute_importance([], [_make_success("R1", [])])

    with pytest.raises(ValueError, match="Duplicate review_id"):
        compute_attribute_importance([_make_review("R1"), _make_review("R1")], [])
