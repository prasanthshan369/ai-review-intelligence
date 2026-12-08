import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as qmodels

from core.agents.response_generator import (
    CollectionMismatchError,
    InvalidPayloadError,
    InvalidVectorError,
    ResponseVectorStore,
    build_qdrant_client,
)
from core.agents.response_generator import vector_store as vector_store_module
from core.config import Settings
from core.schemas import ApprovalStatus, StoredResponse

DIMS = 4
COLLECTION = "responses_test"
_NOW = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)

# Unit-length-ish directions: A and A_NEAR are close, B is orthogonal to A.
A = [1.0, 0.0, 0.0, 0.0]
A_NEAR = [0.9, 0.1, 0.0, 0.0]
B = [0.0, 1.0, 0.0, 0.0]
OPPOSITE = [-1.0, 0.0, 0.0, 0.0]


def _stored(**overrides: Any) -> StoredResponse:
    data: dict[str, Any] = {
        "response_id": uuid4(),
        "review_id": "R201",
        "brand_name": "ABC Cafe",
        "business_name": "ABC Cafe - Anna Nagar",
        "gbp_location_id": "locations/anna-nagar",
        "approval_status": ApprovalStatus.Pending,
        "generated_response": "Our team will be delighted to hear your appreciation!",
        "response_language": "English",
        "created_at": _NOW,
    }
    data.update(overrides)
    return StoredResponse(**data)


def _run(test: Callable[[ResponseVectorStore], Awaitable[None]], *, dims: int = DIMS) -> None:
    async def _main() -> None:
        store = ResponseVectorStore(
            AsyncQdrantClient(location=":memory:"), collection_name=COLLECTION, dimensions=dims
        )
        await store.ensure_collection()
        try:
            await test(store)
        finally:
            await store.close()

    asyncio.run(_main())


# --- Collection setup -------------------------------------------------------------


def test_ensure_collection_creates_cosine_collection_with_configured_size() -> None:
    async def _main() -> None:
        client = AsyncQdrantClient(location=":memory:")
        store = ResponseVectorStore(client, collection_name=COLLECTION, dimensions=DIMS)
        await store.ensure_collection()
        await store.ensure_collection()  # idempotent on an existing compatible collection
        params = (await client.get_collection(COLLECTION)).config.params.vectors
        assert isinstance(params, qmodels.VectorParams)
        assert params.size == DIMS
        assert params.distance == qmodels.Distance.COSINE
        await client.close()

    asyncio.run(_main())


@pytest.mark.parametrize(
    "vectors_config",
    [
        qmodels.VectorParams(size=8, distance=qmodels.Distance.COSINE),
        qmodels.VectorParams(size=DIMS, distance=qmodels.Distance.DOT),
        {"text": qmodels.VectorParams(size=DIMS, distance=qmodels.Distance.COSINE)},
    ],
    ids=["wrong-size", "wrong-distance", "named-vectors"],
)
def test_ensure_collection_rejects_incompatible_existing_collection(
    vectors_config: Any,
) -> None:
    async def _main() -> None:
        client = AsyncQdrantClient(location=":memory:")
        await client.create_collection(COLLECTION, vectors_config=vectors_config)
        store = ResponseVectorStore(client, collection_name=COLLECTION, dimensions=DIMS)
        with pytest.raises(CollectionMismatchError):
            await store.ensure_collection()
        await client.close()

    asyncio.run(_main())


@pytest.mark.parametrize(("name", "dims"), [("  ", DIMS), (COLLECTION, 0)])
def test_store_rejects_invalid_configuration(name: str, dims: int) -> None:
    with pytest.raises(ValueError):
        ResponseVectorStore(
            AsyncQdrantClient(location=":memory:"), collection_name=name, dimensions=dims
        )


# --- Insert / retrieve ------------------------------------------------------------


def test_upsert_then_retrieve_round_trips_payload() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        stored = _stored()
        await store.upsert(stored, A)
        assert await store.retrieve(stored.response_id) == stored

    _run(_test)


def test_upsert_same_id_replaces_payload() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        stored = _stored()
        await store.upsert(stored, A)
        approved = stored.model_copy(update={"approval_status": ApprovalStatus.Approved})
        await store.upsert(approved, A)
        result = await store.retrieve(stored.response_id)
        assert result is not None
        assert result.approval_status == ApprovalStatus.Approved

    _run(_test)


def test_retrieve_unknown_id_returns_none() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        assert await store.retrieve(UUID(int=1)) is None

    _run(_test)


