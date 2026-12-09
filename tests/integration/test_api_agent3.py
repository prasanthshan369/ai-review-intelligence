import os
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any, TypeVar

import openpyxl  # type: ignore[import-untyped]
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from api.auth import require_demo_auth
from api.db import (
    AttributeSentimentRecord,
    Brand,
    BrandAttribute,
    Job,
    JobStatus,
    Review,
    ReviewAnalysisRecord,
    Store,
    create_job,
    get_engine,
    get_session,
    mark_job_running,
)
from api.db.job_repository import finish_job_with_counts
from api.dependencies import get_graph, get_settings
from api.main import create_app
from core.agents.review_intelligence import build_review_intelligence_graph
from core.config import Settings
from core.llm import LLMServerError
from core.schemas import (
    SHEET1_COLUMNS,
    SHEET1_EXTRA_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
    SHEET2_NAME,
    AttributeAnalysisResult,
    AttributeSentiment,
    ReviewAnalysis,
    Sentiment,
)

pytestmark = pytest.mark.db

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SAMPLE_EXCEL = _REPO_ROOT / "data" / "samples" / "agent3_sample_input.xlsx"

T = TypeVar("T", bound=BaseModel)


class _DeterministicFakeLLM:
    """Prompt-driven fake LLM producing grounded evidence without live Gemini calls."""

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        review_match = re.search(r"<review>\n(.*?)\n</review>", prompt, re.DOTALL)
        review_text = review_match.group(1) if review_match else ""
        if "SIMULATE_LLM_FAIL" in review_text:
            raise LLMServerError("503 simulated failure")

        if response_model is ReviewAnalysis:
            return response_model.model_validate(
                {
                    "overall_sentiment": Sentiment.Mixed.value,
                    "overall_confidence": 0.88,
                    "customer_experience": "Customer noted mixed feedback on the visit.",
                    "key_topics": ["service", "value"],
                    "positive_aspects": ["helpful team"],
                    "negative_aspects": ["pricing"],
                    "complaint_categories": ["Pricing"],
                    "customer_intent": "Better value.",
                    "ai_analysis": "Fake deterministic analysis.",
                }
            )

        if response_model is AttributeAnalysisResult:
            cat_match = re.search(r"^Business Category:\s*(.+)$", prompt, re.MULTILINE)
            category = cat_match.group(1).strip() if cat_match else "Restaurant / Hotel"

            # Prefer custom attribute if present in prompt and mentioned in review text.
            if "valet_parking | Valet Parking" in prompt and "valet" in review_text.lower():
                attr_id, attr_name, is_new = "valet_parking", "Valet Parking", False
            else:
                configured = re.search(
                    r"^Configured Attributes \(attribute_id \| name \| parent_id\):\n([^\n]+)",
                    prompt,
                    re.MULTILINE,
                )
                first_line = configured.group(1) if configured else ""
                if " | " in first_line:
                    parts = [part.strip() for part in first_line.split("|")]
                    attr_id, attr_name, is_new = parts[0], parts[1], False
                else:
                    attr_id, attr_name, is_new = "service_quality", "Service Quality", True

            evidence = next(
                (
                    part.strip()
                    for part in review_text.split(".")
                    if part.strip() and "..." not in part
                ),
                review_text.strip(),
            )
            attr = AttributeSentiment(
                attribute_id=attr_id,
                attribute=attr_name,
                parent_attribute=None,
                attribute_category=category,
                sentiment=Sentiment.Positive,
                confidence=0.9,
                customer_feedback=f"Mentioned {attr_name.lower()}.",
                evidence=evidence,
                recommended_improvement_area=None,
                is_new=is_new,
            )
            return response_model.model_validate({"attributes": [attr.model_dump()]})

        raise TypeError(f"Unsupported response_model: {response_model.__name__}")


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.fixture(scope="session")
def api_test_db_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured for DB integration tests")

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
    except OperationalError as exc:
        engine.dispose()
        pytest.skip(f"PostgreSQL unavailable for DB tests: {type(exc).__name__}")
    engine.dispose()

    cfg = _alembic_config(url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    try:
        yield url
    finally:
        get_engine.cache_clear()
        command.downgrade(cfg, "base")


@pytest.fixture()
def clean_api_db(api_test_db_url: str) -> str:
    with get_session(api_test_db_url) as session:
        session.execute(AttributeSentimentRecord.__table__.delete())
        session.execute(ReviewAnalysisRecord.__table__.delete())
        session.execute(Review.__table__.delete())
        session.execute(BrandAttribute.__table__.delete())
        session.execute(Store.__table__.delete())
        session.execute(Brand.__table__.delete())
        session.execute(Job.__table__.delete())
    return api_test_db_url


def _build_client(db_url: str) -> TestClient:
    app = create_app()
    fake_graph = build_review_intelligence_graph(_DeterministicFakeLLM(), max_corrections=1)
    test_settings = Settings(
        database_url=db_url,
        gemini_api_key=SecretStr(""),
        review_intelligence_concurrency=2,
        recurring_min_mentions=2,
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_graph] = lambda: fake_graph
    app.dependency_overrides[require_demo_auth] = lambda: None
    return TestClient(app)


def test_health_with_real_postgres(clean_api_db: str) -> None:
    with _build_client(clean_api_db) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


def test_excel_upload_end_to_end_results_and_excel_download(clean_api_db: str) -> None:
    with _build_client(clean_api_db) as client:
        with _SAMPLE_EXCEL.open("rb") as f:
            create_resp = client.post(
                "/review-intelligence/jobs/excel",
                files={
                    "file": (
                        _SAMPLE_EXCEL.name,
                        f.read(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        assert create_resp.status_code == 202
        created = create_resp.json()
        job_id = created["job_id"]
        assert created["accepted"] == 10
        assert created["row_errors"] == []

        status_resp = client.get(f"/review-intelligence/jobs/{job_id}")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        assert status_body["status"] == JobStatus.completed.value
        assert status_body["total"] == 10
        assert status_body["succeeded"] == 10
        assert status_body["failed"] == 0
        assert status_body["error"] is None
        assert status_body["finished_at"] is not None

        results_resp = client.get(f"/review-intelligence/jobs/{job_id}/results")
        assert results_resp.status_code == 200
        results_body = results_resp.json()
        assert results_body["total"] == 10
        assert results_body["succeeded"] == 10
        assert results_body["failed"] == 0
        assert len(results_body["results"]) == 10
        assert len(results_body["reviews"]) == 10
        assert [row["review_id"] for row in results_body["reviews"]] == [
            row["review_id"] for row in results_body["results"]
        ]
        assert results_body["reviews"][0]["business_name"]
        assert 1 <= results_body["reviews"][0]["star_rating"] <= 5
        assert results_body["reviews"][0]["review_text"]
        assert results_body["attribute_importance"]

        excel_resp = client.get(f"/review-intelligence/jobs/{job_id}/excel")
        assert excel_resp.status_code == 200
        assert (
            excel_resp.headers["content-disposition"]
            == f'attachment; filename="review_intelligence_{job_id}.xlsx"'
        )
        wb = openpyxl.load_workbook(BytesIO(excel_resp.content))
        try:
            assert wb.sheetnames == [SHEET1_NAME, SHEET2_NAME]
            ws1 = wb[SHEET1_NAME]
            ws2 = wb[SHEET2_NAME]
            headers = [cell.value for cell in ws1[1]]
            assert headers[:13] == SHEET1_COLUMNS
            assert headers == [*SHEET1_COLUMNS, *SHEET1_EXTRA_COLUMNS]
            assert [cell.value for cell in ws2[1]] == SHEET2_COLUMNS
            assert ws1.max_row == 11  # header + 10 sample reviews
            assert ws2.max_row == 11  # 1 attribute per review
        finally:
            wb.close()


def test_json_job_with_one_llm_failure_shows_failed_in_sheet1(clean_api_db: str) -> None:
    reviews: list[dict[str, Any]] = [
        {
            "review_id": "J1",
            "brand_name": "Spice Garden",
            "business_name": "Spice Garden T Nagar",
            "business_category": "Restaurant / Hotel",
            "review_text": "Food quality was fresh and tasty.",
            "star_rating": 5,
            "review_date": date(2026, 12, 5).isoformat(),
        },
        {
            "review_id": "J2",
            "brand_name": "Spice Garden",
            "business_name": "Spice Garden T Nagar",
            "business_category": "Restaurant / Hotel",
            "review_text": "SIMULATE_LLM_FAIL trigger error",
            "star_rating": 2,
            "review_date": date(2026, 12, 6).isoformat(),
        },
    ]

    with _build_client(clean_api_db) as client:
        create_resp = client.post("/review-intelligence/jobs", json=reviews)
        assert create_resp.status_code == 202
        job_id = create_resp.json()["job_id"]
        assert create_resp.json()["accepted"] == 2

        status_resp = client.get(f"/review-intelligence/jobs/{job_id}")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        assert status_body["status"] == JobStatus.completed.value
        assert status_body["total"] == 2
        assert status_body["succeeded"] == 1
        assert status_body["failed"] == 1

        results_resp = client.get(f"/review-intelligence/jobs/{job_id}/results")
        assert results_resp.status_code == 200
        results_body = results_resp.json()
        by_id = {row["review_id"]: row for row in results_body["results"]}
        reviews_by_id = {rev["review_id"]: rev for rev in results_body["reviews"]}
        assert set(reviews_by_id.keys()) == {"J1", "J2"}
        assert reviews_by_id["J1"]["star_rating"] == 5
        assert reviews_by_id["J2"]["review_text"] == "SIMULATE_LLM_FAIL trigger error"
        assert by_id["J1"]["status"] == "Success"
        assert by_id["J2"]["status"] == "Failed"
        assert "LLMServerError" in by_id["J2"]["error"]

        excel_resp = client.get(f"/review-intelligence/jobs/{job_id}/excel")
        assert excel_resp.status_code == 200
        wb = openpyxl.load_workbook(BytesIO(excel_resp.content))
        try:
            ws1 = wb[SHEET1_NAME]
            ws2 = wb[SHEET2_NAME]
            assert ws1.max_row == 3  # header + J1 + J2
            rows_sheet1 = {ws1.cell(row=r, column=1).value: r for r in range(2, ws1.max_row + 1)}
            failed_row = rows_sheet1["J2"]
            assert ws1.cell(row=failed_row, column=4).value is None  # Overall Sentiment
            assert str(ws1.cell(row=failed_row, column=12).value).startswith("Analysis failed:")
            assert ws2.max_row == 2  # header + J1 attribute only (J2 excluded)
        finally:
            wb.close()


def test_unknown_job_404_and_incomplete_job_409(clean_api_db: str) -> None:
    unknown_id = uuid.uuid4()

    with get_session(clean_api_db) as session:
        pending_job = create_job(session, job_type="agent3", input_filename="pending.xlsx", total=1)
        pending_id = pending_job.id

        running_job = create_job(session, job_type="agent3", input_filename="running.xlsx", total=1)
        mark_job_running(session, running_job.id)
        running_id = running_job.id

    with _build_client(clean_api_db) as client:
        assert client.get(f"/review-intelligence/jobs/{unknown_id}").status_code == 404
        assert client.get(f"/review-intelligence/jobs/{unknown_id}/results").status_code == 404
        assert client.get(f"/review-intelligence/jobs/{unknown_id}/excel").status_code == 404

        for incomplete_id in (pending_id, running_id):
            results_path = f"/review-intelligence/jobs/{incomplete_id}/results"
            assert client.get(results_path).status_code == 409
            assert client.get(f"/review-intelligence/jobs/{incomplete_id}/excel").status_code == 409


def _finish(session: Any, job_id: uuid.UUID, *, total: int, day: int) -> None:
    finished_at = datetime(2026, 1, day, tzinfo=UTC)
    finish_job_with_counts(
        session, job_id, total=total, succeeded=total, failed=0, finished_at=finished_at
    )


def test_latest_job_returns_newest_completed_agent3_job_or_404(clean_api_db: str) -> None:
    with _build_client(clean_api_db) as client:
        assert client.get("/review-intelligence/jobs/latest").status_code == 404

    with get_session(clean_api_db) as session:
        older = create_job(session, job_type="agent3", input_filename="older.xlsx", total=1)
        _finish(session, older.id, total=1, day=1)
        newer = create_job(session, job_type="agent3", input_filename="newer.xlsx", total=2)
        _finish(session, newer.id, total=2, day=2)
        newer_id = newer.id
        create_job(session, job_type="agent3", input_filename="pending.xlsx", total=1)
        reply_job = create_job(session, job_type="response", input_filename="r.xlsx", total=1)
        _finish(session, reply_job.id, total=1, day=3)

    with _build_client(clean_api_db) as client:
        response = client.get("/review-intelligence/jobs/latest")

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == str(newer_id)
    assert body["status"] == "completed"


def test_brand_attributes_create_list_duplicate_409_and_invalid_parent_422(
    clean_api_db: str,
) -> None:
    with _build_client(clean_api_db) as client:
        create_resp = client.post(
            "/brands/Spice Garden/attributes",
            json={
                "attribute_id": "valet_parking",
                "name": "Valet Parking",
                "category": "restaurant",
                "parent_id": "ambience",
            },
        )
        assert create_resp.status_code == 201
        created = create_resp.json()
        assert created["attribute_id"] == "valet_parking"
        assert created["category"] == "Restaurant / Hotel"
        assert created["parent_id"] == "ambience"

        dup_resp = client.post(
            "/brands/Spice Garden/attributes",
            json={
                "attribute_id": "valet_parking",
                "name": "Valet Parking",
                "category": "Restaurant / Hotel",
                "parent_id": "ambience",
            },
        )
        assert dup_resp.status_code == 409

        bad_parent_resp = client.post(
            "/brands/Spice Garden/attributes",
            json={
                "attribute_id": "broken_attr",
                "name": "Broken",
                "category": "Restaurant / Hotel",
                "parent_id": "missing_parent",
            },
        )
        assert bad_parent_resp.status_code == 422

        self_cycle_resp = client.post(
            "/brands/Spice Garden/attributes",
            json={
                "attribute_id": "loop_attr",
                "name": "Loop",
                "category": "Restaurant / Hotel",
                "parent_id": "loop_attr",
            },
        )
        assert self_cycle_resp.status_code == 422

        list_a = client.get(
            "/brands/Spice Garden/attributes",
            params={"category": "Restaurant / Hotel"},
        )
        assert list_a.status_code == 200
        by_id_a = {item["attribute_id"]: item for item in list_a.json()}
        assert by_id_a["valet_parking"]["is_custom"] is True
        assert by_id_a["food_quality"]["is_custom"] is False

        list_b = client.get(
            "/brands/Other Brand/attributes",
            params={"category": "Restaurant / Hotel"},
        )
        assert list_b.status_code == 200
        by_id_b = {item["attribute_id"]: item for item in list_b.json()}
        assert "valet_parking" not in by_id_b
        assert by_id_b["food_quality"]["is_custom"] is False

        # Verify run_job loads custom brand attributes from Postgres during execution.
        job_resp = client.post(
            "/review-intelligence/jobs",
            json=[
                {
                    "review_id": "VALET_1",
                    "brand_name": "Spice Garden",
                    "business_name": "Spice Garden T Nagar",
                    "business_category": "Restaurant / Hotel",
                    "review_text": "Valet parking was effortless and super quick.",
                    "star_rating": 5,
                }
            ],
        )
        assert job_resp.status_code == 202
        job_id = job_resp.json()["job_id"]
        results_resp = client.get(f"/review-intelligence/jobs/{job_id}/results")
        assert results_resp.status_code == 200
        attrs = results_resp.json()["results"][0]["attributes"]
        assert attrs[0]["attribute_id"] == "valet_parking"
