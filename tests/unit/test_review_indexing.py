import pytest

from core.excel import ReadResult as ExcelReadResult
from core.excel import RowError as ExcelRowError
from core.reviews import index_reviews_by_id
from core.schemas import ReadResult, ReviewInput, RowError


def _make_review(review_id: str) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Great food.",
        star_rating=5,
    )


def test_index_reviews_by_id_empty_and_preserves_mapping() -> None:
    assert index_reviews_by_id([]) == {}
    r1 = _make_review("R1")
    r2 = _make_review("R2")
    indexed = index_reviews_by_id([r1, r2])
    assert list(indexed.keys()) == ["R1", "R2"]
    assert indexed["R1"] is r1
    assert indexed["R2"] is r2


def test_index_reviews_by_id_rejects_duplicates_with_context() -> None:
    with pytest.raises(ValueError, match="Duplicate review_id in reviews: R1"):
        index_reviews_by_id([_make_review("R1"), _make_review("R1")])

    with pytest.raises(ValueError, match="Duplicate review_id in upsert batch: R1"):
        index_reviews_by_id([_make_review("R1"), _make_review("R1")], context="upsert batch")


def test_excel_row_contracts_exported_from_both_schemas_and_excel() -> None:
    assert RowError is ExcelRowError
    assert ReadResult is ExcelReadResult

