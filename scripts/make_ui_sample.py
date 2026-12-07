from __future__ import annotations

import sys
from datetime import date
from pathlib import Path


def _ensure_repo_on_path() -> Path:
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    return repo_root


_ensure_repo_on_path()

from scripts.make_sample_input import build_sample_workbook  # noqa: E402

# "Brand Name" is the key run_agent3 uses to load brand custom attributes
# (e.g. a `valet_parking` attribute added for "Spice Garden" via /brands).
_BRAND = "Spice Garden"
_BUSINESS = "Spice Garden"
_CATEGORY = "Restaurant / Hotel"
_LOCATION = "loc_spice_garden_ui"
_DESCRIPTION = "South Indian family restaurant"

UI_SAMPLE_ROWS: list[list[object]] = [
    [review_id, _LOCATION, _BUSINESS, _BRAND, _CATEGORY, text, stars, reviewer, day, _DESCRIPTION]
    for review_id, text, stars, reviewer, day in (
        (
            "SG1",
            "Biryani was delicious and the staff were very friendly.",
            5,
            "Test Reviewer 1",
            date(2026, 12, 1),
        ),
        (
            "SG2",
            "We waited 40 minutes for our food and it came cold.",
            1,
            "Test Reviewer 2",
            date(2026, 12, 2),
        ),
        (
            "SG3",
            "Food tasted great but the restaurant was too noisy.",
            3,
            "Test Reviewer 3",
            date(2026, 12, 3),
        ),
        (
            "SG4",
            "சாப்பாடு ரொம்ப நல்லா இருந்தது, ஆனா பில் கொஞ்சம் அதிகம்.",
            4,
            "Test Reviewer 4",
            date(2026, 12, 4),
        ),
        (
            "SG5",
            "Valet parking took 20 minutes to bring our car back.",
            2,
            "Test Reviewer 5",
            date(2026, 12, 5),
        ),
    )
]


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    target = repo_root / "data" / "samples" / "spice_garden_ui_test.xlsx"
    build_sample_workbook(target, UI_SAMPLE_ROWS)
    print(f"Wrote {len(UI_SAMPLE_ROWS)} UI test reviews to {target}")


if __name__ == "__main__":
    main()
