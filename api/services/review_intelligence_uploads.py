import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from core.excel import ExcelFormatError, ReadResult, read_reviews_excel
from core.schemas import ReviewInput

MAX_EXCEL_BYTES = 5 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 64 * 1024


class ExcelUploadTooLargeError(ValueError):
    """Raised when an uploaded `.xlsx` file exceeds `MAX_EXCEL_BYTES`."""


class ExcelUploadTooManyRowsError(ValueError):
    """Raised when an uploaded `.xlsx` file exceeds `max_upload_rows`."""


class AsyncReadableFile(Protocol):
    """Minimal async upload interface needed for bounded chunk reading."""

    async def read(self, size: int = -1) -> bytes: ...


async def read_upload_bounded(
    file: AsyncReadableFile,
    max_bytes: int = MAX_EXCEL_BYTES,
) -> bytes:
    """Read an uploaded binary file in chunks without exceeding `max_bytes`."""
    chunks: list[bytes] = []
    total_bytes = 0
    while chunk := await file.read(UPLOAD_CHUNK_BYTES):
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            raise ExcelUploadTooLargeError("Excel file exceeds 5 MB limit")
        chunks.append(chunk)
    return b"".join(chunks)


def parse_uploaded_excel(content: bytes, display_name: str) -> ReadResult:
    """Parse uploaded `.xlsx` bytes via temp file and redact internal server paths."""
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp_file:
            tmp_file.write(content)
            tmp_path = Path(tmp_file.name)
        return read_reviews_excel(tmp_path)
    except ExcelFormatError as exc:
        # Avoid leaking internal server temp paths in client error responses.
        sanitized_detail = str(exc).replace(str(tmp_path), display_name) if tmp_path else str(exc)
        raise ExcelFormatError(sanitized_detail) from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def find_duplicate_review_ids(reviews: Sequence[ReviewInput]) -> list[str]:
    """Return unique duplicated `review_id` values in input appearance order."""
    seen: set[str] = set()
    duplicates: list[str] = []
    for review in reviews:
        if review.review_id in seen and review.review_id not in duplicates:
            duplicates.append(review.review_id)
        seen.add(review.review_id)
    return duplicates


def enforce_upload_row_limit(reviews: Sequence[ReviewInput], max_rows: int) -> None:
    """Reject oversized review batches to protect LLM quota and memory."""
    if len(reviews) > max_rows:
        raise ExcelUploadTooManyRowsError(
            f"Excel file contains {len(reviews)} reviews, exceeding the {max_rows} review limit"
        )

