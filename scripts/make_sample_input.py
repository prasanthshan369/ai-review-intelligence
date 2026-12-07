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
    "Business Description",
]

SAMPLE_ROWS: list[list[object]] = [
    [
        "R101",
        "loc_careplus_adyar",
        "CarePlus Clinic Adyar",
        "CarePlus Clinic",
        "Hospital / Healthcare",
        (
            "The staff were very polite and the service was quick, "
            "but the waiting room was dirty and prices are way too high."
        ),
        3,
        "Ananya Krishnan",
        date(2026, 12, 1),
        "Multi-specialty outpatient clinic",
    ],
    [
        "R102",
        "loc_careplus_adyar",
        "CarePlus Clinic Adyar",
        "CarePlus Clinic",
        "Hospital / Healthcare",
        "Waited 2 hours for a 5 minute check-up. Wonderful time management!",
        5,
        "Karthik Subramanian",
        date(2026, 12, 2),
        "Multi-specialty outpatient clinic",
    ],
    [
        "R103",
        "loc_spice_tnagar",
        "Spice Garden T Nagar",
        "Spice Garden",
        "Restaurant / Hotel",
        "சாப்பாடு ரொம்ப நல்லா இருந்துச்சு, ஆனா பில் ரொம்ப அதிகம்",
        3,
        "Meenakshi Sundaram",
        date(2026, 12, 2),
        "South Indian family restaurant",
    ],
    [
        "R104",
        "loc_spice_tnagar",
        "Spice Garden T Nagar",
        "Spice Garden",
        "Restaurant / Hotel",
        "खाना बहुत स्वादिष्ट था लेकिन सर्विस बहुत धीमी थी और साफ-सफाई ठीक नहीं थी।",
        3,
        "Rohit Sharma",
        date(2026, 12, 3),
        "South Indian family restaurant",
    ],
    [
        "R105",
        "loc_trendmart_velachery",
        "TrendMart Velachery",
        "TrendMart",
        "Retail / Shopping",
        "ok",
        3,
        "Vikram Nair",
        date(2026, 12, 3),
        "Neighborhood lifestyle retail store",
    ],
    [
        "R106",
        "loc_spice_tnagar",
        "Spice Garden T Nagar",
        "Spice Garden",
        "Restaurant / Hotel",
        (
            "Taste and portion size were generous, though waiting time on Sunday evening "
            "was 25 minutes."
        ),
        4,
        "Divya Menon",
        date(2026, 12, 4),
        "South Indian family restaurant",
    ],
    [
        "R107",
        "loc_trendmart_velachery",
        "TrendMart Velachery",
        "TrendMart",
        "Retail / Shopping",
        "Helpful staff assistance and fast billing speed with great festive offers.",
        5,
        "Priya Ramesh",
        date(2026, 12, 4),
        "Neighborhood lifestyle retail store",
    ],
    [
        "R108",
        "loc_finserve_anna",
        "FinServe Bank Anna Nagar",
        "FinServe Bank",
        "Banking / Financial Services",
        (
            "Digital banking app is smooth, but loan processing lacked transparency "
            "on hidden charges."
        ),
        2,
        "Suresh Iyer",
        date(2026, 12, 5),
        "Retail banking and personal loan branch",
    ],
    [
        "R109",
        "loc_autocare_guindy",
        "AutoCare Hub Guindy",
        "AutoCare Hub",
        "Automobile / Service Center",
        (
            "Technician expertise was solid and delivery punctuality was right on time, "
            "though repair cost felt high."
        ),
        4,
        "Arjun Verma",
        date(2026, 12, 5),
        "Authorized multi-brand car service center",
    ],
    [
        "R110",
        "loc_autocare_guindy",
        "AutoCare Hub Guindy",
        "AutoCare Hub",
        "Automobile / Service Center",
        "Excellent service quality and polite staff behaviour during periodic maintenance.",
        5,
        "Neha Kapoor",
        date(2026, 12, 6),
        "Authorized multi-brand car service center",
    ],
]


def build_sample_workbook(
    output_path: Path,
    rows: list[list[object]] = SAMPLE_ROWS,
) -> None:
    """Write `rows` under the reader's header row (defaults to the 5-category sample)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook()
    try:
        sheet = workbook.active
        sheet.title = "Reviews"
        sheet.append(HEADERS)
        bold_font = Font(bold=True)
        for cell in sheet[1]:
            cell.font = bold_font
        sheet.freeze_panes = "A2"

        widths = [len(header) for header in HEADERS]
        for row in rows:
            sheet.append(row)
            for idx, value in enumerate(row):
                if value is not None:
                    widths[idx] = max(widths[idx], len(str(value)))

        for idx, width in enumerate(widths, start=1):
            sheet.column_dimensions[get_column_letter(idx)].width = min(max(width + 2, 12), 50)

        workbook.save(output_path)
    finally:
        workbook.close()


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    target = repo_root / "data" / "samples" / "agent3_sample_input.xlsx"
    build_sample_workbook(target)
    print(f"Wrote {len(SAMPLE_ROWS)} sample reviews to {target}")


if __name__ == "__main__":
    main()

