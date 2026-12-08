"""Qdrant-backed history of generated responses for the Review Response Intelligence Agent."""

import logging
import math
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as qmodels
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from core.agents.response_generator.errors import (
    CollectionMismatchError,
    InvalidPayloadError,
    InvalidVectorError,
    ResponseNotStoredError,
    VectorStoreError,
)
from core.config import Settings
from core.schemas import ApprovalStatus, SimilarityHit, StoredResponse

logger = logging.getLogger(__name__)

MEMORY_LOCATION = ":memory:"

# Rejected responses never count as history; Pending and Approved both do.
HISTORY_STATUSES: frozenset[ApprovalStatus] = frozenset(
    {ApprovalStatus.Pending, ApprovalStatus.Approved}
)
EXAMPLE_STATUSES: frozenset[ApprovalStatus] = frozenset({ApprovalStatus.Approved})

_FILTER_FIELDS = ("brand_name", "gbp_location_id", "approval_status", "review_id")


def build_qdrant_client(settings: Settings) -> AsyncQdrantClient:
    """Return a server client when RESPONSE_QDRANT_URL is set, else local file or in-memory."""
    url = settings.response_qdrant_url.strip()
    if url:
        api_key = settings.response_qdrant_api_key.get_secret_value().strip()
        if api_key:
            return AsyncQdrantClient(url=url, api_key=api_key)
        return AsyncQdrantClient(url=url)
    if settings.response_qdrant_path == MEMORY_LOCATION:
        return AsyncQdrantClient(location=MEMORY_LOCATION)
    return AsyncQdrantClient(path=settings.response_qdrant_path)


@contextmanager
def _qdrant_errors(operation: str) -> Iterator[None]:
    try:
        yield
    except (UnexpectedResponse, ResponseHandlingException) as exc:
        raise VectorStoreError(f"Qdrant {operation} failed: {type(exc).__name__}") from exc


