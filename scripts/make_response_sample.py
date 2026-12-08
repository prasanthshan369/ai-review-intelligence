"""Write data/samples/response_sample_input.xlsx: the 9 PDF Agent 4 input columns, 12 reviews."""

from datetime import date
from pathlib import Path

import openpyxl  # type: ignore[import-untyped]
from openpyxl.styles import Font  # type: ignore[import-untyped]
from openpyxl.utils import get_column_letter  # type: ignore[import-untyped]

HEADERS = [
    "Review ID",
    "GBP Location ID",
    "Business Name",
    "Brand Name",
    "Business Category",
    "Review Text",
    "Star Rating",
    "Reviewer Name",
    "Review Date",
]

_CAFE = "ABC Cafe"
_CAFE_CATEGORY = "Restaurant / Hotel"
_REVIEW_DATE = date(2026, 12, 7)
_ANNA_NAGAR = ("locations/abc-cafe-anna-nagar", "ABC Cafe - Anna Nagar")
_ADYAR = ("locations/abc-cafe-adyar", "ABC Cafe - Adyar")
_BANK = "ABC Bank"
_BANK_STORE = ("locations/abc-bank-tnagar", "ABC Bank - T Nagar")


def _cafe(
    review_id: str,
    store: tuple[str | None, str],
    text: str,
    stars: int,
    reviewer: str,
) -> list[object]:
    location_id, business_name = store
    return [
        review_id,
        location_id,
        business_name,
        _CAFE,
        _CAFE_CATEGORY,
        text,
        stars,
        reviewer,
        _REVIEW_DATE,
    ]


SAMPLE_ROWS: list[list[object]] = [
    # PDF Agent 4 section A: five short, similar reviews that must get distinct replies.
    _cafe("R201", _ANNA_NAGAR, "Good", 4, "Priya"),
    _cafe("R202", _ANNA_NAGAR, "Excellent", 5, "Arun"),
    _cafe("R203", _ADYAR, "Good Staff", 5, "Divya"),
    _cafe("R204", _ADYAR, "Nice Service", 4, "Rahul"),
    _cafe("R205", _ANNA_NAGAR, "Very Good Experience", 5, "Sneha"),
    [
        "B101",
        _BANK_STORE[0],
        _BANK_STORE[1],
        _BANK,
        "Banking / Financial Services",
        "You charged me twice for the same transaction. Refund now or I'm going to consumer court!",
        1,
        "Vikram",
        _REVIEW_DATE,
    ],
    _cafe(
        "R206",
        _ADYAR,
        "காபி ரொம்ப மோசமா இருந்துச்சு, சர்வீஸ் ரொம்ப லேட்",
        2,
        "Meena",
    ),
    _cafe(
        "R207",
        _ANNA_NAGAR,
        "WORST SERVICE EVER. WAITED ONE HOUR AND NOBODY CARED!!!",
        1,
        "Karthik",
    ),
    _cafe(
        "R208",
        _ADYAR,
        "My order was wrong and cold. I want a full refund for this order.",
        2,
        "Lakshmi",
    ),
    _cafe(
        "R209",
        _ANNA_NAGAR,
        "Got food poisoning after eating the chicken sandwich, had to see a doctor.",
        1,
        "Suresh",
    ),
    _cafe(
        "R210",
        _ADYAR,
        "Useless idiots at the counter, total rubbish place.",
        1,
        "Ravi",
    ),
    # Blank GBP Location ID: the store-level uniqueness check is skipped for this row.
    _cafe(
        "R211",
        (None, "ABC Cafe - Anna Nagar"),
        "Manager promised a callback, call me on 98765 43210 about my complaint.",
        2,
        "Anitha",
    ),
]


def write_sample(path: Path) -> None:
    """Write the sample workbook (parent folders created)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook()
    try:
        sheet = workbook.active
        sheet.title = "Reviews"
        sheet.append(HEADERS)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in SAMPLE_ROWS:
            sheet.append(row)
        for idx, header in enumerate(HEADERS, start=1):
            width = 60 if header == "Review Text" else max(len(header) + 4, 16)
            sheet.column_dimensions[get_column_letter(idx)].width = width
        workbook.save(path)
    finally:
        workbook.close()


def main() -> None:
    target = Path(__file__).resolve().parents[1] / "data" / "samples" / "response_sample_input.xlsx"
    write_sample(target)
    print(f"Wrote {len(SAMPLE_ROWS)} sample review(s) to {target}")


if __name__ == "__main__":
    main()
