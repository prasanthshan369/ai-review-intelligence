"""Agent 4 Excel writer: PDF output columns, row values, notes sheet, formula safety."""

from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import UUID

import openpyxl  # type: ignore[import-untyped]
import pytest

from core.excel import NOTES_COLUMNS, NOTES_SHEET_NAME, write_response_excel
from core.schemas import (
    RESPONSE_OUTPUT_COLUMNS,
    RESPONSE_SHEET_NAME,
    ApprovalStatus,
    GuardrailCategory,
    GuardrailFinding,
    GuardrailStatus,
    PublishingStatus,
    ResponseBatchResult,
    ResponseOutput,
    ReviewInput,
    RowError,
    RowStatus,
    Sentiment,
    UniquenessResult,
)
from tests.unit.response_helpers import NOW, reply

PDF_OUTPUT_COLUMNS = [
    "Review ID",
    "Business Name",
    "Review Sentiment",
    "Generated Response",
    "Response Uniqueness Score",
    "Language",
    "Guardrail Status",
    "Approval Status",
    "Publishing Status",
    "Published Date",
    "Error Details",
]
RESPONSE_ID = UUID("11111111-2222-3333-4444-555555555555")


def _review(review_id: str, *, location: str | None = "locations/anna-nagar") -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="ABC Cafe",
        business_name="ABC Cafe - Anna Nagar",
        business_category="Restaurant / Hotel",
        review_text="Good Staff",
        star_rating=5,
        gbp_location_id=location,
    )


def _uniqueness(max_similarity: float = 0.123456) -> UniquenessResult:
    return UniquenessResult(
        max_similarity=max_similarity,
        store_max_similarity=0.1,
        uniqueness_score=round(1 - max_similarity, 4),
        threshold=0.85,
    )


def _success(review_id: str = "R201", text: str = "Thank you for the kind words!", **kw: object):
    data: dict[str, object] = {
        "review_id": review_id,
        "business_name": "ABC Cafe - Anna Nagar",
        "review_sentiment": Sentiment.Positive,
        "status": RowStatus.Success,
        "response_id": RESPONSE_ID,
        "reply": reply(text),
        "uniqueness": _uniqueness(),
        "attempts": 1,
        "guardrail_status": GuardrailStatus.Passed,
        "processing_date": NOW,
    }
    data.update(kw)
    return ResponseOutput.model_validate(data)


def _flagged() -> ResponseOutput:
    finding = GuardrailFinding(
        source="rule", category=GuardrailCategory.LegalComplaint, reason="mentions court"
    )
    return _success(
        "B101",
        review_sentiment=Sentiment.Negative,
        guardrail_status=GuardrailStatus.Flagged,
        guardrail_findings=[finding],
        approval_required=True,
        manual_review_reasons=["Legal Complaint: mentions court"],
    )


def _failed(review_id: str = "R209") -> ResponseOutput:
    return ResponseOutput(
        review_id=review_id,
        business_name="ABC Cafe - Anna Nagar",
        status=RowStatus.Failed,
        error_details="Agent 3 analysis failed: LLMRateLimitError",
        processing_date=NOW,
    )


def _write(outputs: list[ResponseOutput], **kw: object) -> openpyxl.Workbook:
    buffer = BytesIO()
    reviews = [_review(o.review_id) for o in outputs]
    write_response_excel(buffer, ResponseBatchResult.from_results(outputs), reviews, **kw)  # type: ignore[arg-type]
    buffer.seek(0)
    return openpyxl.load_workbook(buffer)


def _rows(workbook: openpyxl.Workbook, sheet: str) -> list[dict[str, object]]:
    values = list(workbook[sheet].iter_rows(values_only=True))
    header = values[0]
    return [dict(zip(header, row, strict=True)) for row in values[1:]]


def test_columns_match_pdf_exactly_and_sheet_names() -> None:
    assert RESPONSE_OUTPUT_COLUMNS == PDF_OUTPUT_COLUMNS
    workbook = _write([_success()])
    assert workbook.sheetnames == [RESPONSE_SHEET_NAME, NOTES_SHEET_NAME]
    assert RESPONSE_SHEET_NAME == "Review Responses"
    header = next(workbook[RESPONSE_SHEET_NAME].iter_rows(values_only=True))
    assert list(header) == PDF_OUTPUT_COLUMNS
    notes_header = next(workbook[NOTES_SHEET_NAME].iter_rows(values_only=True))
    assert list(notes_header) == NOTES_COLUMNS


