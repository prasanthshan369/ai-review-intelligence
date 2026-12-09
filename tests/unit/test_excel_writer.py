from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import openpyxl  # type: ignore[import-untyped]

from core.excel import write_agent3_excel
from core.schemas import (
    SHEET1_COLUMNS,
    SHEET1_EXTRA_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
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


def _make_review(review_id: str, *, business_name: str = "Spice Garden T Nagar") -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="Spice Garden",
        business_name=business_name,
        business_category="Restaurant / Hotel",
        review_text="சாப்பாடு நல்லா இருந்துச்சு, ஆனா பில் அதிகம்.",
        star_rating=3,
    )


def test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode(
    tmp_path: Path,
) -> None:
    r1 = _make_review("R1", business_name="Spice Garden T Nagar")
    r2 = _make_review("R2", business_name="Spice Garden T Nagar")
    r3 = _make_review("R3", business_name="Spice Garden Adyar")

    tamil_evidence = "சாப்பாடு நல்லா இருந்துச்சு"
    analysis_r1 = ReviewAnalysis(
        overall_sentiment=Sentiment.Mixed,
        overall_confidence=0.88,
        customer_experience="=SUM(A1:A2) Good food, pricey bill.",
        key_topics=["food", "pricing"],
        positive_aspects=["+great taste", "friendly staff"],
        negative_aspects=["-high price", "@wait"],
        complaint_categories=["Pricing", "Service"],
        customer_intent="Wants fairer pricing.",
        ai_analysis="சாப்பாடு praised, pricing flagged.",
    )
    attrs_r1 = [
        AttributeSentiment(
            attribute_id="food_quality",
            attribute="Food Quality",
            parent_attribute=None,
            attribute_category="Restaurant / Hotel",
            sentiment=Sentiment.Positive,
            confidence=0.94,
            customer_feedback="Customer praised the food.",
            evidence=tamil_evidence,
            recommended_improvement_area=None,
        ),
        AttributeSentiment(
            attribute_id="pricing",
            attribute="Pricing",
            parent_attribute="Value",
            attribute_category="Restaurant / Hotel",
            sentiment=Sentiment.Negative,
            confidence=0.87,
            customer_feedback="=1+1 Price was high.",
            evidence="-பில் அதிகம்",
            recommended_improvement_area="Review combo pricing",
        ),
    ]
    attrs_r3 = [
        AttributeSentiment(
            attribute_id="pricing",
            attribute="Pricing",
            parent_attribute="Value",
            attribute_category="Restaurant / Hotel",
            sentiment=Sentiment.Negative,
            confidence=0.9,
            customer_feedback="Expensive menu.",
            evidence="@expensive",
            recommended_improvement_area="Adjust pricing",
        )
    ]

    dt = datetime(2026, 12, 7, 16, 45, 30, tzinfo=UTC)
    results = [
        Agent3Output(
            review_id="R1",
            status=RowStatus.Success,
            analysis=analysis_r1,
            attributes=attrs_r1,
            processing_date=dt,
        ),
        Agent3Output(
            review_id="R2",
            status=RowStatus.Failed,
            analysis=None,
            attributes=[
                AttributeSentiment(
                    attribute_id="ignored_failed_attr",
                    attribute="Ignored",
                    attribute_category="Restaurant / Hotel",
                    sentiment=Sentiment.Negative,
                    confidence=0.5,
                    customer_feedback="Should not appear on Sheet 2.",
                    evidence="ignored",
                    recommended_improvement_area="None",
                )
            ],
            processing_date=dt,
            error="LLMServerError: 503 unavailable",
        ),
        Agent3Output(
            review_id="R3",
            status=RowStatus.Success,
            analysis=ReviewAnalysis(
                overall_sentiment=Sentiment.Negative,
                overall_confidence=0.92,
                customer_experience="Too expensive.",
                key_topics=["pricing"],
                positive_aspects=[],
                negative_aspects=["high prices"],
                complaint_categories=[],
                customer_intent="Lower prices.",
                ai_analysis="Pricing complaint.",
            ),
            attributes=attrs_r3,
            processing_date=dt,
        ),
    ]

    importances = [
        AttributeImportance(
            business_name="Spice Garden T Nagar",
            attribute_id="food_quality",
            attribute="Food Quality",
            mention_count=1,
            positive_count=1,
            negative_count=0,
            neutral_count=0,
            mixed_count=0,
            importance=0.75,
        ),
        AttributeImportance(
            business_name="Spice Garden T Nagar",
            attribute_id="pricing",
            attribute="Pricing",
            mention_count=1,
            positive_count=0,
            negative_count=1,
            neutral_count=0,
            mixed_count=0,
            importance=0.5,
        ),
        AttributeImportance(
            business_name="Spice Garden Adyar",
            attribute_id="pricing",
            attribute="Pricing",
            mention_count=1,
            positive_count=0,
            negative_count=1,
            neutral_count=0,
            mixed_count=0,
            importance=1.0,
        ),
    ]
    batch = BatchAnalysisResponse(
        results=results,
        attribute_importance=importances,
        total=3,
        succeeded=2,
        failed=1,
    )

    out_path = tmp_path / "nested" / "agent3_output.xlsx"
    write_agent3_excel(out_path, [r1, r2, r3], batch)

    wb = openpyxl.load_workbook(out_path)
    try:
        assert wb.sheetnames == [SHEET1_NAME, SHEET2_NAME]

        ws1 = wb[SHEET1_NAME]
        assert ws1.freeze_panes == "A2"
        headers = [cell.value for cell in ws1[1]]
        assert headers[:13] == SHEET1_COLUMNS
        assert headers == [*SHEET1_COLUMNS, *SHEET1_EXTRA_COLUMNS]
        assert all(cell.font.bold for cell in ws1[1])
        assert ws1.max_row == 4  # header + 3 results

        props = {p.name: p.value for p in wb.custom_doc_props.props}
        assert props.get("ari_format") == "review_intelligence_export"
        assert props.get("ari_format_version") == "2"

        row_r1 = [cell.value for cell in ws1[2]]
        assert row_r1[0] == "R1"
        assert row_r1[3] == "Mixed"
        assert row_r1[4] == 0.88
        assert row_r1[5] == "=SUM(A1:A2) Good food, pricey bill."
        assert ws1.cell(row=2, column=6).data_type == "s"
        assert row_r1[6] == "food; pricing"
        assert row_r1[7] == "+great taste; friendly staff"
        assert ws1.cell(row=2, column=8).data_type == "s"
        assert row_r1[8] == "-high price; @wait"
        assert ws1.cell(row=2, column=9).data_type == "s"
        assert row_r1[10] == "Pricing"
        assert row_r1[11] == "சாப்பாடு praised, pricing flagged."
        assert row_r1[12] == "2026-12-07 16:45:30 UTC"

        row_r2 = [cell.value for cell in ws1[3]]
        assert row_r2[0] == "R2"
        assert row_r2[3] is None
        assert row_r2[4] is None
        assert row_r2[11] == "Analysis failed: LLMServerError: 503 unavailable"

        row_r3 = [cell.value for cell in ws1[4]]
        assert row_r3[0] == "R3"
        assert row_r3[10] in (None, "")

        ws2 = wb[SHEET2_NAME]
        assert ws2.freeze_panes == "A2"
        assert [cell.value for cell in ws2[1]] == SHEET2_COLUMNS
        assert all(cell.font.bold for cell in ws2[1])
        assert ws2.max_row == 4  # header + 2 attrs from R1 + 1 attr from R3 (R2 excluded)

        attr1 = [cell.value for cell in ws2[2]]
        assert attr1[0] == "R1"
        assert attr1[4] == "food_quality"
        assert attr1[8] == tamil_evidence
        assert attr1[9] == 0.75

        attr2 = [cell.value for cell in ws2[3]]
        assert attr2[0] == "R1"
        assert attr2[3] == "=1+1 Price was high."
        assert ws2.cell(row=3, column=4).data_type == "s"
        assert attr2[5] == "Value"
        assert attr2[8] == "-பில் அதிகம்"
        assert ws2.cell(row=3, column=9).data_type == "s"
        assert attr2[9] == 0.5

        attr3 = [cell.value for cell in ws2[4]]
        assert attr3[0] == "R3"
        assert attr3[8] == "@expensive"
        assert ws2.cell(row=4, column=9).data_type == "s"
        assert attr3[9] == 1.0
    finally:
        wb.close()


