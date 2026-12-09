from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path

import openpyxl  # type: ignore[import-untyped]
import pytest

from api.services.response_uploads import (
    InvalidResponseUploadError,
    UploadNotFoundError,
    get_response_upload_status,
    inspect_response_upload,
)
from core.excel import write_agent3_excel
from core.schemas import (
    Agent3Output,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)


def _agent3_export_bytes() -> bytes:
    review = ReviewInput(
        review_id="R1",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Great food!",
        star_rating=5,
        review_date=date(2026, 12, 1),
    )
    output = Agent3Output(
        review_id="R1",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.9,
            customer_experience="Great.",
            key_topics=["food"],
            positive_aspects=["food"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Praise",
            ai_analysis="Good.",
        ),
        processing_date=datetime(2026, 12, 7, 12, 0, tzinfo=UTC),
    )
    batch = BatchAnalysisResponse(
        results=[output], attribute_importance=[], total=1, succeeded=1, failed=0
    )
    buf = BytesIO()
    write_agent3_excel(buf, [review], batch)
    return buf.getvalue()


def test_inspect_response_upload_case_a_and_cleanup(tmp_path: Path) -> None:
    res = inspect_response_upload(
        _agent3_export_bytes(),
        "report.xlsx",
        max_rows=50,
        upload_dir=tmp_path,
    )
    assert res.detected_kind == "agent3_export"
    assert res.format_version == "2"
    assert res.valid_count == 1
    assert (tmp_path / f"{res.upload_id}.xlsx").exists()


def test_inspect_response_upload_invalid_cleans_up_file(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Review ID", "Business Name"])
    ws.append(["R1", "Spice Garden"])
    buf = BytesIO()
    wb.save(buf)
    wb.close()

    with pytest.raises(InvalidResponseUploadError) as exc_info:
        inspect_response_upload(
            buf.getvalue(), "bad.xlsx", max_rows=50, upload_dir=tmp_path
        )
    assert "Business Category" in exc_info.value.missing_columns
    assert list(tmp_path.glob("*.xlsx")) == []


def test_get_upload_status_unknown_raises_404(tmp_path: Path) -> None:
    import uuid
    from unittest.mock import MagicMock

    with pytest.raises(UploadNotFoundError):
        get_response_upload_status(MagicMock(), uuid.uuid4())

