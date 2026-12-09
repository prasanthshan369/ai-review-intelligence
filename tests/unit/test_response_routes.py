"""Agent 4 `/response` routes without a database: error mapping, 503, OpenAPI surface."""

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from api.auth import require_demo_auth
from api.db.response_repository import ResponseNotFoundError
from api.dependencies import get_db, get_response_runtime, get_settings
from api.main import create_app
from api.services.review_intelligence_jobs import JobNotCompletedError, JobNotFoundError
from core.agents.response_generator import ApprovalTransitionError, VectorStoreError
from core.config import Settings
from core.llm import LLMRateLimitError

_MODULE = "api.routers.response"
RID = "33333333-3333-3333-3333-333333333333"


def _dummy_db() -> Iterator[Any]:
    yield MagicMock()


def _app(runtime: object | None = "runtime") -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="", gemini_api_key=SecretStr("")
    )
    if runtime is not None:
        app.dependency_overrides[get_response_runtime] = lambda: runtime
    app.dependency_overrides[require_demo_auth] = lambda: None
    return TestClient(app)


def _raiser(exc: Exception) -> Any:
    async def _async(*_args: object, **_kwargs: object) -> object:
        raise exc

    return _async


def test_runtime_missing_returns_503() -> None:
    client = _app(runtime=None)
    response = client.post(f"/response/responses/{RID}/approve")
    assert response.status_code == 503
    body = {"review_intelligence_job_id": RID}
    assert client.post("/response/jobs", json=body).status_code == 503


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (ResponseNotFoundError("missing"), 404),
        (ApprovalTransitionError("not Pending"), 409),
        (VectorStoreError("qdrant down"), 503),
        (LLMRateLimitError("429"), 503),
    ],
)
def test_action_error_mapping(
    monkeypatch: pytest.MonkeyPatch, exc: Exception, expected: int
) -> None:
    for name in ("approve_response", "reject_response", "publish_response", "edit_response"):
        monkeypatch.setattr(f"{_MODULE}.{name}", _raiser(exc))
    client = _app()
    assert client.post(f"/response/responses/{RID}/approve").status_code == expected
    assert client.post(f"/response/responses/{RID}/reject").status_code == expected
    assert client.post(f"/response/responses/{RID}/publish").status_code == expected
    edit = client.patch(f"/response/responses/{RID}", json={"generated_response": "Thanks!"})
    assert edit.status_code == expected


def test_upstream_error_detail_has_type_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        f"{_MODULE}.approve_response", _raiser(VectorStoreError("secret payload text"))
    )
    detail = _app().post(f"/response/responses/{RID}/approve").json()["detail"]
    assert "secret" not in detail and "VectorStoreError" in detail


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (JobNotFoundError("missing"), 404),
        (JobNotCompletedError("running"), 409),
    ],
)
def test_create_job_error_mapping(
    monkeypatch: pytest.MonkeyPatch, exc: Exception, expected: int
) -> None:
    monkeypatch.setattr(f"{_MODULE}.enqueue_response_job", _raiser(exc))
    response = _app().post("/response/jobs", json={"review_intelligence_job_id": RID})
    assert response.status_code == expected


def test_create_job_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    job_id = uuid.uuid4()

    async def _enqueue(*_args: object) -> tuple[uuid.UUID, int, list[str]]:
        return job_id, 2, ["R201"]

    monkeypatch.setattr(f"{_MODULE}.enqueue_response_job", _enqueue)
    response = _app().post("/response/jobs", json={"review_intelligence_job_id": RID})
    assert response.status_code == 202
    assert response.json() == {
        "job_id": str(job_id),
        "accepted": 2,
        "skipped_published": ["R201"],
    }


