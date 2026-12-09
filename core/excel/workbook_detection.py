"""Detect whether an uploaded Excel workbook is an Agent 3 export, raw reviews, or invalid."""

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Literal
from zipfile import BadZipFile

import openpyxl  # type: ignore[import-untyped]
from openpyxl.utils.exceptions import InvalidFileException  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field

from core.excel.reader import (
    _HEADER_TO_FIELD,
    _REQUIRED_FIELDS,
    ExcelFormatError,
    _is_blank,
    _map_headers,
    _normalize_header,
)
from core.excel.writer import AGENT3_EXPORT_FORMAT, AGENT3_EXPORT_VERSION
from core.schemas.excel_rows import (
    SHEET1_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
    SHEET2_NAME,
)

WorkbookKind = Literal["agent3_export", "raw_reviews", "invalid"]

OLD_EXPORT_V1_REASON = (
    "This Agent 3 file is from an older version. "
    "Re-download it from the results page, or upload the original review Excel."
)

# Extra columns required on Sheet 1 v2 beyond the 13 PDF columns (Brand Name falls back).
_V2_REQUIRED_EXTRA_FIELDS: tuple[tuple[str, str], ...] = (
    ("review_text", "Review Text"),
    ("star_rating", "Star Rating"),
)


class DetectionResult(BaseModel):
    """Structured result of inspecting an Excel workbook's format and headers."""

    model_config = ConfigDict(extra="forbid")

    kind: WorkbookKind
    version: str | None = None
    sheets: list[str] = Field(default_factory=list)
    missing_columns: list[str] = Field(default_factory=list)
    reason: str | None = None


def _read_header_row(sheet: Any) -> tuple[object, ...] | None:
    try:
        return tuple(next(sheet.iter_rows(values_only=True)))
    except StopIteration:
        return None


def _read_custom_props(workbook: Any) -> dict[str, str]:
    custom_props = getattr(workbook, "custom_doc_props", None)
    if custom_props is None:
        return {}
    props: dict[str, str] = {}
    for prop in getattr(custom_props, "props", ()):
        name = getattr(prop, "name", None)
        value = getattr(prop, "value", None)
        if isinstance(name, str) and value is not None:
            props[name] = str(value)
    return props


def _missing_exact_headers(
    header_row: tuple[object, ...] | None, expected: list[str]
) -> list[str]:
    if header_row is None:
        return list(expected)
    present = {_normalize_header(cell) for cell in header_row if not _is_blank(cell)}
    return [col for col in expected if _normalize_header(col) not in present]


def _missing_v2_extras(header_row: tuple[object, ...] | None) -> list[str]:
    if header_row is None:
        return [label for _, label in _V2_REQUIRED_EXTRA_FIELDS]
    present_fields: set[str] = set()
    for cell in header_row:
        if _is_blank(cell):
            continue
        mapped = _HEADER_TO_FIELD.get(_normalize_header(cell))
        if mapped is not None:
            present_fields.add(mapped)
    return [label for field, label in _V2_REQUIRED_EXTRA_FIELDS if field not in present_fields]


