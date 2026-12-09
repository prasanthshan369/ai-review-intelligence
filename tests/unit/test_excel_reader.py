import zipfile
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

import openpyxl  # type: ignore[import-untyped]
import pytest

from core.excel import ExcelFormatError, ReadResult, read_reviews_excel


def _write_workbook(path: Path, headers: list[object], rows: list[list[object]]) -> Path:
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.append(headers)
        for row in rows:
            ws.append(row)
        wb.save(path)
    finally:
        wb.close()
    return path


def test_read_valid_excel_with_optional_fields_and_dates(tmp_path: Path) -> None:
    xlsx = _write_workbook(
        tmp_path / "valid.xlsx",
        [
            "Review ID",
            "GBP Location ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
            "Reviewer Name",
            "Review Date",
            "Business Description",
        ],
        [
            [
                "R101",
                "loc_1",
                "CarePlus Adyar",
                "CarePlus",
                "Hospital / Healthcare",
                "Polite staff, clean clinic.",
                5,
                "Ananya",
                datetime(2026, 12, 1, 9, 30),
                "Outpatient clinic",
            ],
            [
                "R102",
                None,
                "Spice Garden",
                "Spice Garden",
                "Restaurant / Hotel",
                "Great food.",
                4.0,
                None,
                "2026-12-02",
                None,
            ],
        ],
    )

    result = read_reviews_excel(xlsx)

    assert isinstance(result, ReadResult)
    assert result.errors == []
    assert len(result.reviews) == 2

    first, second = result.reviews
    assert first.review_id == "R101"
    assert first.gbp_location_id == "loc_1"
    assert first.review_date == date(2026, 12, 1)
    assert first.business_description == "Outpatient clinic"
    assert second.gbp_location_id is None
    assert second.reviewer_name is None
    assert second.business_description is None
    assert second.star_rating == 4
    assert second.review_date == date(2026, 12, 2)


def test_header_variants_case_and_space_insensitive(tmp_path: Path) -> None:
    xlsx = _write_workbook(
        tmp_path / "variants.xlsx",
        [
            "  review   id ",
            "BUSINESS_NAME",
            "brand name",
            "Business   Category",
            "review_text",
            "  STAR rating ",
        ],
        [
            ["R201", "TrendMart", "TrendMart", "Retail / Shopping", "Nice offers!", "5"],
        ],
    )

    result = read_reviews_excel(xlsx)

    assert result.errors == []
    assert len(result.reviews) == 1
    assert result.reviews[0].review_id == "R201"
    assert result.reviews[0].star_rating == 5


def test_missing_required_column_and_missing_file_raise_format_error(tmp_path: Path) -> None:
    missing_col_xlsx = _write_workbook(
        tmp_path / "missing_col.xlsx",
        ["Review ID", "Business Name", "Brand Name", "Business Category", "Review Text"],
        [["R1", "Shop", "Brand", "Retail", "Good"]],
    )

    with pytest.raises(ExcelFormatError, match="Star Rating"):
        read_reviews_excel(missing_col_xlsx)

    with pytest.raises(ExcelFormatError):
        read_reviews_excel(tmp_path / "does_not_exist.xlsx")


def test_invalid_rows_duplicate_ids_and_empty_rows_handled(tmp_path: Path) -> None:
    secret_invalid_text = "SENSITIVE_BAD_ROW_TEXT_777"
    xlsx = _write_workbook(
        tmp_path / "mixed_rows.xlsx",
        [
            "Review ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
            "Review Date",
        ],
        [
            ["R1", "Branch 1", "Brand", "Retail", "Good store.", 5, "2026-12-01"],
            [None, None, None, None, None, None, None],  # empty row 3 -> skipped
            ["R2", "Branch 1", "Brand", "Retail", secret_invalid_text, 7, "2026-12-01"],  # row 4
            ["R1", "Branch 1", "Brand", "Retail", "Duplicate ID row.", 4, "2026-12-01"],  # row 5
            ["R3", "Branch 1", "Brand", "Retail", "Bad date.", 4, "not-a-date"],  # row 6
            ["R4", "Branch 1", "Brand", "Retail", "Good follow-up.", 4, "2026-12-03"],  # row 7
        ],
    )

    result = read_reviews_excel(xlsx)

    assert [r.review_id for r in result.reviews] == ["R1", "R4"]
    assert len(result.errors) == 3

    err_star, err_dup, err_date = result.errors
    assert err_star.row_number == 4
    assert err_star.review_id == "R2"
    assert secret_invalid_text not in err_star.reason

    assert err_dup.row_number == 5
    assert err_dup.review_id == "R1"
    assert "Duplicate" in err_dup.reason

    assert err_date.row_number == 6
    assert err_date.review_id == "R3"


def test_tamil_and_unicode_preserved_unchanged(tmp_path: Path) -> None:
    tamil_text = "சாப்பாடு ரொம்ப நல்லா இருந்துச்சு, ஆனா பில் ரொம்ப அதிகம்"
    hindi_text = "खाना बहुत स्वादिष्ट था लेकिन सर्विस बहुत धीमी थी।"
    xlsx = _write_workbook(
        tmp_path / "unicode.xlsx",
        [
            "Review ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
        ],
        [
            ["R_TA", "Spice Garden", "Spice Garden", "Restaurant / Hotel", tamil_text, 3],
            ["R_HI", "Spice Garden", "Spice Garden", "Restaurant / Hotel", hindi_text, 3],
        ],
    )

    result = read_reviews_excel(xlsx)

    assert result.errors == []
    assert result.reviews[0].review_text == tamil_text
    assert result.reviews[1].review_text == hindi_text