def test_success_row_values() -> None:
    row = _rows(_write([_success()]), RESPONSE_SHEET_NAME)[0]
    assert row == {
        "Review ID": "R201",
        "Business Name": "ABC Cafe - Anna Nagar",
        "Review Sentiment": "Positive",
        "Generated Response": "Thank you for the kind words!",
        "Response Uniqueness Score": 0.8765,
        "Language": "en",
        "Guardrail Status": "Passed",
        "Approval Status": "Pending",
        "Publishing Status": "Pending",
        "Published Date": None,
        "Error Details": None,
    }


def test_failed_row_leaves_reply_cells_blank() -> None:
    row = _rows(_write([_failed()]), RESPONSE_SHEET_NAME)[0]
    assert row["Generated Response"] is None
    assert row["Response Uniqueness Score"] is None
    assert row["Guardrail Status"] is None
    assert row["Review Sentiment"] is None
    assert row["Approval Status"] == "Pending"
    assert row["Error Details"] == "Agent 3 analysis failed: LLMRateLimitError"


def test_flagged_row_and_notes() -> None:
    workbook = _write([_flagged()])
    row = _rows(workbook, RESPONSE_SHEET_NAME)[0]
    assert row["Guardrail Status"] == "Flagged"
    assert row["Review Sentiment"] == "Negative"
    notes = _rows(workbook, NOTES_SHEET_NAME)[0]
    assert notes["Guardrail Findings"] == "Legal Complaint (rule): mentions court"
    assert notes["Approval Required"] == "Yes"
    assert notes["Manual Review Reasons"] == "Legal Complaint: mentions court"
    assert notes["Response ID"] == str(RESPONSE_ID)
    assert notes["Attempts"] == 1
    assert notes["Contextual Relevance"] == 0.9
    assert notes["Max Similarity"] == 0.1235
    assert notes["Auto Approved"] == "No"


def test_published_row_formats_date() -> None:
    published = _success(
        approval_status=ApprovalStatus.Approved,
        publishing_status=PublishingStatus.Published,
        published_at=datetime(2026, 12, 8, 9, 5, 59, tzinfo=UTC),
    )
    row = _rows(_write([published]), RESPONSE_SHEET_NAME)[0]
    assert row["Published Date"] == "2026-12-08 09:05"
    assert row["Approval Status"] == "Approved"
    assert row["Publishing Status"] == "Published"


def test_formula_like_reply_stays_text() -> None:
    formula = '=HYPERLINK("https://evil.example","click")'
    workbook = _write([_success(text=formula)])
    cell = workbook[RESPONSE_SHEET_NAME]["D2"]
    assert cell.value == formula
    assert cell.data_type == "s"


def test_tamil_text_preserved() -> None:
    tamil = "உங்கள் கருத்துக்கு மிக்க நன்றி!"
    row = _rows(_write([_success(text=tamil)]), RESPONSE_SHEET_NAME)[0]
    assert row["Generated Response"] == tamil


def test_invalid_rows_appended_after_processed_rows() -> None:
    errors = [
        RowError(row_number=5, review_id="R299", reason="star_rating must be 1-5"),
        RowError(row_number=7, review_id=None, reason="review_text: required"),
    ]
    rows = _rows(_write([_success(), _failed()], invalid_rows=errors), RESPONSE_SHEET_NAME)
    assert [r["Review ID"] for r in rows] == ["R201", "R209", "R299", None]
    assert rows[2]["Error Details"] == "Invalid input row 5: star_rating must be 1-5"
    assert rows[3]["Error Details"] == "Invalid input row 7: review_text: required"
    assert rows[2]["Approval Status"] is None
    notes = _rows(_write([_success(), _failed()], invalid_rows=errors), NOTES_SHEET_NAME)
    assert len(notes) == 2


def test_store_check_skipped_shown_in_notes() -> None:
    notes = _rows(_write([_success(store_check_skipped=True)]), NOTES_SHEET_NAME)[0]
    assert notes["Store Check Skipped"] == "Yes"
    failed_notes = _rows(_write([_failed()]), NOTES_SHEET_NAME)[0]
    assert failed_notes["Store Check Skipped"] is None
    assert failed_notes["Response ID"] is None


def test_writes_to_path_and_rejects_unknown_review(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "out.xlsx"
    batch = ResponseBatchResult.from_results([_success()])
    write_response_excel(target, batch, [_review("R201")])
    assert target.exists()
    with pytest.raises(ValueError, match="Missing ReviewInput"):
        write_response_excel(tmp_path / "x.xlsx", batch, [_review("OTHER")])