def _validate_agent3_export_structure(
    workbook: Any,
    sheets: list[str],
    *,
    declared_version: str | None,
) -> DetectionResult:
    if SHEET1_NAME not in sheets or SHEET2_NAME not in sheets:
        missing_sheets = [s for s in (SHEET1_NAME, SHEET2_NAME) if s not in sheets]
        return DetectionResult(
            kind="invalid",
            version=declared_version,
            sheets=sheets,
            reason=f"Agent 3 export is missing required sheet(s): {', '.join(missing_sheets)}",
        )

    s1_headers = _read_header_row(workbook[SHEET1_NAME])
    s2_headers = _read_header_row(workbook[SHEET2_NAME])

    missing_s1 = _missing_exact_headers(s1_headers, SHEET1_COLUMNS)
    if missing_s1:
        return DetectionResult(
            kind="invalid",
            version=declared_version,
            sheets=sheets,
            missing_columns=missing_s1,
            reason=f"Sheet '{SHEET1_NAME}' is missing required column(s): {', '.join(missing_s1)}",
        )

    missing_s2 = _missing_exact_headers(s2_headers, SHEET2_COLUMNS)
    if missing_s2:
        return DetectionResult(
            kind="invalid",
            version=declared_version,
            sheets=sheets,
            missing_columns=missing_s2,
            reason=f"Sheet '{SHEET2_NAME}' is missing required column(s): {', '.join(missing_s2)}",
        )

    missing_extras = _missing_v2_extras(s1_headers)
    if declared_version == "1" or (declared_version is None and missing_extras):
        return DetectionResult(
            kind="invalid",
            version="1",
            sheets=sheets,
            missing_columns=missing_extras,
            reason=OLD_EXPORT_V1_REASON,
        )

    if declared_version is not None and declared_version != AGENT3_EXPORT_VERSION:
        return DetectionResult(
            kind="invalid",
            version=declared_version,
            sheets=sheets,
            reason=f"Unsupported Agent 3 export version '{declared_version}'",
        )

    if missing_extras:
        return DetectionResult(
            kind="invalid",
            version=declared_version or AGENT3_EXPORT_VERSION,
            sheets=sheets,
            missing_columns=missing_extras,
            reason=(
                f"Agent 3 export is missing required review column(s): "
                f"{', '.join(missing_extras)}"
            ),
        )

    return DetectionResult(
        kind="agent3_export",
        version=AGENT3_EXPORT_VERSION,
        sheets=sheets,
    )


def _validate_raw_reviews(workbook: Any, sheets: list[str]) -> DetectionResult:
    active = workbook.active
    if active is None:
        return DetectionResult(
            kind="invalid",
            sheets=sheets,
            reason="Workbook contains no active worksheet",
        )
    header_row = _read_header_row(active)
    if header_row is None:
        return DetectionResult(
            kind="invalid",
            sheets=sheets,
            missing_columns=[label for _, label in _REQUIRED_FIELDS],
            reason="Excel worksheet has no header row",
        )
    try:
        _map_headers(header_row)
    except ExcelFormatError as exc:
        return DetectionResult(
            kind="invalid",
            sheets=sheets,
            missing_columns=exc.missing_columns,
            reason=str(exc),
        )
    return DetectionResult(kind="raw_reviews", sheets=sheets)


def detect_workbook(path: str | Path) -> DetectionResult:
    """Detect whether `path` is an Agent 3 export (v2), raw reviews, or invalid.

    Never inspects the filename; relies only on workbook properties, sheet names, and headers.
    """
    file_path = Path(path)
    try:
        workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    except (OSError, InvalidFileException, BadZipFile, ValueError, ET.ParseError) as exc:
        return DetectionResult(
            kind="invalid",
            reason=f"Unable to read Excel file: {exc}",
        )

    try:
        try:
            sheets = list(workbook.sheetnames)
            props = _read_custom_props(workbook)

            if "ari_format" in props:
                fmt = props["ari_format"]
                version = props.get("ari_format_version")
                if fmt != AGENT3_EXPORT_FORMAT:
                    return DetectionResult(
                        kind="invalid",
                        version=version,
                        sheets=sheets,
                        reason=f"Unsupported workbook format marker '{fmt}'",
                    )
                return _validate_agent3_export_structure(
                    workbook, sheets, declared_version=version
                )

            if SHEET1_NAME in sheets and SHEET2_NAME in sheets:
                return _validate_agent3_export_structure(
                    workbook, sheets, declared_version=None
                )

            return _validate_raw_reviews(workbook, sheets)
        except (ET.ParseError, BadZipFile) as exc:
            return DetectionResult(
                kind="invalid",
                reason=f"Unable to read Excel file: {exc}",
            )
    finally:
        workbook.close()
