import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from zipfile import BadZipFile

import openpyxl  # type: ignore[import-untyped]
from openpyxl.utils.exceptions import InvalidFileException  # type: ignore[import-untyped]
from pydantic import ValidationError

from core.reviews import (
    compute_content_fingerprint,
    compute_location_key,
    fingerprint_review_id,
)
from core.schemas.excel_rows import ReadResult, RowError
from core.schemas.review import ReviewInput


class ExcelFormatError(Exception):
    """Raised when an input Excel file is unreadable or missing required columns."""

    def __init__(self, message: str, *, missing_columns: list[str] | None = None) -> None:
        super().__init__(message)
        self.missing_columns: list[str] = list(missing_columns) if missing_columns else []


_HEADER_TO_FIELD: dict[str, str] = {
    "reviewid": "review_id",
    "gbplocationid": "gbp_location_id",
    "locationid": "gbp_location_id",
    "gbpid": "gbp_location_id",
    "businessname": "business_name",
    "business": "business_name",
    "locationname": "business_name",
    "brandname": "brand_name",
    "brand": "brand_name",
    "businesscategory": "business_category",
    "category": "business_category",
    "reviewtext": "review_text",
    "review": "review_text",
    "comment": "review_text",
    "comments": "review_text",
    "reviewcomment": "review_text",
    "starrating": "star_rating",
    "rating": "star_rating",
    "stars": "star_rating",
    "reviewrating": "star_rating",
    "reviewername": "reviewer_name",
    "reviewer": "reviewer_name",
    "customername": "reviewer_name",
    "reviewdate": "review_date",
    "date": "review_date",
    "businessdescription": "business_description",
}

_REQUIRED_FIELDS: tuple[tuple[str, str], ...] = (
    ("review_id", "Review ID"),
    ("business_name", "Business Name"),
    ("business_category", "Business Category"),
    ("review_text", "Review Text"),
    ("star_rating", "Star Rating"),
)


def _normalize_header(raw: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(raw).lower())


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _optional_str(value: object) -> str | None:
    if _is_blank(value):
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _required_str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _parse_star_rating(value: object) -> int:
    if value is None or isinstance(value, bool):
        raise ValueError("star_rating is required")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError("star_rating must be a whole integer")
        return int(value)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("star_rating is required")
        try:
            return int(cleaned)
        except ValueError:
            try:
                parsed_float = float(cleaned)
            except ValueError as exc:
                raise ValueError("star_rating must be an integer between 1 and 5") from exc
            if not parsed_float.is_integer():
                raise ValueError("star_rating must be a whole integer") from None
            return int(parsed_float)
    raise ValueError("star_rating must be an integer between 1 and 5")


def _parse_review_date(value: object) -> date | None:
    if _is_blank(value):
        return None
    # Check datetime before date because datetime is a subclass of date in Python.
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        try:
            return date.fromisoformat(cleaned)
        except ValueError:
            try:
                return datetime.fromisoformat(cleaned).date()
            except ValueError as exc:
                raise ValueError(
                    "review_date must be an Excel date or ISO date string (YYYY-MM-DD)"
                ) from exc
    raise ValueError("review_date must be an Excel date or ISO date string")


def _format_validation_error(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err["loc"]) or "row"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def _sanitize_reason(reason: str, raw_review_text: object) -> str:
    if isinstance(raw_review_text, str) and raw_review_text.strip():
        return reason.replace(raw_review_text.strip(), "[REDACTED]")
    return reason


def _map_headers(header_row: tuple[object, ...]) -> dict[str, int]:
    column_map: dict[str, int] = {}
    for idx, cell in enumerate(header_row):
        if _is_blank(cell):
            continue
        normalized = _normalize_header(cell)
        field_name = _HEADER_TO_FIELD.get(normalized)
        if field_name is None:
            continue
        if field_name in column_map:
            raise ExcelFormatError(f"Duplicate column mapped to '{field_name}'")
        column_map[field_name] = idx

    missing = [label for field, label in _REQUIRED_FIELDS if field not in column_map]
    if missing:
        raise ExcelFormatError(
            f"Missing required column(s): {', '.join(missing)}",
            missing_columns=missing,
        )
    return column_map


def _cell_value(row: tuple[object, ...], column_map: dict[str, int], field_name: str) -> object:
    col_idx = column_map.get(field_name)
    if col_idx is None or col_idx >= len(row):
        return None
    return row[col_idx]


