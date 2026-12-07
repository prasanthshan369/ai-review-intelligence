import asyncio

import pytest

from api.services.review_intelligence_uploads import (
    ExcelUploadTooLargeError,
    find_duplicate_review_ids,
    parse_uploaded_excel,
    read_upload_bounded,
)
from core.excel import ExcelFormatError
from core.schemas import ReviewInput


class _ChunkedFile:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = list(chunks)

    async def read(self, size: int = -1) -> bytes:
        if not self._chunks:
            return b""
        return self._chunks.pop(0)


def _sample_review(review_id: str) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Great food.",
        star_rating=5,
    )


def test_read_upload_bounded_accepts_within_limit_and_rejects_oversize() -> None:
    ok_data = asyncio.run(read_upload_bounded(_ChunkedFile([b"ab", b"cd"]), max_bytes=4))
    assert ok_data == b"abcd"

    with pytest.raises(ExcelUploadTooLargeError, match="5 MB"):
        asyncio.run(read_upload_bounded(_ChunkedFile([b"abc", b"de"]), max_bytes=4))


def test_parse_uploaded_excel_sanitizes_temp_path() -> None:
    with pytest.raises(ExcelFormatError) as exc_info:
        parse_uploaded_excel(b"not-an-xlsx-archive", "bad_upload.xlsx")

    message = str(exc_info.value)
    assert "bad_upload.xlsx" in message
    assert "/tmp" not in message


def test_find_duplicate_review_ids_preserves_first_duplicate_order() -> None:
    reviews = [
        _sample_review("R1"),
        _sample_review("R2"),
        _sample_review("R2"),
        _sample_review("R1"),
        _sample_review("R2"),
    ]
    assert find_duplicate_review_ids(reviews) == ["R2", "R1"]

