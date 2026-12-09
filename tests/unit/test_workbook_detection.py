from datetime import UTC, date, datetime
from pathlib import Path

import openpyxl  # type: ignore[import-untyped]
from openpyxl.packaging.custom import StringProperty  # type: ignore[import-untyped]

from core.excel import detect_workbook, write_agent3_excel
from core.excel.workbook_detection import OLD_EXPORT_V1_REASON
from core.schemas import (
    SHEET1_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
    SHEET2_NAME,
    Agent3Output,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)


def _sample_export(path: Path, *, include_marker: bool = True) -> None:
    review = ReviewInput(
        review_id="R1",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Great food!",
        star_rating=5,
        review_date=date(2026, 12, 1),
    )
    output = Agent3Output(
        review_id="R1",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.95,
            customer_experience="Great food.",
            key_topics=["food"],
            positive_aspects=["food"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Share praise",
            ai_analysis="Positive review.",
        ),
        processing_date=datetime(2026, 12, 7, 12, 0, tzinfo=UTC),
    )
    batch = BatchAnalysisResponse(
        results=[output],
        attribute_importance=[],
        total=1,
        succeeded=1,
        failed=0,
    )
    write_agent3_excel(path, [review], batch)

    if not include_marker:
        wb = openpyxl.load_workbook(path)
        try:
            wb.custom_doc_props.props = []
            wb.save(path)
        finally:
            wb.close()


def test_detect_marker_v2_and_ignore_filename(tmp_path: Path) -> None:
    # Even if named "raw.xlsx", filename is never used.
    path = tmp_path / "raw.xlsx"
    _sample_export(path, include_marker=True)

    result = detect_workbook(path)
    assert result.kind == "agent3_export"
    assert result.version == "2"
    assert result.sheets == [SHEET1_NAME, SHEET2_NAME]
    assert result.missing_columns == []


def test_detect_no_marker_v2(tmp_path: Path) -> None:
    path = tmp_path / "no_marker_v2.xlsx"
    _sample_export(path, include_marker=False)

    result = detect_workbook(path)
    assert result.kind == "agent3_export"
    assert result.version == "2"


def test_detect_v1_old_export_invalid(tmp_path: Path) -> None:
    path = tmp_path / "old_v1.xlsx"
    wb = openpyxl.Workbook()
    try:
        ws1 = wb.active
        ws1.title = SHEET1_NAME
        ws1.append(SHEET1_COLUMNS)
        ws2 = wb.create_sheet(title=SHEET2_NAME)
        ws2.append(SHEET2_COLUMNS)
        wb.save(path)
    finally:
        wb.close()

    result = detect_workbook(path)
    assert result.kind == "invalid"
    assert result.version == "1"
    assert result.reason == OLD_EXPORT_V1_REASON


def test_detect_raw_reviews_with_aliases_and_no_brand(tmp_path: Path) -> None:
    path = tmp_path / "agent3_export_looking_name.xlsx"
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.append(["Review ID", "Business", "Category", "Comment", "Stars"])
        ws.append(["R1", "CarePlus", "Hospital / Healthcare", "Clean clinic", 5])
        wb.save(path)
    finally:
        wb.close()

    result = detect_workbook(path)
    assert result.kind == "raw_reviews"
    assert result.missing_columns == []


def test_detect_conflicting_marker_and_missing_sheets_invalid(tmp_path: Path) -> None:
    path = tmp_path / "bad_marker.xlsx"
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.append(["Review ID", "Business Name", "Business Category", "Review Text", "Star Rating"])
        wb.custom_doc_props.append(
            StringProperty(name="ari_format", value="review_intelligence_export")
        )
        wb.custom_doc_props.append(StringProperty(name="ari_format_version", value="2"))
        wb.save(path)
    finally:
        wb.close()

    result = detect_workbook(path)
    assert result.kind == "invalid"
    assert "missing required sheet" in (result.reason or "").lower()


def test_detect_agent3_sheet_names_with_wrong_columns_invalid(tmp_path: Path) -> None:
    path = tmp_path / "wrong_cols.xlsx"
    wb = openpyxl.Workbook()
    try:
        ws1 = wb.active
        ws1.title = SHEET1_NAME
        ws1.append(["Review ID", "Business Name"])
        ws2 = wb.create_sheet(title=SHEET2_NAME)
        ws2.append(SHEET2_COLUMNS)
        wb.save(path)
    finally:
        wb.close()

    result = detect_workbook(path)
    assert result.kind == "invalid"
    assert "Overall Sentiment" in result.missing_columns

