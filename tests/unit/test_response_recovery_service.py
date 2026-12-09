"""Service-level tests for Qdrant missing-vector recovery during approve/reject."""

import asyncio
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from api.db.response_repository import ResponseNotFoundError, StoredResponseRow
from api.schemas import ResponseItem
from api.services import response_actions as responses_service
from api.services.response_actions import approve_response, reject_response
from api.services.response_jobs import ResponseRuntime
from core.agents.response_generator import (
    ApprovalTransitionError,
    ResponseDependencies,
    ResponseVectorStore,
    VectorStoreError,
)
from core.config import Settings
from core.embeddings import FakeEmbedder
from core.llm import FakeStructuredLLM, LLMRateLimitError
from core.publishing import MockGBPPublisher
from core.schemas import (
    ApprovalStatus,
    GeneratedReply,
    GuardrailStatus,
    PublishingStatus,
    ResponseOutput,
    ReviewInput,
    RowStatus,
    Sentiment,
    UniquenessResult,
)

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
RID = UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")


def _settings() -> Settings:
    return Settings(
        database_url="",
        response_qdrant_path=":memory:",
        response_embedding_provider="fake",
        response_embedding_dimensions=16,
    )


def _runtime(embedder: Any | None = None) -> ResponseRuntime:
    cfg = _settings()
    store = ResponseVectorStore.from_settings(cfg)
    deps = ResponseDependencies(
        llm=FakeStructuredLLM(),
        embedder=embedder or FakeEmbedder(16),
        store=store,
    )
    return ResponseRuntime(deps=deps, publisher=MockGBPPublisher(), settings=cfg)


def _review() -> ReviewInput:
    return ReviewInput(
        review_id="R901",
        gbp_location_id="locations/adyar",
        business_name="Urban Bistro - Adyar",
        brand_name="Urban Bistro",
        business_category="Restaurant",
        review_text="Great food and warm service!",
        star_rating=5,
    )


def _output(
    *,
    approval_status: ApprovalStatus = ApprovalStatus.Pending,
    publishing_status: PublishingStatus = PublishingStatus.Pending,
) -> ResponseOutput:
    return ResponseOutput(
        review_id="R901",
        business_name="Urban Bistro - Adyar",
        review_sentiment=Sentiment.Positive,
        status=RowStatus.Success,
        response_id=RID,
        reply=GeneratedReply(
            generated_response="Thank you for dining with us at Urban Bistro!",
            response_language="en",
            contextual_relevance=0.95,
            approval_required=False,
        ),
        uniqueness=UniquenessResult(
            max_similarity=0.1,
            store_max_similarity=0.1,
            uniqueness_score=0.9,
            threshold=0.85,
        ),
        attempts=1,
        guardrail_status=GuardrailStatus.Passed,
        approval_status=approval_status,
        publishing_status=publishing_status,
        published_at=NOW if publishing_status == PublishingStatus.Published else None,
        processing_date=NOW,
    )


def _wire_fake_db(
    monkeypatch: pytest.MonkeyPatch,
    initial_output: ResponseOutput,
) -> dict[str, ResponseOutput]:
    state: dict[str, ResponseOutput] = {"output": initial_output}
    review = _review()

    def _load(_session: Any, response_id: UUID) -> StoredResponseRow:
        assert response_id == RID
        return StoredResponseRow(output=state["output"], review=review, analysis=None)

    def _save(_session: Any, response_id: UUID, output: ResponseOutput) -> ResponseItem:
        assert response_id == RID
        state["output"] = output
        return ResponseItem.build(response_id, output, review)

    monkeypatch.setattr(responses_service, "load_response", _load)
    monkeypatch.setattr(responses_service, "_is_demo_response", lambda *_args: False)
    monkeypatch.setattr(responses_service, "_save", _save)
    return state