def test_write_agent3_excel_to_bytes_io() -> None:
    review = _make_review("R_MEM", business_name="Spice Garden T Nagar")
    dt = datetime(2026, 12, 7, 18, 0, tzinfo=UTC)
    result = Agent3Output(
        review_id="R_MEM",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Mixed,
            overall_confidence=0.9,
            customer_experience="Good food, high bill.",
            key_topics=["food", "pricing"],
            positive_aspects=["good food"],
            negative_aspects=["high bill"],
            complaint_categories=["Pricing"],
            customer_intent="Fairer pricing.",
            ai_analysis="Mixed feedback.",
        ),
        attributes=[
            AttributeSentiment(
                attribute_id="food_quality",
                attribute="Food Quality",
                parent_attribute=None,
                attribute_category="Restaurant / Hotel",
                sentiment=Sentiment.Positive,
                confidence=0.92,
                customer_feedback="Tasty food.",
                evidence="சாப்பாடு நல்லா இருந்துச்சு",
            )
        ],
        processing_date=dt,
    )
    batch = BatchAnalysisResponse(
        results=[result],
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
        total=1,
        succeeded=1,
        failed=0,
    )

    buffer = BytesIO()
    write_agent3_excel(buffer, [review], batch)
    payload = buffer.getvalue()
    assert payload.startswith(b"PK")

    wb = openpyxl.load_workbook(BytesIO(payload))
    try:
        assert wb.sheetnames == [SHEET1_NAME, SHEET2_NAME]
        ws1 = wb[SHEET1_NAME]
        assert [cell.value for cell in ws1[1]] == [*SHEET1_COLUMNS, *SHEET1_EXTRA_COLUMNS]
        assert ws1.max_row == 2
        assert ws1.cell(row=2, column=1).value == "R_MEM"
        assert ws1.cell(row=2, column=4).value == "Mixed"
        assert ws1.cell(row=2, column=14).value == "Spice Garden"
        assert ws1.cell(row=2, column=15).value == review.review_text
        assert ws1.cell(row=2, column=16).value == review.star_rating

        ws2 = wb[SHEET2_NAME]
        assert [cell.value for cell in ws2[1]] == SHEET2_COLUMNS
        assert ws2.max_row == 2
        assert ws2.cell(row=2, column=1).value == "R_MEM"
        assert ws2.cell(row=2, column=5).value == "food_quality"
        assert ws2.cell(row=2, column=10).value == 1.0
    finally:
        wb.close()