@pytest.mark.parametrize(
    "vector",
    [[1.0, 0.0], [1.0, 0.0, 0.0, float("nan")], [float("inf"), 0.0, 0.0, 0.0]],
    ids=["wrong-dimensions", "nan", "inf"],
)
def test_upsert_and_search_reject_invalid_vectors(vector: list[float]) -> None:
    async def _test(store: ResponseVectorStore) -> None:
        with pytest.raises(InvalidVectorError):
            await store.upsert(_stored(), vector)
        with pytest.raises(InvalidVectorError):
            await store.search_brand_history(vector, brand_name="ABC Cafe")

    _run(_test)


def test_corrupt_payload_raises_invalid_payload_error() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        point_id = str(uuid4())
        # Written directly, bypassing StoredResponse, to simulate a corrupt point.
        await store._client.upsert(
            COLLECTION,
            points=[
                qmodels.PointStruct(
                    id=point_id,
                    vector=A,
                    payload={"brand_name": "ABC Cafe", "approval_status": "Pending"},
                )
            ],
        )
        with pytest.raises(InvalidPayloadError):
            await store.retrieve(UUID(point_id))
        with pytest.raises(InvalidPayloadError):
            await store.search_brand_history(A, brand_name="ABC Cafe")

    _run(_test)


# --- Search + filters -------------------------------------------------------------


def test_search_on_empty_collection_returns_no_hits() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        assert await store.search_brand_history(A, brand_name="ABC Cafe") == []
        assert (
            await store.search_store_history(
                A, brand_name="ABC Cafe", gbp_location_id="locations/anna-nagar"
            )
            == []
        )
        assert await store.search_approved_examples(A, brand_name="ABC Cafe", limit=3) == []

    _run(_test)


def test_brand_search_ranks_by_similarity_and_excludes_other_brands() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        near = _stored(generated_response="near")
        far = _stored(generated_response="far")
        other_brand = _stored(brand_name="XYZ Bakery", generated_response="other")
        await store.upsert(near, A_NEAR)
        await store.upsert(far, B)
        await store.upsert(other_brand, A)

        hits = await store.search_brand_history(A, brand_name="ABC Cafe", limit=5)

        assert [hit.response.response_id for hit in hits] == [near.response_id, far.response_id]
        assert hits[0].similarity > 0.98
        assert hits[1].similarity == pytest.approx(0.0, abs=1e-6)

    _run(_test)


def test_store_search_is_limited_to_one_location_within_brand() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        same_store = _stored(generated_response="same store")
        sister_store = _stored(
            business_name="ABC Cafe - T Nagar",
            gbp_location_id="locations/t-nagar",
            generated_response="sister store",
        )
        no_location = _stored(gbp_location_id=None, generated_response="no location")
        await store.upsert(same_store, B)
        await store.upsert(sister_store, A)
        await store.upsert(no_location, A)

        store_hits = await store.search_store_history(
            A, brand_name="ABC Cafe", gbp_location_id="locations/anna-nagar", limit=5
        )
        brand_hits = await store.search_brand_history(A, brand_name="ABC Cafe", limit=5)

        assert [hit.response.response_id for hit in store_hits] == [same_store.response_id]
        assert len(brand_hits) == 3
        # M1: brand max >= store max, reported separately.
        assert brand_hits[0].similarity >= store_hits[0].similarity

    _run(_test)


def test_history_excludes_rejected_and_examples_only_include_approved() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        pending = _stored(approval_status=ApprovalStatus.Pending)
        approved = _stored(approval_status=ApprovalStatus.Approved)
        rejected = _stored(approval_status=ApprovalStatus.Rejected)
        for item in (pending, approved, rejected):
            await store.upsert(item, A)

        history = await store.search_brand_history(A, brand_name="ABC Cafe", limit=10)
        store_history = await store.search_store_history(
            A, brand_name="ABC Cafe", gbp_location_id="locations/anna-nagar", limit=10
        )
        examples = await store.search_approved_examples(A, brand_name="ABC Cafe", limit=10)

        assert {h.response.response_id for h in history} == {
            pending.response_id,
            approved.response_id,
        }
        assert {h.response.response_id for h in store_history} == {
            pending.response_id,
            approved.response_id,
        }
        assert [h.response.response_id for h in examples] == [approved.response_id]

    _run(_test)


def test_search_respects_limit_and_zero_limit() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        for _ in range(3):
            await store.upsert(_stored(), A)
        assert len(await store.search_brand_history(A, brand_name="ABC Cafe", limit=2)) == 2
        assert await store.search_approved_examples(A, brand_name="ABC Cafe", limit=0) == []

    _run(_test)