def test_approve_service_recovers_missing_qdrant_vector(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _run() -> None:
        runtime = _runtime()
        try:
            await runtime.deps.store.ensure_collection()
            state = _wire_fake_db(monkeypatch, _output())

            item = await approve_response(MagicMock(), runtime, RID)
            assert item.approval_status == ApprovalStatus.Approved
            assert state["output"].approval_status == ApprovalStatus.Approved

            stored = await runtime.deps.store.retrieve(RID)
            assert stored is not None
            assert stored.approval_status == ApprovalStatus.Approved
            assert stored.brand_name == "Urban Bistro"
            assert stored.gbp_location_id == "locations/adyar"
        finally:
            await runtime.close()

    asyncio.run(_run())


def test_reject_service_recovers_missing_qdrant_vector(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _run() -> None:
        runtime = _runtime()
        try:
            await runtime.deps.store.ensure_collection()
            state = _wire_fake_db(monkeypatch, _output())

            item = await reject_response(MagicMock(), runtime, RID, "Off brand")
            assert item.approval_status == ApprovalStatus.Rejected
            assert state["output"].rejection_reason == "Off brand"

            stored = await runtime.deps.store.retrieve(RID)
            assert stored is not None
            assert stored.approval_status == ApprovalStatus.Rejected
        finally:
            await runtime.close()

    asyncio.run(_run())


def test_missing_db_record_raises_before_touching_qdrant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _run() -> None:
        runtime = _runtime()
        try:
            def _missing(_session: Any, _response_id: UUID) -> StoredResponseRow:
                raise ResponseNotFoundError("not found")

            monkeypatch.setattr(responses_service, "load_response", _missing)
            with pytest.raises(ResponseNotFoundError):
                await approve_response(MagicMock(), runtime, RID)
        finally:
            await runtime.close()

    asyncio.run(_run())


def test_embedding_and_qdrant_failures_do_not_mutate_db(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _SlowFailEmbedder(FakeEmbedder):
        async def embed(self, texts: Any) -> list[list[float]]:
            raise LLMRateLimitError("quota exceeded")

    async def _run() -> None:
        bad_embed_runtime = _runtime(_SlowFailEmbedder(16))
        try:
            await bad_embed_runtime.deps.store.ensure_collection()
            state = _wire_fake_db(monkeypatch, _output())
            with pytest.raises(LLMRateLimitError):
                await approve_response(MagicMock(), bad_embed_runtime, RID)
            assert state["output"].approval_status == ApprovalStatus.Pending
        finally:
            await bad_embed_runtime.close()

        bad_qdrant_runtime = _runtime()
        try:
            await bad_qdrant_runtime.deps.store.ensure_collection()
            state = _wire_fake_db(monkeypatch, _output())

            async def _fail_upsert(*_args: object, **_kwargs: object) -> None:
                raise VectorStoreError("qdrant unavailable")

            bad_qdrant_runtime.deps.store.upsert = _fail_upsert  # type: ignore[method-assign]
            with pytest.raises(VectorStoreError):
                await reject_response(MagicMock(), bad_qdrant_runtime, RID, "reason")
            assert state["output"].approval_status == ApprovalStatus.Pending
        finally:
            await bad_qdrant_runtime.close()

    asyncio.run(_run())


def test_concurrent_approve_requests_prevent_duplicate_recovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    embed_calls = 0

    class _CountingEmbedder(FakeEmbedder):
        async def embed(self, texts: Any) -> list[list[float]]:
            nonlocal embed_calls
            embed_calls += 1
            await asyncio.sleep(0.02)
            return await super().embed(texts)

    async def _run() -> None:
        runtime = _runtime(_CountingEmbedder(16))
        try:
            await runtime.deps.store.ensure_collection()
            _wire_fake_db(monkeypatch, _output())

            results = await asyncio.gather(
                approve_response(MagicMock(), runtime, RID),
                approve_response(MagicMock(), runtime, RID),
                return_exceptions=True,
            )
            successes = [r for r in results if isinstance(r, ResponseItem)]
            errors = [r for r in results if isinstance(r, ApprovalTransitionError)]
            assert len(successes) == 1
            assert len(errors) == 1
            assert embed_calls == 1
        finally:
            await runtime.close()

    asyncio.run(_run())


def test_published_response_is_protected_even_when_vector_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _run() -> None:
        runtime = _runtime()
        try:
            await runtime.deps.store.ensure_collection()
            _wire_fake_db(
                monkeypatch,
                _output(
                    approval_status=ApprovalStatus.Approved,
                    publishing_status=PublishingStatus.Published,
                ),
            )
            with pytest.raises(ApprovalTransitionError):
                await reject_response(MagicMock(), runtime, RID, "cannot reject published")
            assert await runtime.deps.store.retrieve(RID) is None
        finally:
            await runtime.close()

    asyncio.run(_run())