def test_create_job_no_new_replies_required(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _enqueue(*_args: object) -> tuple[uuid.UUID | None, int, list[str]]:
        return None, 0, ["R201", "R202"]

    monkeypatch.setattr(f"{_MODULE}.enqueue_response_job", _enqueue)
    response = _app().post("/response/jobs", json={"review_intelligence_job_id": RID})
    assert response.status_code == 200
    assert response.json() == {
        "accepted": 0,
        "skipped_published": ["R201", "R202"],
        "message": "All reviews already have AI responses; no new replies were required.",
    }


def test_enqueue_response_job_handles_nothing_to_respond(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from fastapi import BackgroundTasks

    from api.services.response_jobs import NothingToRespondError, enqueue_response_job

    def _raise_nothing(*_args: object) -> object:
        raise NothingToRespondError("all skipped", skipped=["R1", "R2"])

    monkeypatch.setattr("api.services.response_jobs.start_response_job", _raise_nothing)
    tasks = BackgroundTasks()
    runtime = MagicMock()
    job_id, accepted, skipped = asyncio.run(
        enqueue_response_job(tasks, MagicMock(), runtime, uuid.UUID(RID))
    )
    assert job_id is None
    assert accepted == 0
    assert skipped == ["R1", "R2"]
    assert tasks.tasks == []


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("POST", "/response/jobs", {"json": {}}),
        ("POST", "/response/jobs", {"json": {"review_intelligence_job_id": "x"}}),
        ("GET", "/response/jobs/not-a-uuid", {}),
        ("PATCH", f"/response/responses/{RID}", {"json": {"generated_response": "  "}}),
        ("PATCH", f"/response/responses/{RID}", {"json": {"generated_response": "x" * 4097}}),
        ("GET", "/response/responses", {"params": {"approval_status": "Maybe"}}),
        ("GET", "/response/responses", {"params": {"limit": 0}}),
        ("PUT", "/response/brand-voices", {"json": {"brand_name": "A", "colour": "red"}}),
    ],
)
def test_request_validation_422(method: str, path: str, kwargs: dict[str, Any]) -> None:
    assert _app().request(method, path, **kwargs).status_code == 422


def test_openapi_lists_response_routes_and_keeps_review_intelligence() -> None:
    paths = create_app().openapi()["paths"]
    expected = {
        "/response/jobs": {"post"},
        "/response/jobs/{job_id}": {"get"},
        "/response/jobs/{job_id}/results": {"get"},
        "/response/jobs/{job_id}/excel": {"get"},
        "/response/responses": {"get"},
        "/response/responses/{response_id}": {"get", "patch"},
        "/response/responses/{response_id}/approve": {"post"},
        "/response/responses/{response_id}/reject": {"post"},
        "/response/responses/{response_id}/publish": {"post"},
        "/response/brand-voices/{brand_name}": {"get"},
        "/response/brand-voices": {"put"},
    }
    for path, methods in expected.items():
        assert set(paths[path]) == methods
    assert "/review-intelligence/jobs" in paths
    assert not any(path.startswith("/agent3") for path in paths)
    assert "Mock" in paths["/response/responses/{response_id}/publish"]["post"]["description"]


def test_startup_runtime_disabled_without_gemini_key() -> None:
    from api.main import _build_response_runtime_if_configured

    settings = Settings(  # type: ignore[call-arg]
        _env_file=None, llm_mode="gemini", gemini_api_key=SecretStr(""), database_url=""
    )
    assert _build_response_runtime_if_configured(settings) is None


def test_startup_runtime_in_fake_mode() -> None:
    import asyncio

    from api.main import _build_response_runtime_if_configured

    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        llm_mode="fake",
        response_embedding_provider="fake",
        response_qdrant_path=":memory:",
        database_url="",
    )
    runtime = _build_response_runtime_if_configured(settings)
    assert runtime is not None
    asyncio.run(runtime.close())