def _rewrite_zip_sheet_xml(
    src_xlsx: Path,
    dst_xlsx: Path,
    replacer: Callable[[bytes], bytes],
) -> Path:
    with zipfile.ZipFile(src_xlsx, "r") as zin, zipfile.ZipFile(dst_xlsx, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = replacer(data)
            zout.writestr(item, data)
    return dst_xlsx


def test_broken_sheet_xml_raises_excel_format_error(tmp_path: Path) -> None:
    valid_xlsx = _write_workbook(
        tmp_path / "source.xlsx",
        [
            "Review ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
        ],
        [["R1", "Spice Garden", "Spice Garden", "Restaurant / Hotel", "Good food.", 5]],
    )

    broken_header_xml = _rewrite_zip_sheet_xml(
        valid_xlsx,
        tmp_path / "broken_header.xlsx",
        lambda _: b"<worksheet><sheetData><row></worksheet>",
    )
    with pytest.raises(ExcelFormatError, match="Unable to read Excel file"):
        read_reviews_excel(broken_header_xml)

    broken_rows_xml = _rewrite_zip_sheet_xml(
        valid_xlsx,
        tmp_path / "broken_rows.xlsx",
        lambda data: data.replace(b"</sheetData>", b"<row><c></sheetData>"),
    )
    with pytest.raises(ExcelFormatError, match="Unable to read Excel file"):
        read_reviews_excel(broken_rows_xml)


@pytest.mark.parametrize(
    (
        "review_col",
        "rating_col",
        "brand_col",
        "business_col",
        "cat_col",
        "loc_col",
        "rev_col",
        "date_col",
    ),
    [
        ("review", "rating", "brand", "business", "category", "locationid", "reviewer", "date"),
        (
            "Comment",
            "Stars",
            "Brand Name",
            "Location Name",
            "Category",
            "GBP ID",
            "Customer Name",
            "Date",
        ),
        (
            "Comments",
            "Review Rating",
            "Brand",
            "Business Name",
            "Business Category",
            "Location ID",
            "Reviewer",
            "Review Date",
        ),
        (
            "Review_Comment!",
            "Review-Rating",
            "Brand",
            "Business",
            "Category",
            "GBP_ID",
            "Customer-Name",
            "Date",
        ),
    ],
)
def test_header_aliases_and_punctuation_stripping(
    tmp_path: Path,
    review_col: str,
    rating_col: str,
    brand_col: str,
    business_col: str,
    cat_col: str,
    loc_col: str,
    rev_col: str,
    date_col: str,
) -> None:
    xlsx = _write_workbook(
        tmp_path / "aliases.xlsx",
        [
            "Review ID",
            review_col,
            rating_col,
            brand_col,
            business_col,
            cat_col,
            loc_col,
            rev_col,
            date_col,
            "Extra Ignored Column",
        ],
        [
            [
                "R1",
                "Loved the service.",
                5,
                "BrandA",
                "StoreA",
                "Retail / Shopping",
                "loc-1",
                "Priya",
                "2026-12-01",
                "ignored-val",
            ]
        ],
    )
    result = read_reviews_excel(xlsx)
    assert result.errors == []
    assert len(result.reviews) == 1
    rev = result.reviews[0]
    assert rev.review_text == "Loved the service."
    assert rev.star_rating == 5
    assert rev.brand_name == "BrandA"
    assert rev.business_name == "StoreA"
    assert rev.business_category == "Retail / Shopping"
    assert rev.gbp_location_id == "loc-1"
    assert rev.reviewer_name == "Priya"
    assert rev.review_date == date(2026, 12, 1)


def test_brand_name_fallback_when_missing_or_blank(tmp_path: Path) -> None:
    missing_col_xlsx = _write_workbook(
        tmp_path / "no_brand.xlsx",
        ["Review ID", "Business Name", "Business Category", "Review Text", "Star Rating"],
        [["R1", "Spice Garden", "Restaurant / Hotel", "Nice food", 5]],
    )
    res1 = read_reviews_excel(missing_col_xlsx)
    assert res1.errors == []
    assert res1.reviews[0].brand_name == "Spice Garden"
    assert any("Brand Name" in w for w in res1.warnings)

    blank_val_xlsx = _write_workbook(
        tmp_path / "blank_brand.xlsx",
        [
            "Review ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
        ],
        [
            ["R1", "Spice Garden", "", "Restaurant / Hotel", "Nice food", 5],
            ["R2", "Spice Garden", "CustomBrand", "Restaurant / Hotel", "Good tea", 4],
        ],
    )
    res2 = read_reviews_excel(blank_val_xlsx)
    assert res2.errors == []
    assert res2.reviews[0].brand_name == "Spice Garden"
    assert res2.reviews[1].brand_name == "CustomBrand"
    assert any("1 row(s)" in w for w in res2.warnings)


def test_missing_required_columns_lists_all(tmp_path: Path) -> None:
    xlsx = _write_workbook(
        tmp_path / "missing_cols.xlsx",
        ["Review ID", "Business Name"],
        [["R1", "Spice Garden"]],
    )
    with pytest.raises(ExcelFormatError) as exc_info:
        read_reviews_excel(xlsx)
    msg = str(exc_info.value)
    assert "Business Category" in msg
    assert "Review Text" in msg
    assert "Star Rating" in msg
    assert exc_info.value.missing_columns == ["Business Category", "Review Text", "Star Rating"]


