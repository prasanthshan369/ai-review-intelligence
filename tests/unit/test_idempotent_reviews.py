"""Unit tests for idempotent review identity, fingerprinting, and Excel parsing."""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import openpyxl  # type: ignore[import-untyped]

from api.db.review_repository import ReviewClassification
from api.services.review_intelligence_jobs import build_upload_summary
from core.excel import read_reviews_excel
from core.reviews import (
    compute_content_fingerprint,
    compute_content_hash,
    compute_location_key,
    fingerprint_review_id,
)
from core.schemas import ReviewInput


def _make_review(
    *,
    review_id: str = "R1",
    gbp_location_id: str | None = "locations/store-a",
    business_name: str = "Cafe One",
    brand_name: str = "Cafe",
    business_category: str = "Restaurant / Hotel",
    review_text: str = "Great coffee and friendly staff.",
    star_rating: int = 5,
    reviewer_name: str | None = "Priya",
    review_date: date | None = date(2026, 12, 7),
) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        gbp_location_id=gbp_location_id,
        business_name=business_name,
        brand_name=brand_name,
        business_category=business_category,
        review_text=review_text,
        star_rating=star_rating,
        reviewer_name=reviewer_name,
        review_date=review_date,
    )


def test_location_key_prefers_gbp_location_id_and_isolates_businesses() -> None:
    assert compute_location_key("LOC-1", "Brand A", "Store 1") == "gbp:loc-1"
    assert compute_location_key(None, "Brand A", "Store 1") != compute_location_key(
        None, "Brand B", "Store 1"
    )


def test_content_hash_detects_edits_and_normalizes_whitespace() -> None:
    base = _make_review(review_text="Great   coffee!")
    same_norm = _make_review(review_text="Great coffee!")
    changed_text = _make_review(review_text="Coffee was cold.")
    changed_rating = _make_review(review_text="Great coffee!", star_rating=3)

    assert compute_content_hash(base) == compute_content_hash(same_norm)
    assert compute_content_hash(base) != compute_content_hash(changed_text)
    assert compute_content_hash(base) != compute_content_hash(changed_rating)


def test_fingerprint_is_deterministic_and_business_scoped() -> None:
    loc_a = compute_location_key(None, "Brand A", "Shop 1")
    loc_b = compute_location_key(None, "Brand B", "Shop 1")
    fp_a1 = compute_content_fingerprint(
        location_key=loc_a,
        review_text="Good service",
        star_rating=4,
        reviewer_name="Arun",
        review_date=date(2026, 12, 7),
    )
    fp_a2 = compute_content_fingerprint(
        location_key=loc_a,
        review_text="Good   service",
        star_rating=4,
        reviewer_name="Arun",
        review_date=date(2026, 12, 7),
    )
    fp_b = compute_content_fingerprint(
        location_key=loc_b,
        review_text="Good service",
        star_rating=4,
        reviewer_name="Arun",
        review_date=date(2026, 12, 7),
    )
    assert fp_a1 == fp_a2
    assert fp_a1 != fp_b
    assert fingerprint_review_id(fp_a1).startswith("fp-")


def test_excel_reader_generates_business_scoped_fingerprint_when_review_id_blank(
    tmp_path: Path,
) -> None:
    path = tmp_path / "missing_ids.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(
        [
            "Review ID",
            "GBP Location ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
        ]
    )
    ws.append([None, None, "Shop A", "Brand A", "Retail / Shopping", "Nice store", 5])
    ws.append(["", None, "Shop B", "Brand B", "Retail / Shopping", "Nice store", 5])
    wb.save(path)
    wb.close()

    res1 = read_reviews_excel(path)
    res2 = read_reviews_excel(path)

    assert len(res1.errors) == 0
    assert len(res1.reviews) == 2
    assert res1.reviews[0].review_id.startswith("fp-")
    assert res1.reviews[1].review_id.startswith("fp-")
    # Different businesses must not share the same fingerprint ID.
    assert res1.reviews[0].review_id != res1.reviews[1].review_id
    # Re-reading produces identical deterministic IDs.
    assert [r.review_id for r in res1.reviews] == [r.review_id for r in res2.reviews]


def test_build_upload_summary_counts() -> None:
    r_new = _make_review(review_id="R1")
    r_upd = _make_review(review_id="R2")
    r_old = _make_review(review_id="R3")
    classification = ReviewClassification(
        normalized_reviews=[r_new, r_upd, r_old],
        new_reviews=[r_new],
        updated_reviews=[r_upd],
        reused_reviews=[r_old],
    )
    summary = build_upload_summary(classification, failed_reviews=2)
    assert summary.total_reviews == 5
    assert summary.new_reviews == 1
    assert summary.updated_reviews == 1
    assert summary.already_processed == 1
    assert summary.failed_reviews == 2
    assert summary.reviews_sent_to_gemini == 2
    assert SimpleNamespace(**summary.model_dump()).reviews_sent_to_gemini == 2