def test_missing_table_returns_503_with_migration_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    from psycopg import errors as pg_errors
    from sqlalchemy.exc import ProgrammingError

    from api.db.schema_check import SCHEMA_OUTDATED_MESSAGE

    def _missing_table(*_args: object, **_kwargs: object) -> object:
        raise ProgrammingError("SELECT ...", {}, pg_errors.UndefinedTable("no responses"))

    monkeypatch.setattr(f"{_MODULE}.list_response_items", _missing_table)
    response = _app().get("/response/responses")
    assert response.status_code == 503
    assert response.json()["detail"] == SCHEMA_OUTDATED_MESSAGE
    assert "alembic upgrade head" in SCHEMA_OUTDATED_MESSAGE


def test_other_sql_errors_stay_generic_500(monkeypatch: pytest.MonkeyPatch) -> None:
    from psycopg import errors as pg_errors
    from sqlalchemy.exc import ProgrammingError

    def _syntax_error(*_args: object, **_kwargs: object) -> object:
        raise ProgrammingError("SELECT secret", {}, pg_errors.SyntaxError("bad sql"))

    monkeypatch.setattr(f"{_MODULE}.list_response_items", _syntax_error)
    response = _app().get("/response/responses")
    assert response.status_code == 500
    assert "secret" not in response.text


def _gbp_app(monkeypatch: pytest.MonkeyPatch, captured: dict[str, Any]) -> TestClient:
    from api.dependencies import get_base_catalog, get_graph, get_review_source
    from core.attributes import AttributeCatalog
    from core.gbp import MockGBPReviewSource

    sample = Path(__file__).resolve().parents[2] / "data" / "samples" / "mock_gbp_reviews.json"

    async def _enqueue(*args: object) -> uuid.UUID:
        captured["reviews"] = args[5]
        captured["source"] = args[6]
        return uuid.UUID(RID)

    monkeypatch.setattr(f"{_MODULE}.enqueue_agent3_job", _enqueue)
    client = _app()
    app = client.app
    app.dependency_overrides[get_graph] = lambda: object()  # type: ignore[attr-defined]
    app.dependency_overrides[get_base_catalog] = AttributeCatalog  # type: ignore[attr-defined]
    app.dependency_overrides[get_review_source] = (  # type: ignore[attr-defined]
        lambda: MockGBPReviewSource.from_file(sample)
    )
    return client


def test_gbp_import_starts_review_intelligence_job(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}
    client = _gbp_app(monkeypatch, captured)
    assert client.get("/response/gbp/locations").json()["source"] == "mock"
    response = client.post(
        "/response/gbp/import", json={"location_ids": ["locations/abc-cafe-velachery"]}
    )
    assert response.status_code == 202
    assert response.json() == {"job_id": RID, "accepted": 3, "row_errors": [], "summary": None}
    assert [r.review_id for r in captured["reviews"]] == ["GBP-V-001", "GBP-V-002", "GBP-V-003"]
    assert captured["source"] == "mock_gbp"


def test_gbp_import_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _gbp_app(monkeypatch, {})
    unknown = client.post("/response/gbp/import", json={"location_ids": ["locations/x"]})
    assert unknown.status_code == 404
    assert client.post("/response/gbp/import", json={"location_ids": []}).status_code == 422
    duplicate = client.post(
        "/response/gbp/import",
        json={"location_ids": ["locations/abc-bank-tnagar", "locations/abc-bank-tnagar"]},
    )
    assert duplicate.status_code == 422


def test_download_template_returns_excel_regardless_of_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from io import BytesIO

    import openpyxl  # type: ignore[import-untyped]

    monkeypatch.chdir(tmp_path)
    response = _app().get("/response/template")
    assert response.status_code == 200
    assert (
        response.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert 'filename="response_sample_input.xlsx"' in response.headers["content-disposition"]
    assert response.content.startswith(b"PK")
    wb = openpyxl.load_workbook(BytesIO(response.content), read_only=True)
    try:
        assert len(wb.sheetnames) >= 1
    finally:
        wb.close()


def test_download_template_returns_404_when_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(f"{_MODULE}._TEMPLATE_PATH", tmp_path / "missing.xlsx")
    response = _app().get("/response/template")
    assert response.status_code == 404
    assert response.json()["detail"] == "Sample template not found"
