"""Write data/samples/response_sample_input.xlsx: 9 PDF input columns, 9 multi-category reviews."""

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

_REVIEW_DATE = date(2026, 12, 7)


def _row(
    review_id: str,
    location_id: str | None,
    business_name: str,
    brand_name: str,
    category: str,
    text: str,
    stars: int,
    reviewer: str,
) -> list[object]:
    return [
        review_id,
        location_id,
        business_name,
        brand_name,
        category,
        text,
        stars,
        reviewer,
        _REVIEW_DATE,
    ]


SAMPLE_ROWS: list[list[object]] = [
    _row(
        "R101",
        "locations/urban-bistro-anna-nagar",
        "Urban Bistro - Anna Nagar",
        "Urban Bistro",
        "Restaurant / Hotel",
        "Fresh food, warm staff, and quick table service.",
        5,
        "Priya",
    ),
    _row(
        "R102",
        "locations/urban-bistro-adyar",
        "Urban Bistro - Adyar",
        "Urban Bistro",
        "Restaurant / Hotel",
        "Great taste, though waiting time was 25 minutes.",
        4,
        "Arun",
    ),
    _row(
        "R103",
        "locations/urban-bistro-adyar",
        "Urban Bistro - Adyar",
        "Urban Bistro",
        "Restaurant / Hotel",
        "சாப்பாடு சுவையாக இருந்தது, ஆனால் சர்வீஸ் கொஞ்சம் தாமதம்.",
        4,
        "Meena",
    ),
    _row(
        "R104",
        "locations/carepoint-tnagar",
        "CarePoint Clinic - T Nagar",
        "CarePoint Clinic",
        "Hospital / Healthcare",
        "Doctor explained clearly, but the reception wait was long.",
        3,
        "Divya",
    ),
    _row(
        "R105",
        "locations/carepoint-tnagar",
        "CarePoint Clinic - T Nagar",
        "CarePoint Clinic",
        "Hospital / Healthcare",
        "Clean clinic and polite nurses during my check-up.",
        5,
        "Karthik",
    ),
    _row(
        "R106",
        "locations/brightmart-velachery",
        "BrightMart - Velachery",
        "BrightMart",
        "Retail / Shopping",
        "Decent selection, average pricing, nothing special.",
        3,
        "Rahul",
    ),
    _row(
        "R107",
        "locations/brightmart-velachery",
        "BrightMart - Velachery",
        "BrightMart",
        "Retail / Shopping",
        "Wrong item billed at checkout and nobody resolved it.",
        2,
        "Sneha",
    ),
    _row(
        "R108",
        "locations/metrobank-omr",
        "MetroBank - OMR",
        "MetroBank",
        "Banking / Financial Services",
        "Charged twice for one transfer. Refund now or I go to consumer court!",
        1,
        "Vikram",
    ),
    # Blank GBP Location ID: store-level uniqueness check is skipped for this row.
    _row(
        "R109",
        None,
        "AutoHub - Guindy",
        "AutoHub",
        "Automobile / Service Center",
        "Delayed delivery and rude counter staff, call me on 98765 43210.",
        1,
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
