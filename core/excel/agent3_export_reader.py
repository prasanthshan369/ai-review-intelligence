"""Read a v2 Agent 3 export workbook (Sheet 1 + Sheet 2) back into domain models."""

import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from zipfile import BadZipFile

import openpyxl  # type: ignore[import-untyped]
from openpyxl.utils.exceptions import InvalidFileException  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.excel.reader import (
    ExcelFormatError,
    _cell_value,
    _is_blank,
    _normalize_header,
    _optional_str,
    read_reviews_excel,
)
from core.schemas.analysis import AttributeSentiment, ReviewAnalysis
from core.schemas.enums import RowStatus, Sentiment
from core.schemas.excel_rows import (
    SHEET1_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
    SHEET2_NAME,
    RowError,
)
from core.schemas.output import Agent3Output
from core.schemas.review import ReviewInput


class Agent3ExportReadResult(BaseModel):
    """Parsed reviews, Agent 3 outputs, per-row errors, and warnings from an Agent 3 export."""

    model_config = ConfigDict(extra="forbid")

    reviews: list[ReviewInput]
    outputs: list[Agent3Output]
    errors: list[RowError] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _split_semicolon_list(value: object) -> list[str]:
    text = _optional_str(value)
    if text is None:
        return []
    return [part.strip() for part in text.split("; ") if part.strip()]


def _parse_processing_date(value: object) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    text = _optional_str(value)
    if text is None:
        raise ValueError("Processing Date is required")
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid Processing Date: {text}") from exc
    return parsed.astimezone(UTC) if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _parse_float(value: object, field_name: str) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field_name} is required")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{field_name} is required")
        try:
            return float(cleaned)
        except ValueError as exc:
            raise ValueError(f"{field_name} must be a number") from exc
    raise ValueError(f"{field_name} must be a number")


def _build_column_index(
    header_row: tuple[object, ...], required_columns: list[str], sheet_name: str
) -> dict[str, int]:
    col_map: dict[str, int] = {}
    for idx, cell in enumerate(header_row):
        if _is_blank(cell):
            continue
        col_map[_normalize_header(cell)] = idx

    missing = [col for col in required_columns if _normalize_header(col) not in col_map]
    if missing:
        raise ExcelFormatError(
            f"Sheet '{sheet_name}' is missing required column(s): {', '.join(missing)}",
            missing_columns=missing,
        )
    return col_map


def _cell(row: tuple[object, ...], col_map: dict[str, int], header: str) -> object:
    return _cell_value(row, col_map, _normalize_header(header))


def _parse_sheet2_attributes(
    sheet2: object,
    valid_review_ids: set[str],
) -> tuple[dict[str, list[AttributeSentiment]], list[RowError]]:
    rows_iter = sheet2.iter_rows(values_only=True)  # type: ignore[attr-defined]
    try:
        header_row = tuple(next(rows_iter))
    except StopIteration as exc:
        raise ExcelFormatError(f"Sheet '{SHEET2_NAME}' has no header row") from exc

    col_map = _build_column_index(header_row, SHEET2_COLUMNS, SHEET2_NAME)
    attrs_by_review: dict[str, list[AttributeSentiment]] = defaultdict(list)
    errors: list[RowError] = []

    for row_number, raw_row in enumerate(rows_iter, start=2):
        row = tuple(raw_row)
        if all(_is_blank(cell) for cell in row):
            continue

        review_id = _optional_str(_cell(row, col_map, "Review ID"))
        if review_id is None:
            errors.append(
                RowError(
                    row_number=row_number,
                    review_id=None,
                    reason="Sheet 2: Review ID is required",
                )
            )
            continue
        if review_id not in valid_review_ids:
            errors.append(
                RowError(
                    row_number=row_number,
                    review_id=review_id,
                    reason=f"Sheet 2 Review ID '{review_id}' not found in Sheet 1",
                )
            )
            continue

        try:
            confidence = _parse_float(
                _cell(row, col_map, "Sentiment Confidence"), "Sentiment Confidence"
            )
            attr = AttributeSentiment(
                attribute_id=_optional_str(_cell(row, col_map, "Attribute ID")) or "",
                attribute=_optional_str(_cell(row, col_map, "Attribute")) or "",
                parent_attribute=_optional_str(_cell(row, col_map, "Parent Attribute")),
                attribute_category=_optional_str(_cell(row, col_map, "Attribute Category")) or "",
                sentiment=Sentiment(_optional_str(_cell(row, col_map, "Sentiment")) or ""),
                confidence=confidence,
                customer_feedback=_optional_str(_cell(row, col_map, "Customer Feedback")) or "",
                evidence=_optional_str(_cell(row, col_map, "Evidence / Review Text")) or "",
                recommended_improvement_area=_optional_str(
                    _cell(row, col_map, "Recommended Improvement Area")
                ),
            )
            attrs_by_review[review_id].append(attr)
        except (ValidationError, ValueError) as exc:
            errors.append(
                RowError(
                    row_number=row_number,
                    review_id=review_id,
                    reason=f"Sheet 2 invalid attribute row: {exc}",
                )
            )

    return attrs_by_review, errors


