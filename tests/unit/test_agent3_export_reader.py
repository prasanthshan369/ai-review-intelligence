from datetime import UTC, date, datetime
from pathlib import Path

import openpyxl  # type: ignore[import-untyped]

from core.excel import read_agent3_export, write_agent3_excel
from core.schemas import (
    SHEET1_NAME,
    SHEET2_NAME,
    Agent3Output,
    AttributeImportance,
    AttributeSentiment,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)


def test_agent3_export_round_trip(tmp_path: Path) -> None:
    r1 = ReviewInput(
        review_id="R1",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Food was great, bill was high.",
        star_rating=4,
        gbp_location_id="loc-1",
        reviewer_name="Ananya",
        review_date=date(2026, 12, 1),
        business_description="South Indian dining",
    )
    r2 = ReviewInput(
        review_id="R2",
        brand_name="Spice Garden",
        business_name="Spice Garden Adyar",
        business_category="Restaurant / Hotel",
        review_text="Could not analyse.",
        star_rating=3,
    )
    dt = datetime(2026, 12, 7, 16, 45, 30, tzinfo=UTC)
    a1 = Agent3Output(
        review_id="R1",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Mixed,
            overall_confidence=0.88,
            customer_experience="Good food, pricey bill.",
            key_topics=["food", "pricing"],
            positive_aspects=["great taste", "friendly staff"],
            negative_aspects=["high price"],
            complaint_categories=["Pricing"],
            customer_intent="Share feedback",
            ai_analysis="Food praised, pricing flagged.",
        ),
        attributes=[
            AttributeSentiment(
                attribute_id="food_quality",
                attribute="Food Quality",
                parent_attribute=None,
                attribute_category="Restaurant / Hotel",
                sentiment=Sentiment.Positive,
                confidence=0.95,
                customer_feedback="Tasty food.",
                evidence="Food was great",
            ),
            AttributeSentiment(
                attribute_id="pricing",
                attribute="Pricing",
                parent_attribute="Value",
                attribute_category="Restaurant / Hotel",
                sentiment=Sentiment.Negative,
                confidence=0.85,
                customer_feedback="Expensive.",
                evidence="bill was high",
                recommended_improvement_area="Review menu pricing",
            ),
        ],
        recommended_improvement_areas=["Review menu pricing"],
        processing_date=dt,
    )
    a2 = Agent3Output(
        review_id="R2",
        status=RowStatus.Failed,
        analysis=None,
        attributes=[],
        processing_date=dt,
        error="LLMServerError: 503",
    )
    batch = BatchAnalysisResponse(
        results=[a1, a2],
        attribute_importance=[
            AttributeImportance(
                business_name="Spice Garden T Nagar",
                attribute_id="food_quality",
                attribute="Food Quality",
                mention_count=1,
                positive_count=1,
                negative_count=0,
                neutral_count=0,
                mixed_count=0,
                importance=1.0,
            )
        ],
        total=2,
        succeeded=1,
        failed=1,
    )

    path = tmp_path / "export.xlsx"
    write_agent3_excel(path, [r1, r2], batch)

    loaded = read_agent3_export(path)
    assert loaded.errors == []
    assert loaded.reviews == [r1, r2]
    assert len(loaded.outputs) == 2

    out1, out2 = loaded.outputs
    assert out1.status == RowStatus.Success
    assert out1.analysis == a1.analysis
    assert out1.attributes == a1.attributes
    assert out1.processing_date == dt

    assert out2.status == RowStatus.Failed
    assert out2.analysis is None
    assert (out2.error or "").startswith("Analysis failed")


def test_agent3_export_reader_records_orphan_sheet2_and_bad_sheet1_analysis(tmp_path: Path) -> None:
    r1 = ReviewInput(
        review_id="R1",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Great food!",
        star_rating=5,
    )
    dt = datetime(2026, 12, 7, 16, 45, 30, tzinfo=UTC)
    a1 = Agent3Output(
        review_id="R1",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.9,
            customer_experience="Great.",
            key_topics=["food"],
            positive_aspects=["food"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Praise",
            ai_analysis="Good.",
        ),
        processing_date=dt,
    )
    batch = BatchAnalysisResponse(
        results=[a1], attribute_importance=[], total=1, succeeded=1, failed=0
    )
    path = tmp_path / "mixed_export.xlsx"
    write_agent3_excel(path, [r1], batch)

    # Inject an orphan Sheet 2 row with unknown Review ID
    wb = openpyxl.load_workbook(path)
    try:
        ws2 = wb[SHEET2_NAME]
        ws2.append(
            [
                "UNKNOWN_ID",
                "Food Quality",
                "Positive",
                "Good",
                "food_quality",
                None,
                "Restaurant / Hotel",
                0.9,
                "Great food!",
                0.5,
                None,
            ]
        )
        # Also test bad sentiment on a second Sheet 1 row
        ws1 = wb[SHEET1_NAME]
        ws1.append(
            [
                "R_BAD",
                "Spice Garden",
                "Restaurant / Hotel",
                "InvalidSentiment",
                0.5,
                "Ok",
                "",
                "",
                "",
                "Ok",
                "",
                "Ok",
                "2026-12-07 16:45:30 UTC",
                "Spice Garden",
                "Bad sentiment row",
                4,
                None,
                None,
                None,
                None,
            ]
        )
        wb.save(path)
    finally:
        wb.close()

    loaded = read_agent3_export(path)
    assert [r.review_id for r in loaded.reviews] == ["R1"]
    assert len(loaded.errors) == 2
    assert any("UNKNOWN_ID" in err.reason for err in loaded.errors)
    assert any(err.review_id == "R_BAD" for err in loaded.errors)

