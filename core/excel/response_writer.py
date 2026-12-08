"""Agent 4 Excel output: the PDF "Review Responses" sheet plus a reviewer notes sheet."""

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import IO

import openpyxl  # type: ignore[import-untyped]

from core.excel.sheets import resolve_output_target, write_sheet
from core.reviews import index_reviews_by_id
from core.schemas.excel_rows import (
    RESPONSE_OUTPUT_COLUMNS,
    RESPONSE_SHEET_NAME,
    ResponseOutputRow,
    RowError,
)
from core.schemas.response import GuardrailFinding, ResponseBatchResult, ResponseOutput
from core.schemas.review import ReviewInput

# Extra sheet, not a PDF column set: it explains each reply to the human reviewer.
NOTES_SHEET_NAME = "Review Notes"
NOTES_COLUMNS = [
    "Review ID",
    "Response ID",
    "Attempts",
    "Contextual Relevance",
    "Max Similarity",
    "Store Max Similarity",
    "Store Check Skipped",
    "Low Uniqueness",
    "Guardrail Findings",
    "Approval Required",
    "Manual Review Reasons",
    "Auto Approved",
]


def _format_published_date(value: datetime | None) -> str | None:
    if value is None:
        return None
    utc_value = value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return utc_value.strftime("%Y-%m-%d %H:%M")


def _format_finding(finding: GuardrailFinding) -> str:
    return f"{finding.category.value} ({finding.source}): {finding.reason}"


def _yes_no(value: bool) -> str:
    return "Yes" if value else "No"


def _response_row(output: ResponseOutput) -> list[object]:
    row = ResponseOutputRow.model_validate(
        {
            "review_id": output.review_id,
            "business_name": output.business_name,
            "review_sentiment": output.review_sentiment.value if output.review_sentiment else None,
            "generated_response": output.reply.generated_response if output.reply else None,
            "response_uniqueness_score": (
                round(output.uniqueness.uniqueness_score, 4) if output.uniqueness else None
            ),
            "language": output.reply.response_language if output.reply else None,
            "guardrail_status": output.guardrail_status.value if output.guardrail_status else None,
            "approval_status": output.approval_status.value,
            "publishing_status": output.publishing_status.value,
            "published_date": _format_published_date(output.published_at),
            "error_details": output.error_details,
        }
    ).model_dump(by_alias=True)
    return [row[column] for column in RESPONSE_OUTPUT_COLUMNS]


def _invalid_row(error: RowError) -> list[object]:
    row = ResponseOutputRow.model_validate(
        {
            "review_id": error.review_id,
            "error_details": f"Invalid input row {error.row_number}: {error.reason}",
        }
    ).model_dump(by_alias=True)
    return [row[column] for column in RESPONSE_OUTPUT_COLUMNS]


def _notes_row(output: ResponseOutput) -> list[object]:
    uniqueness = output.uniqueness
    return [
        output.review_id,
        str(output.response_id) if output.response_id else None,
        output.attempts,
        round(output.reply.contextual_relevance, 2) if output.reply else None,
        round(uniqueness.max_similarity, 4) if uniqueness else None,
        round(uniqueness.store_max_similarity, 4) if uniqueness else None,
        None if uniqueness is None else _yes_no(output.store_check_skipped),
        _yes_no(output.low_uniqueness),
        "; ".join(_format_finding(f) for f in output.guardrail_findings) or None,
        _yes_no(output.approval_required),
        "; ".join(output.manual_review_reasons) or None,
        _yes_no(output.auto_approved),
    ]


def write_response_excel(
    target: str | Path | IO[bytes],
    results: ResponseBatchResult,
    reviews: Sequence[ReviewInput],
    *,
    invalid_rows: Sequence[RowError] = (),
) -> None:
    """Write `Review Responses` (exact PDF columns, input order) and `Review Notes`.

    Invalid input rows are appended after the processed rows so every uploaded row
    is accounted for in the output.
    """
    reviews_by_id = index_reviews_by_id(reviews)
    for output in results.results:
        if output.review_id not in reviews_by_id:
            raise ValueError(f"Missing ReviewInput for review_id: {output.review_id}")

    response_rows = [_response_row(output) for output in results.results]
    response_rows.extend(_invalid_row(error) for error in invalid_rows)
    notes_rows = [_notes_row(output) for output in results.results]
    resolved = resolve_output_target(target)

    workbook = openpyxl.Workbook()
    try:
        sheet = workbook.active
        sheet.title = RESPONSE_SHEET_NAME
        write_sheet(sheet, RESPONSE_OUTPUT_COLUMNS, response_rows)
        write_sheet(workbook.create_sheet(title=NOTES_SHEET_NAME), NOTES_COLUMNS, notes_rows)
        workbook.save(resolved)
    finally:
        workbook.close()
