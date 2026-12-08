"""Unit tests for deployment readiness: DB URL normalization, CORS, Qdrant key, upload cap."""

from io import BytesIO
from typing import Any

import openpyxl  # type: ignore[import-untyped]
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from api.auth import require_demo_auth
from api.db.session import normalize_database_url
from api.dependencies import get_db, get_graph, get_settings
from api.main import create_app
from core.agents.response_generator import vector_store as vector_store_module
from core.agents.response_generator.vector_store import build_qdrant_client
from core.agents.review_intelligence import build_review_intelligence_graph
from core.config import Settings


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgres://user:pass@host:5432/db", "postgresql+psycopg://user:pass@host:5432/db"),
        ("postgresql://user:pass@host:5432/db", "postgresql+psycopg://user:pass@host:5432/db"),
        (
            "postgresql+psycopg://user:pass@host:5432/db",
            "postgresql+psycopg://user:pass@host:5432/db",
        ),
        ("  postgres://u:p@h/d?sslmode=require  ", "postgresql+psycopg://u:p@h/d?sslmode=require"),
    ],
)
def test_normalize_database_url(raw: str, expected: str) -> None:
    assert normalize_database_url(raw) == expected


def test_cors_allows_configured_origin_and_exposes_content_disposition() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        cors_origins="https://demo.vercel.app/, http://localhost:5173",
        database_url="",
        gemini_api_key=SecretStr(""),
    )
    app = create_app(settings)
    client = TestClient(app)

    allowed = client.options(
        "/health",
        headers={
            "Origin": "https://demo.vercel.app",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "https://demo.vercel.app"
    assert "Content-Disposition" in allowed.headers.get("access-control-expose-headers", "") or (
        "Content-Disposition"
        in client.get("/health", headers={"Origin": "https://demo.vercel.app"}).headers.get(
            "access-control-expose-headers", ""
        )
    )

    blocked = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in blocked.headers


def test_build_qdrant_client_passes_api_key_when_url_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    class _FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(vector_store_module, "AsyncQdrantClient", _FakeClient)
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        response_qdrant_url="https://cluster.qdrant.io:6333",
        response_qdrant_api_key=SecretStr("qdrant-secret-key"),
    )
    build_qdrant_client(settings)
    assert captured == {
        "url": "https://cluster.qdrant.io:6333",
        "api_key": "qdrant-secret-key",
    }


def test_excel_upload_rejects_rows_over_max_upload_rows() -> None:
    class _DummyLLM:
        async def generate_structured(self, *_args: Any, **_kwargs: Any) -> Any:
            raise AssertionError("Should not run")

    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.append(
            [
                "Review ID",
                "Business Name",
                "Brand Name",
                "Business Category",
                "Review Text",
                "Star Rating",
            ]
        )
        for idx in range(3):
            ws.append([f"R{idx}", "Store", "Brand", "Retail", "Nice service", 5])
        buf = BytesIO()
        wb.save(buf)
        xlsx_bytes = buf.getvalue()
    finally:
        wb.close()

    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url="",
        gemini_api_key=SecretStr(""),
        max_upload_rows=2,
    )
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: iter([object()])
    app.dependency_overrides[get_graph] = lambda: build_review_intelligence_graph(_DummyLLM())
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[require_demo_auth] = lambda: None

    client = TestClient(app)
    resp = client.post(
        "/review-intelligence/jobs/excel",
        files={
            "file": (
                "three_rows.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp.status_code == 422
    assert "2 review limit" in resp.json()["detail"]
