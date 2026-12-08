from collections.abc import Iterator
from typing import Any, TypeVar
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr

from api.auth import require_demo_auth
from api.dependencies import get_db, get_graph, get_settings
from api.main import create_app
from core.agents.review_intelligence import build_review_intelligence_graph
from core.attributes import AttributeCatalog
from core.config import Settings
from core.schemas import AttributeDefinition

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
        raise AssertionError("Dummy LLM should not be invoked in brand API tests")


def _dummy_db() -> Iterator[Any]:
    yield MagicMock()


def _build_brand_client() -> TestClient:
    app = create_app()
    fake_graph = build_review_intelligence_graph(_DummyStructuredLLM())
    test_settings = Settings(database_url="", gemini_api_key=SecretStr(""))
    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_graph] = lambda: fake_graph
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[require_demo_auth] = lambda: None
    return TestClient(app)


def test_brand_validation_rejects_blank_brand_and_blank_attribute_fields() -> None:
    client = _build_brand_client()
    assert client.get("/brands/%20%20/attributes").status_code == 422
    assert (
        client.post(
            "/brands/Acme/attributes",
            json={
                "attribute_id": "   ",
                "name": "Valid",
                "category": "Retail / Shopping",
                "parent_id": None,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/brands/Acme/attributes",
            json={
                "attribute_id": "custom_attr",
                "name": "Custom Attr",
                "category": "Retail / Shopping",
                "parent_id": "   ",
            },
        ).status_code
        == 422
    )


def test_list_brand_attributes_sets_is_custom_true_for_brand_and_false_for_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    catalog = AttributeCatalog()
    catalog.add_custom_attribute(
        "Spice Garden",
        AttributeDefinition(
            attribute_id="valet_parking",
            name="Valet Parking",
            category="Restaurant / Hotel",
            parent_id="ambience",
        ),
    )

    class _BrandQuerySession:
        def __init__(self, rows: list[tuple[str, str]]) -> None:
            self._rows = rows

        def execute(self, *args: object, **kwargs: object) -> Any:
            return MagicMock(all=lambda: self._rows)

        def commit(self) -> None:
            return None

        def rollback(self) -> None:
            return None

        def close(self) -> None:
            return None

    monkeypatch.setattr(
        "api.services.brands.load_catalog",
        lambda session, base_catalog=None: catalog,
    )

    app = create_app()
    app.dependency_overrides[get_graph] = lambda: build_review_intelligence_graph(
        _DummyStructuredLLM()
    )
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="", gemini_api_key=SecretStr("")
    )

    def _spice_db() -> Iterator[Any]:
        yield _BrandQuerySession([("valet_parking", "Restaurant / Hotel")])

    app.dependency_overrides[get_db] = _spice_db
    app.dependency_overrides[require_demo_auth] = lambda: None
    client = TestClient(app)

    resp_a = client.get(
        "/brands/Spice%20Garden/attributes",
        params={"category": "Restaurant / Hotel"},
    )
    assert resp_a.status_code == 200
    by_id_a = {item["attribute_id"]: item for item in resp_a.json()}
    assert by_id_a["valet_parking"]["is_custom"] is True
    assert by_id_a["food_quality"]["is_custom"] is False

    def _other_db() -> Iterator[Any]:
        yield _BrandQuerySession([])

    app.dependency_overrides[get_db] = _other_db
    resp_b = client.get(
        "/brands/Other%20Brand/attributes",
        params={"category": "Restaurant / Hotel"},
    )
    assert resp_b.status_code == 200
    items_b = resp_b.json()
    assert all(item["is_custom"] is False for item in items_b)
    assert "valet_parking" not in {item["attribute_id"] for item in items_b}