def _parse_review_row(
    row_number: int,
    row: tuple[object, ...],
    column_map: dict[str, int],
) -> tuple[ReviewInput, bool] | RowError:
    raw_review_id = _optional_str(_cell_value(row, column_map, "review_id"))
    raw_review_text = _cell_value(row, column_map, "review_text")

    try:
        star_rating = _parse_star_rating(_cell_value(row, column_map, "star_rating"))
        review_date = _parse_review_date(_cell_value(row, column_map, "review_date"))
        business_name = _required_str(_cell_value(row, column_map, "business_name"))
        raw_brand = _optional_str(_cell_value(row, column_map, "brand_name"))
        used_brand_fallback = raw_brand is None
        brand_name = raw_brand if raw_brand is not None else business_name
        gbp_location_id = _optional_str(_cell_value(row, column_map, "gbp_location_id"))
        reviewer_name = _optional_str(_cell_value(row, column_map, "reviewer_name"))
        review_text = _required_str(raw_review_text)

        resolved_review_id = raw_review_id
        if resolved_review_id is None:
            location_key = compute_location_key(gbp_location_id, brand_name, business_name)
            fp = compute_content_fingerprint(
                location_key=location_key,
                review_text=review_text,
                star_rating=star_rating,
                reviewer_name=reviewer_name,
                review_date=review_date,
            )
            resolved_review_id = fingerprint_review_id(fp)

        return (
            ReviewInput(
                review_id=resolved_review_id,
                brand_name=brand_name,
                business_name=business_name,
                business_category=_required_str(_cell_value(row, column_map, "business_category")),
                review_text=review_text,
                star_rating=star_rating,
                business_description=_optional_str(
                    _cell_value(row, column_map, "business_description")
                ),
                gbp_location_id=gbp_location_id,
                reviewer_name=reviewer_name,
                review_date=review_date,
            ),
            used_brand_fallback,
        )
    except ValidationError as exc:
        reason = _sanitize_reason(_format_validation_error(exc), raw_review_text)
    except ValueError as exc:
        reason = _sanitize_reason(str(exc), raw_review_text)

    return RowError(row_number=row_number, review_id=raw_review_id, reason=reason)


def _collect_workbook_rows(
    rows_iter: Iterable[tuple[object, ...]],
    column_map: dict[str, int],
) -> ReadResult:
    reviews: list[ReviewInput] = []
    errors: list[RowError] = []
    warnings: list[str] = []
    seen_review_ids: set[str] = set()
    brand_column_missing = "brand_name" not in column_map
    blank_brand_rows = 0

    if brand_column_missing:
        warnings.append(
            "Brand Name column is missing; using Business Name as the fallback brand."
        )

    for row_number, raw_row in enumerate(rows_iter, start=2):
        row = tuple(raw_row)
        if all(_is_blank(cell) for cell in row):
            continue

        parsed = _parse_review_row(row_number, row, column_map)
        if isinstance(parsed, RowError):
            errors.append(parsed)
            continue

        review, used_brand_fallback = parsed
        if review.review_id in seen_review_ids:
            errors.append(
                RowError(
                    row_number=row_number,
                    review_id=review.review_id,
                    reason=f"Duplicate Review ID: {review.review_id}",
                )
            )
            continue

        if used_brand_fallback and not brand_column_missing:
            blank_brand_rows += 1

        seen_review_ids.add(review.review_id)
        reviews.append(review)

    if blank_brand_rows > 0:
        warnings.append(
            f"Brand Name is blank on {blank_brand_rows} row(s); "
            "using Business Name as the fallback brand."
        )

    return ReadResult(reviews=reviews, errors=errors, warnings=warnings)


def read_reviews_excel(path: str | Path, *, sheet_name: str | None = None) -> ReadResult:
    """Read and validate GBP reviews from the given sheet (or active sheet) of an Excel workbook."""
    file_path = Path(path)
    try:
        workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    except (OSError, InvalidFileException, BadZipFile, ValueError, ET.ParseError) as exc:
        raise ExcelFormatError(f"Unable to read Excel file '{file_path}': {exc}") from exc

    try:
        try:
            if sheet_name is not None:
                if sheet_name not in workbook.sheetnames:
                    raise ExcelFormatError(f"Missing worksheet '{sheet_name}'")
                sheet = workbook[sheet_name]
            else:
                sheet = workbook.active
            if sheet is None:
                raise ExcelFormatError("Workbook contains no active worksheet")

            rows_iter = sheet.iter_rows(values_only=True)
            try:
                header_row = next(rows_iter)
            except StopIteration as exc:
                raise ExcelFormatError("Excel worksheet has no header row") from exc

            column_map = _map_headers(tuple(header_row))
            return _collect_workbook_rows(rows_iter, column_map)
        except (ET.ParseError, BadZipFile) as exc:
            raise ExcelFormatError(f"Unable to read Excel file '{file_path}': {exc}") from exc
    finally:
        workbook.close()


__all__ = [
    "ExcelFormatError",
    "ReadResult",
    "RowError",
    "read_reviews_excel",
]
