import zipfile
from collections.abc import Iterator
from io import BytesIO
from typing import Any, TypeVar
from unittest.mock import MagicMock

import openpyxl  # type: ignore[import-untyped]
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr

from api.auth import require_demo_auth
from api.dependencies import get_db, get_graph, get_settings
from api.main import create_app
from core.agents.review_intelligence import build_review_intelligence_graph
from core.config import Settings
from core.config import get_settings as get_core_settings

T = TypeVar("T", bound=BaseModel)


class _DummyStructuredLLM:
    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        raise AssertionError("Dummy LLM should not be invoked in validation tests")


def _dummy_db() -> Iterator[Any]:
    yield MagicMock()


def _make_workbook_bytes(headers: list[object], rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.append(headers)
        for row in rows:
            ws.append(row)
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()
    finally:
        wb.close()


def _build_validation_client() -> TestClient:
    app = create_app()
    fake_graph = build_review_intelligence_graph(_DummyStructuredLLM())
    test_settings = Settings(database_url="", gemini_api_key=SecretStr(""))
    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_graph] = lambda: fake_graph
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[require_demo_auth] = lambda: None
    return TestClient(app)


def _sample_review_payload(review_id: str = "R1") -> dict[str, Any]:
    return {
        "review_id": review_id,
        "brand_name": "Spice Garden",
        "business_name": "Spice Garden T Nagar",
        "business_category": "Restaurant / Hotel",
        "review_text": "Great food and friendly staff.",
        "star_rating": 5,
    }


def test_excel_upload_rejects_non_xlsx_415() -> None:
    client = _build_validation_client()
    response = client.post(
        "/review-intelligence/jobs/excel",
        files={"file": ("reviews.csv", b"review_id,review_text\n1,hi\n", "text/csv")},
    )
    assert response.status_code == 415
    assert ".xlsx" in response.json()["detail"]


def test_excel_upload_rejects_file_over_5mb_413() -> None:
    client = _build_validation_client()
    oversized = b"x" * (5 * 1024 * 1024 + 1)
    response = client.post(
        "/review-intelligence/jobs/excel",
        files={
            "file": (
                "too_big.xlsx",
                oversized,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 413
    assert "5 MB" in response.json()["detail"]


def test_excel_upload_missing_required_column_returns_400() -> None:
    client = _build_validation_client()
    payload = _make_workbook_bytes(
        ["Review ID", "Business Name", "Brand Name", "Business Category", "Review Text"],
        [["R1", "Spice Garden T Nagar", "Spice Garden", "Restaurant / Hotel", "Nice."]],
    )
    response = client.post(
        "/review-intelligence/jobs/excel",
        files={
            "file": (
                "missing_star.xlsx",
                payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 400
    assert "Star Rating" in response.json()["detail"]


def test_excel_upload_broken_sheet_xml_returns_400() -> None:
    client = _build_validation_client()
    valid_bytes = _make_workbook_bytes(
        [
            "Review ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
        ],
        [["R1", "Spice Garden T Nagar", "Spice Garden", "Restaurant / Hotel", "Nice.", 5]],
    )
    broken_buf = BytesIO()
    with (
        zipfile.ZipFile(BytesIO(valid_bytes), "r") as zin,
        zipfile.ZipFile(broken_buf, "w") as zout,
    ):
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = data.replace(b"</sheetData>", b"<row><c></sheetData>")
            zout.writestr(item, data)

    response = client.post(
        "/review-intelligence/jobs/excel",
        files={
            "file": (
                "broken_sheet.xlsx",
                broken_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "broken_sheet.xlsx" in detail
    assert "/tmp" not in detail


def test_excel_upload_zero_valid_rows_returns_422_with_row_errors() -> None:
    client = _build_validation_client()
    payload = _make_workbook_bytes(
        [
            "Review ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
        ],
        [
            ["R1", "Spice Garden T Nagar", "Spice Garden", "Restaurant / Hotel", "Bad star", 9],
        ],
    )
    response = client.post(
        "/review-intelligence/jobs/excel",
        files={
            "file": (
                "all_bad.xlsx",
                payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert len(detail["row_errors"]) == 1
    assert detail["row_errors"][0]["row_number"] == 2
    assert detail["row_errors"][0]["review_id"] == "R1"


def test_json_jobs_rejects_empty_list_and_over_500_422() -> None:
    client = _build_validation_client()

    empty_resp = client.post("/review-intelligence/jobs", json=[])
    assert empty_resp.status_code == 422

    too_many = [_sample_review_payload(f"R{i}") for i in range(501)]
    too_many_resp = client.post("/review-intelligence/jobs", json=too_many)
    assert too_many_resp.status_code == 422


def test_json_jobs_rejects_duplicate_review_ids_422() -> None:
    client = _build_validation_client()
    response = client.post(
        "/review-intelligence/jobs",
        json=[_sample_review_payload("R1"), _sample_review_payload("R1")],
    )
    assert response.status_code == 422
    assert "R1" in response.json()["detail"]


def test_returns_503_when_gemini_graph_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    # Force gemini mode so a workspace .env with LLM_MODE=fake cannot bypass the 503 check.
    monkeypatch.setenv("LLM_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_core_settings.cache_clear()
    try:
        test_app = create_app()
        test_app.dependency_overrides[get_db] = _dummy_db
        test_app.dependency_overrides[require_demo_auth] = lambda: None
        with TestClient(test_app) as client:
            resp_json = client.post(
                "/review-intelligence/jobs", json=[_sample_review_payload("R1")]
            )
            assert resp_json.status_code == 503
            assert resp_json.json()["detail"] == "Gemini is not configured"

            xlsx = _make_workbook_bytes(
                [
                    "Review ID",
                    "Business Name",
                    "Brand Name",
                    "Business Category",
                    "Review Text",
                    "Star Rating",
                ],
                [["R1", "Shop", "Brand", "Retail", "Nice", 5]],
            )
            resp_excel = client.post(
                "/review-intelligence/jobs/excel",
                files={"file": ("ok.xlsx", xlsx)},
            )
            assert resp_excel.status_code == 503
            assert resp_excel.json()["detail"] == "Gemini is not configured"
    finally:
        get_core_settings.cache_clear()


def test_health_shape_without_database() -> None:
    client = _build_validation_client()
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"status", "database"}
    assert body["status"] == "ok"
    assert body["database"] in {"ok", "error"}
    assert body["database"] == "error"
