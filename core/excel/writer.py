from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any

import openpyxl  # type: ignore[import-untyped]
from openpyxl.styles import Font  # type: ignore[import-untyped]
from openpyxl.utils import get_column_letter  # type: ignore[import-untyped]

from core.reviews import index_reviews_by_id
from core.schemas.analysis import AttributeSentiment
from core.schemas.enums import RowStatus
from core.schemas.excel_rows import (
    SHEET1_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
    SHEET2_NAME,
    AttributeSentimentRow,
    ReviewSummaryRow,
)
from core.schemas.output import Agent3Output, BatchAnalysisResponse
from core.schemas.review import ReviewInput

_MIN_COL_WIDTH = 12
_MAX_COL_WIDTH = 50


def _format_processing_date(dt: datetime) -> str:
    utc_dt = dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    return utc_dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def _build_summary_row(result: Agent3Output, review: ReviewInput) -> ReviewSummaryRow:
    processing_str = _format_processing_date(result.processing_date)
    if result.status == RowStatus.Success and result.analysis is not None:
        analysis = result.analysis
        complaint_category = (
            analysis.complaint_categories[0] if analysis.complaint_categories else ""
        )
        return ReviewSummaryRow.model_validate(
            {
                "review_id": result.review_id,
                "business_name": review.business_name,
                "business_category": review.business_category,
                "overall_sentiment": analysis.overall_sentiment.value,
                "overall_sentiment_score": analysis.overall_confidence,
                "customer_experience": analysis.customer_experience,
                "key_topics": "; ".join(analysis.key_topics),
                "positive_aspects": "; ".join(analysis.positive_aspects),
                "negative_aspects": "; ".join(analysis.negative_aspects),
                "customer_intent": analysis.customer_intent,
                "complaint_category": complaint_category,
                "ai_analysis": analysis.ai_analysis,
                "processing_date": processing_str,
            }
        )

    # The assessment PDF defines no row Status column on Sheet 1, so failed rows leave
    # sentiment cells blank and record the failure reason in AI Analysis.
    return ReviewSummaryRow.model_validate(
        {
            "review_id": result.review_id,
            "business_name": review.business_name,
            "business_category": review.business_category,
            "overall_sentiment": None,
            "overall_sentiment_score": None,
            "customer_experience": "",
            "key_topics": "",
            "positive_aspects": "",
            "negative_aspects": "",
            "customer_intent": "",
            "complaint_category": "",
            "ai_analysis": f"Analysis failed: {result.error or 'Unknown error'}",
            "processing_date": processing_str,
        }
    )


def _build_attribute_row(
    review_id: str,
    attr: AttributeSentiment,
    importance: float,
) -> AttributeSentimentRow:
    return AttributeSentimentRow.model_validate(
        {
            "review_id": review_id,
            "attribute": attr.attribute,
            "sentiment": attr.sentiment.value,
            "customer_feedback": attr.customer_feedback,
            "attribute_id": attr.attribute_id,
            "parent_attribute": attr.parent_attribute,
            "attribute_category": attr.attribute_category,
            "sentiment_confidence": attr.confidence,
            "evidence_review_text": attr.evidence,
            "attribute_importance": importance,
            "recommended_improvement_area": attr.recommended_improvement_area,
        }
    )


def _build_sheet_rows(
    reviews_by_id: Mapping[str, ReviewInput],
    batch: BatchAnalysisResponse,
) -> tuple[list[list[object]], list[list[object]]]:
    importance_lookup: dict[tuple[str, str], float] = {
        (item.business_name, item.attribute_id): item.importance
        for item in batch.attribute_importance
    }
    sheet1_rows: list[list[object]] = []
    sheet2_rows: list[list[object]] = []

    for result in batch.results:
        matched_review = reviews_by_id.get(result.review_id)
        if matched_review is None:
            raise ValueError(f"Missing ReviewInput for review_id: {result.review_id}")

        summary_dict = _build_summary_row(result, matched_review).model_dump(by_alias=True)
        sheet1_rows.append([summary_dict[col] for col in SHEET1_COLUMNS])

        if result.status != RowStatus.Success:
            continue

        for attr in result.attributes:
            importance = importance_lookup.get(
                (matched_review.business_name, attr.attribute_id),
                0.0,
            )
            attr_dict = _build_attribute_row(result.review_id, attr, importance).model_dump(
                by_alias=True
            )
            sheet2_rows.append([attr_dict[col] for col in SHEET2_COLUMNS])

    return sheet1_rows, sheet2_rows


def _resolve_output_target(path: str | Path | IO[bytes]) -> Path | IO[bytes]:
    if isinstance(path, (str, Path)):
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        return output_path
    if not callable(getattr(path, "write", None)):
        raise TypeError("path must be a file path or writable binary stream")
    return path


def _write_sheet(
    sheet: Any,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
) -> None:
    header_font = Font(bold=True)
    sheet.append(list(headers))
    for cell in sheet[1]:
        cell.font = header_font
    sheet.freeze_panes = "A2"

    widths = [len(header) for header in headers]
    for row_idx, row in enumerate(rows, start=2):
        for col_idx, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_idx, column=col_idx, value=value)
            if isinstance(value, str):
                # Force literal text type after assignment to block formula injection
                # on strings starting with =, +, -, or @ without altering cell text.
                cell.data_type = "s"
                widths[col_idx - 1] = max(widths[col_idx - 1], len(value))
            elif value is not None:
                widths[col_idx - 1] = max(widths[col_idx - 1], len(str(value)))

    for idx, width in enumerate(widths, start=1):
        bounded = min(max(width + 2, _MIN_COL_WIDTH), _MAX_COL_WIDTH)
        sheet.column_dimensions[get_column_letter(idx)].width = bounded


def write_agent3_excel(
    path: str | Path | IO[bytes],
    reviews: Sequence[ReviewInput],
    batch: BatchAnalysisResponse,
) -> None:
    """Write Agent 3 Sheet 1 (`Review Summary`) and Sheet 2 (`Attribute-Level Sentiment`)."""
    reviews_by_id = index_reviews_by_id(reviews)
    sheet1_rows, sheet2_rows = _build_sheet_rows(reviews_by_id, batch)
    target = _resolve_output_target(path)

    workbook = openpyxl.Workbook()
    try:
        sheet1 = workbook.active
        sheet1.title = SHEET1_NAME
        _write_sheet(sheet1, SHEET1_COLUMNS, sheet1_rows)

        sheet2 = workbook.create_sheet(title=SHEET2_NAME)
        _write_sheet(sheet2, SHEET2_COLUMNS, sheet2_rows)

        workbook.save(target)
    finally:
        workbook.close()