class ResponseVectorStore:
    """Stores response vectors with payload metadata and runs filtered cosine searches."""

    def __init__(
        self,
        client: AsyncQdrantClient,
        *,
        collection_name: str,
        dimensions: int,
        create_payload_indexes: bool = False,
    ) -> None:
        if not collection_name.strip():
            raise ValueError("collection_name must not be blank")
        if dimensions < 1:
            raise ValueError("dimensions must be at least 1")
        self._client = client
        self._collection = collection_name
        self._dimensions = dimensions
        self._create_payload_indexes = create_payload_indexes

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @classmethod
    def from_settings(cls, settings: Settings) -> "ResponseVectorStore":
        return cls(
            build_qdrant_client(settings),
            collection_name=settings.response_qdrant_collection,
            dimensions=settings.response_embedding_dimensions,
            # Payload indexes only take effect on a Qdrant server, not in local mode.
            create_payload_indexes=bool(settings.response_qdrant_url.strip()),
        )

    async def ensure_collection(self) -> None:
        """Create the collection if missing; otherwise verify its vector size and distance."""
        with _qdrant_errors("collection setup"):
            if not await self._client.collection_exists(self._collection):
                await self._client.create_collection(
                    self._collection,
                    vectors_config=qmodels.VectorParams(
                        size=self._dimensions, distance=qmodels.Distance.COSINE
                    ),
                )
                logger.info(
                    "Created Qdrant collection=%s dimensions=%d",
                    self._collection,
                    self._dimensions,
                )
                if self._create_payload_indexes:
                    for field in _FILTER_FIELDS:
                        await self._client.create_payload_index(
                            self._collection, field, qmodels.PayloadSchemaType.KEYWORD
                        )
                return

            info = await self._client.get_collection(self._collection)
        self._verify_vector_params(info.config.params.vectors)

    def _verify_vector_params(self, vectors: Any) -> None:
        if not isinstance(vectors, qmodels.VectorParams):
            raise CollectionMismatchError(
                f"Collection {self._collection} must use a single unnamed vector"
            )
        if vectors.size != self._dimensions:
            raise CollectionMismatchError(
                f"Collection {self._collection} has vector size {vectors.size}, "
                f"expected {self._dimensions} (RESPONSE_EMBEDDING_DIMENSIONS)"
            )
        if vectors.distance != qmodels.Distance.COSINE:
            raise CollectionMismatchError(
                f"Collection {self._collection} uses {vectors.distance} distance, expected Cosine"
            )

    async def upsert(self, response: StoredResponse, vector: Sequence[float]) -> None:
        """Insert or replace one response; the point ID is `response.response_id`."""
        self._validate_vector(vector)
        point = qmodels.PointStruct(
            id=str(response.response_id),
            vector=list(vector),
            payload=response.model_dump(mode="json"),
        )
        with _qdrant_errors("upsert"):
            await self._client.upsert(self._collection, points=[point])

    async def retrieve(self, response_id: UUID) -> StoredResponse | None:
        with _qdrant_errors("retrieve"):
            records = await self._client.retrieve(self._collection, ids=[str(response_id)])
        if not records:
            return None
        return self._parse_payload(records[0].payload, point_id=records[0].id)

    async def set_approval_status(self, response_id: UUID, status: ApprovalStatus) -> None:
        """Sync a human (or auto) approval decision into the stored payload.

        Rejected replies then drop out of history; Approved ones become prompt examples.
        """
        if await self.retrieve(response_id) is None:
            raise ResponseNotStoredError(f"Response {response_id} is not stored in Qdrant")
        with _qdrant_errors("set_payload"):
            await self._client.set_payload(
                self._collection,
                payload={"approval_status": status.value},
                points=[str(response_id)],
            )

    async def search_brand_history(
        self,
        vector: Sequence[float],
        *,
        brand_name: str,
        limit: int = 1,
        exclude_review_id: str | None = None,
    ) -> list[SimilarityHit]:
        """Brand-level uniqueness history (M1): every non-rejected response of the brand."""
        return await self._search(
            vector,
            brand_name=brand_name,
            statuses=HISTORY_STATUSES,
            limit=limit,
            exclude_review_id=exclude_review_id,
        )

    async def search_store_history(
        self,
        vector: Sequence[float],
        *,
        brand_name: str,
        gbp_location_id: str,
        limit: int = 1,
        exclude_review_id: str | None = None,
    ) -> list[SimilarityHit]:
        """Store-level history, reported separately from the brand-level maximum (M1)."""
        if not gbp_location_id.strip():
            raise ValueError("gbp_location_id must not be blank for store-level search")
        return await self._search(
            vector,
            brand_name=brand_name,
            gbp_location_id=gbp_location_id,
            statuses=HISTORY_STATUSES,
            limit=limit,
            exclude_review_id=exclude_review_id,
        )

    async def search_approved_examples(
        self,
        vector: Sequence[float],
        *,
        brand_name: str,
        limit: int,
        exclude_review_id: str | None = None,
    ) -> list[SimilarityHit]:
        """Approved responses of the brand, for the prompt's "Previous Responses" (PDF D)."""
        return await self._search(
            vector,
            brand_name=brand_name,
            statuses=EXAMPLE_STATUSES,
            limit=limit,
            exclude_review_id=exclude_review_id,
        )

    async def close(self) -> None:
        await self._client.close()

    async def _search(
        self,
        vector: Sequence[float],
        *,
        brand_name: str,
        statuses: Collection[ApprovalStatus],
        limit: int,
        gbp_location_id: str | None = None,
        exclude_review_id: str | None = None,
    ) -> list[SimilarityHit]:
        if not brand_name.strip():
            raise ValueError("brand_name must not be blank")
        if limit < 0:
            raise ValueError("limit must not be negative")
        self._validate_vector(vector)
        if limit == 0:
            return []

        conditions: list[qmodels.Condition] = [
            qmodels.FieldCondition(key="brand_name", match=qmodels.MatchValue(value=brand_name)),
            qmodels.FieldCondition(
                key="approval_status",
                match=qmodels.MatchAny(any=sorted(status.value for status in statuses)),
            ),
        ]
        if gbp_location_id is not None:
            conditions.append(
                qmodels.FieldCondition(
                    key="gbp_location_id", match=qmodels.MatchValue(value=gbp_location_id)
                )
            )

        # A review's own earlier reply (e.g. on a re-run) is not another customer's history.
        must_not: list[qmodels.Condition] = []
        if exclude_review_id is not None:
            must_not.append(
                qmodels.FieldCondition(
                    key="review_id", match=qmodels.MatchValue(value=exclude_review_id)
                )
            )

        with _qdrant_errors("search"):
            result = await self._client.query_points(
                self._collection,
                query=list(vector),
                query_filter=qmodels.Filter(must=conditions, must_not=must_not or None),
                limit=limit,
                with_payload=True,
            )
        return [
            SimilarityHit(
                response=self._parse_payload(point.payload, point_id=point.id),
                # Cosine can be negative or drift past 1.0 by float error; uniqueness uses [0, 1].
                similarity=min(1.0, max(0.0, point.score)),
            )
            for point in result.points
        ]

    def _validate_vector(self, vector: Sequence[float]) -> None:
        if len(vector) != self._dimensions:
            raise InvalidVectorError(
                f"Vector has {len(vector)} dimensions, expected {self._dimensions}"
            )
        if not all(math.isfinite(value) for value in vector):
            raise InvalidVectorError("Vector contains non-finite values")

    @staticmethod
    def _parse_payload(payload: dict[str, Any] | None, *, point_id: Any) -> StoredResponse:
        try:
            return StoredResponse.model_validate(payload or {})
        except ValidationError as exc:
            raise InvalidPayloadError(f"Invalid payload for Qdrant point {point_id}") from exc