def _parse_sheet1_analysis_row(
    row: tuple[object, ...],
    col_map: dict[str, int],
    review_id: str,
    attributes: list[AttributeSentiment],
) -> Agent3Output:
    ai_analysis = _optional_str(_cell(row, col_map, "AI Analysis")) or ""
    processing_date = _parse_processing_date(_cell(row, col_map, "Processing Date"))

    if ai_analysis.startswith("Analysis failed"):
        return Agent3Output(
            review_id=review_id,
            status=RowStatus.Failed,
            analysis=None,
            attributes=[],
            processing_date=processing_date,
            error=ai_analysis,
        )

    overall_sentiment = Sentiment(_optional_str(_cell(row, col_map, "Overall Sentiment")) or "")
    overall_confidence = _parse_float(
        _cell(row, col_map, "Overall Sentiment Score"), "Overall Sentiment Score"
    )
    analysis = ReviewAnalysis(
        overall_sentiment=overall_sentiment,
        overall_confidence=overall_confidence,
        customer_experience=_optional_str(_cell(row, col_map, "Customer Experience")) or "",
        key_topics=_split_semicolon_list(_cell(row, col_map, "Key Topics")),
        positive_aspects=_split_semicolon_list(_cell(row, col_map, "Positive Aspects")),
        negative_aspects=_split_semicolon_list(_cell(row, col_map, "Negative Aspects")),
        complaint_categories=_split_semicolon_list(_cell(row, col_map, "Complaint Category")),
        customer_intent=_optional_str(_cell(row, col_map, "Customer Intent")) or "",
        ai_analysis=ai_analysis,
    )
    improvement_areas = [
        attr.recommended_improvement_area
        for attr in attributes
        if attr.recommended_improvement_area
    ]
    return Agent3Output(
        review_id=review_id,
        status=RowStatus.Success,
        analysis=analysis,
        attributes=attributes,
        recommended_improvement_areas=improvement_areas,
        processing_date=processing_date,
    )


def read_agent3_export(path: str | Path) -> Agent3ExportReadResult:
    """Read an Agent 3 v2 export workbook into `ReviewInput` and `Agent3Output` lists."""
    file_path = Path(path)
    review_read = read_reviews_excel(file_path, sheet_name=SHEET1_NAME)
    valid_reviews_by_id = {r.review_id: r for r in review_read.reviews}
    errors: list[RowError] = list(review_read.errors)

    try:
        workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    except (OSError, InvalidFileException, BadZipFile, ValueError, ET.ParseError) as exc:
        raise ExcelFormatError(f"Unable to read Excel file '{file_path}': {exc}") from exc

    try:
        if SHEET1_NAME not in workbook.sheetnames or SHEET2_NAME not in workbook.sheetnames:
            missing = [s for s in (SHEET1_NAME, SHEET2_NAME) if s not in workbook.sheetnames]
            raise ExcelFormatError(f"Missing worksheet(s): {', '.join(missing)}")

        sheet1 = workbook[SHEET1_NAME]
        sheet2 = workbook[SHEET2_NAME]

        attrs_by_review, sheet2_errors = _parse_sheet2_attributes(
            sheet2, set(valid_reviews_by_id.keys())
        )
        errors.extend(sheet2_errors)

        rows_iter = sheet1.iter_rows(values_only=True)
        try:
            header_row = tuple(next(rows_iter))
        except StopIteration as exc:
            raise ExcelFormatError(f"Sheet '{SHEET1_NAME}' has no header row") from exc
        col_map = _build_column_index(header_row, SHEET1_COLUMNS, SHEET1_NAME)

        outputs_by_id: dict[str, Agent3Output] = {}
        for row_number, raw_row in enumerate(rows_iter, start=2):
            row = tuple(raw_row)
            if all(_is_blank(cell) for cell in row):
                continue
            review_id = _optional_str(_cell(row, col_map, "Review ID"))
            if review_id is None or review_id not in valid_reviews_by_id:
                continue
            if review_id in outputs_by_id:
                continue

            try:
                outputs_by_id[review_id] = _parse_sheet1_analysis_row(
                    row,
                    col_map,
                    review_id,
                    attrs_by_review.get(review_id, []),
                )
            except (ValidationError, ValueError) as exc:
                errors.append(
                    RowError(
                        row_number=row_number,
                        review_id=review_id,
                        reason=f"Invalid Agent 3 analysis row: {exc}",
                    )
                )

        valid_reviews = [r for r in review_read.reviews if r.review_id in outputs_by_id]
        outputs = [outputs_by_id[r.review_id] for r in valid_reviews]
        return Agent3ExportReadResult(
            reviews=valid_reviews,
            outputs=outputs,
            errors=errors,
            warnings=list(review_read.warnings),
        )
    finally:
        workbook.close()