def test_negative_cosine_is_clamped_to_zero() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        await store.upsert(_stored(), OPPOSITE)
        hits = await store.search_brand_history(A, brand_name="ABC Cafe")
        assert hits[0].similarity == 0.0

    _run(_test)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"brand_name": "  "}, "brand_name"),
        ({"brand_name": "ABC Cafe", "limit": -1}, "limit"),
    ],
)
def test_search_rejects_invalid_arguments(kwargs: dict[str, Any], match: str) -> None:
    async def _test(store: ResponseVectorStore) -> None:
        with pytest.raises(ValueError, match=match):
            await store.search_brand_history(A, **kwargs)

    _run(_test)


def test_store_search_requires_location() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        with pytest.raises(ValueError, match="gbp_location_id"):
            await store.search_store_history(A, brand_name="ABC Cafe", gbp_location_id=" ")

    _run(_test)


# --- Client modes -----------------------------------------------------------------


class _ClientSpy:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        (
            {"response_qdrant_path": ":memory:", "response_qdrant_url": ""},
            {"location": ":memory:"},
        ),
        (
            {"response_qdrant_path": "data/qdrant", "response_qdrant_url": ""},
            {"path": "data/qdrant"},
        ),
        (
            {"response_qdrant_path": "data/qdrant", "response_qdrant_url": "http://qdrant:6333"},
            {"url": "http://qdrant:6333"},
        ),
    ],
    ids=["memory", "local-file", "server-url-wins"],
)
def test_build_qdrant_client_selects_mode(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, Any], expected: dict[str, str]
) -> None:
    monkeypatch.delenv("RESPONSE_QDRANT_API_KEY", raising=False)
    monkeypatch.setattr(vector_store_module, "AsyncQdrantClient", _ClientSpy)
    client = build_qdrant_client(Settings(_env_file=None, **overrides))  # type: ignore[call-arg]
    assert isinstance(client, _ClientSpy)
    assert client.kwargs == expected


def test_local_file_mode_persists_across_clients(tmp_path: Path) -> None:
    settings = Settings(
        response_qdrant_path=str(tmp_path / "qdrant"),
        response_qdrant_url="",
        response_qdrant_collection=COLLECTION,
        response_embedding_dimensions=DIMS,
    )
    stored = _stored()

    async def _write() -> None:
        store = ResponseVectorStore.from_settings(settings)
        await store.ensure_collection()
        await store.upsert(stored, A)
        await store.close()

    async def _read() -> StoredResponse | None:
        store = ResponseVectorStore.from_settings(settings)
        await store.ensure_collection()
        try:
            return await store.retrieve(stored.response_id)
        finally:
            await store.close()

    asyncio.run(_write())
    assert asyncio.run(_read()) == stored


def test_history_search_can_exclude_one_review() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        await store.upsert(_stored(review_id="R201"), A)
        await store.upsert(_stored(review_id="R202"), A)

        brand = await store.search_brand_history(
            A, brand_name="ABC Cafe", limit=5, exclude_review_id="R201"
        )
        local = await store.search_store_history(
            A,
            brand_name="ABC Cafe",
            gbp_location_id="locations/anna-nagar",
            limit=5,
            exclude_review_id="R201",
        )
        everything = await store.search_brand_history(A, brand_name="ABC Cafe", limit=5)

        assert [h.response.review_id for h in brand] == ["R202"]
        assert [h.response.review_id for h in local] == ["R202"]
        assert len(everything) == 2

    _run(_test)


def test_approved_examples_exclude_same_review_id() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        approved = ApprovalStatus.Approved
        await store.upsert(_stored(review_id="R201", approval_status=approved), A)
        await store.upsert(_stored(review_id="R202", approval_status=approved), A_NEAR)

        hits = await store.search_approved_examples(
            A, brand_name="ABC Cafe", limit=5, exclude_review_id="R201"
        )

        assert [h.response.review_id for h in hits] == ["R202"]

    _run(_test)


def test_set_approval_status_updates_payload_and_history() -> None:
    async def _test(store: ResponseVectorStore) -> None:
        stored = _stored()
        await store.upsert(stored, A)
        await store.set_approval_status(stored.response_id, ApprovalStatus.Approved)
        fetched = await store.retrieve(stored.response_id)
        assert fetched is not None and fetched.approval_status == ApprovalStatus.Approved
        examples = await store.search_approved_examples(A, brand_name="ABC Cafe", limit=3)
        assert len(examples) == 1

        await store.set_approval_status(stored.response_id, ApprovalStatus.Rejected)
        history = await store.search_brand_history(A, brand_name="ABC Cafe")
        assert history == []

    _run(_test)


def test_set_approval_status_missing_point_raises() -> None:
    from core.agents.response_generator import ResponseNotStoredError

    async def _test(store: ResponseVectorStore) -> None:
        with pytest.raises(ResponseNotStoredError):
            await store.set_approval_status(uuid4(), ApprovalStatus.Approved)

    _run(_test)
