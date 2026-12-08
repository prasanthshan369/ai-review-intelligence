"""Backward compatibility of the `/agent3` alias after the review-intelligence rename."""

import uuid
from collections.abc import Iterator
from typing import Any, TypeVar
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr

from api.auth import require_demo_auth
from api.dependencies import get_base_catalog, get_db, get_graph, get_settings
from api.main import create_app
from api.routers.review_intelligence import legacy_router, router
from api.services.review_intelligence_jobs import JobNotCompletedError, JobNotFoundError
from core.agents.review_intelligence import build_review_intelligence_graph
from core.attributes import AttributeCatalog
from core.config import Settings

T = TypeVar("T", bound=BaseModel)

NEW_PREFIX = "/review-intelligence"
LEGACY_PREFIX = "/agent3"
JOB_PATHS = (
    "/jobs/excel",
    "/jobs",
    "/jobs/{job_id}",
    "/jobs/{job_id}/results",
    "/jobs/{job_id}/excel",
)
_ROUTER_MODULE = "api.routers.review_intelligence"


class _DummyStructuredLLM:
    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        raise AssertionError("Dummy LLM should not be invoked in route tests")


def _dummy_db() -> Iterator[Any]:
    yield MagicMock()


def _review_payload() -> list[dict[str, Any]]:
    return [
        {
            "review_id": "R1",
            "brand_name": "Spice Garden",
            "business_name": "Spice Garden T Nagar",
            "business_category": "Restaurant / Hotel",
            "review_text": "Great food and friendly staff.",
            "star_rating": 5,
        }
    ]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """App with DB, graph and services stubbed so both prefixes hit identical fakes."""
    created_id = uuid.UUID("11111111-1111-1111-1111-111111111111")

    async def _fake_enqueue(*_args: object) -> uuid.UUID:
        return created_id

    def _missing_job(_session: object, job_id: uuid.UUID) -> object:
        raise JobNotFoundError(str(job_id))

    def _incomplete_job(*_args: object, **_kwargs: object) -> object:
        raise JobNotCompletedError("running")

    def _excel_bytes(*_args: object, **_kwargs: object) -> bytes:
        return b"PK-fake-xlsx"

    monkeypatch.setattr(f"{_ROUTER_MODULE}.enqueue_agent3_job", _fake_enqueue)
    monkeypatch.setattr(f"{_ROUTER_MODULE}.get_job_status", _missing_job)
    monkeypatch.setattr(f"{_ROUTER_MODULE}.get_completed_job_results", _incomplete_job)
    monkeypatch.setattr(f"{_ROUTER_MODULE}.get_completed_job_excel", _excel_bytes)

    app = create_app()
    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_graph] = lambda: build_review_intelligence_graph(
        _DummyStructuredLLM()
    )
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="", gemini_api_key=SecretStr("")
    )
    app.dependency_overrides[get_base_catalog] = AttributeCatalog
    app.dependency_overrides[require_demo_auth] = lambda: None
    return TestClient(app)


JOB_ID = "22222222-2222-2222-2222-222222222222"
EQUIVALENCE_CASES = [
    pytest.param("POST", "/jobs", {"json": _review_payload()}, 202, id="create-json-202"),
    pytest.param("POST", "/jobs", {"json": []}, 422, id="create-json-empty-422"),
    pytest.param(
        "POST",
        "/jobs/excel",
        {"files": {"file": ("reviews.csv", b"a,b\n", "text/csv")}},
        415,
        id="create-excel-wrong-type-415",
    ),
    pytest.param("GET", f"/jobs/{JOB_ID}", {}, 404, id="status-404"),
    pytest.param("GET", "/jobs/not-a-uuid", {}, 422, id="status-bad-uuid-422"),
    pytest.param("GET", f"/jobs/{JOB_ID}/results", {}, 409, id="results-409"),
    pytest.param("GET", f"/jobs/{JOB_ID}/excel", {}, 200, id="excel-200"),
]


@pytest.mark.parametrize(("method", "path", "kwargs", "expected_status"), EQUIVALENCE_CASES)
def test_new_and_legacy_routes_respond_identically(
    client: TestClient,
    method: str,
    path: str,
    kwargs: dict[str, Any],
    expected_status: int,
) -> None:
    new_resp = client.request(method, f"{NEW_PREFIX}{path}", **kwargs)
    legacy_resp = client.request(method, f"{LEGACY_PREFIX}{path}", **kwargs)

    assert new_resp.status_code == expected_status
    assert legacy_resp.status_code == new_resp.status_code
    assert legacy_resp.content == new_resp.content
    assert legacy_resp.headers.get("content-type") == new_resp.headers.get("content-type")
    assert legacy_resp.headers.get("content-disposition") == new_resp.headers.get(
        "content-disposition"
    )


def test_excel_download_uses_review_intelligence_filename(client: TestClient) -> None:
    for prefix in (NEW_PREFIX, LEGACY_PREFIX):
        resp = client.get(f"{prefix}/jobs/{JOB_ID}/excel")
        assert resp.status_code == 200
        assert (
            resp.headers["content-disposition"]
            == f'attachment; filename="review_intelligence_{JOB_ID}.xlsx"'
        )


def test_openapi_lists_only_new_prefix() -> None:
    schema_paths = set(create_app().openapi()["paths"])

    for path in JOB_PATHS:
        assert f"{NEW_PREFIX}{path}" in schema_paths
        assert f"{LEGACY_PREFIX}{path}" not in schema_paths
    assert not any(p.startswith(f"{LEGACY_PREFIX}/") for p in schema_paths)


def test_new_routes_are_tagged_and_not_deprecated_in_openapi() -> None:
    paths = create_app().openapi()["paths"]

    for path in JOB_PATHS:
        for operation in paths[f"{NEW_PREFIX}{path}"].values():
            assert operation["tags"] == ["review-intelligence"]
            assert not operation.get("deprecated", False)


def test_legacy_router_is_deprecated_hidden_alias() -> None:
    assert legacy_router.prefix == LEGACY_PREFIX
    assert legacy_router.deprecated is True
    assert legacy_router.include_in_schema is False
    assert router.prefix == NEW_PREFIX
    assert router.tags == ["review-intelligence"]
