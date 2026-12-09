"""Agent 4 approval workflow: pure transitions and Qdrant-synced actions."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest

from core.agents.response_generator import (
    EDITED_REASON,
    ApprovalTransitionError,
    ResponseApprovalActions,
    ResponseNotStoredError,
    apply_publish_result,
    approve,
    ensure_publishable,
    reject,
)
from core.embeddings import FakeEmbedder
from core.publishing import MISSING_LOCATION_ERROR, MockGBPPublisher
from core.schemas import (
    ApprovalStatus,
    GuardrailCategory,
    GuardrailStatus,
    PublishingStatus,
    PublishResult,
    ResponseOutput,
    RowStatus,
    Sentiment,
    StoredResponse,
    UniquenessResult,
)
from tests.unit.response_helpers import NOW, ScriptedLLM, dependencies, reply, request, settings

RESPONSE_ID = UUID("11111111-2222-3333-4444-555555555555")


def _output(**overrides: Any) -> ResponseOutput:
    data: dict[str, Any] = {
        "review_id": "R201",
        "business_name": "ABC Cafe - Anna Nagar",
        "review_sentiment": Sentiment.Positive,
        "status": RowStatus.Success,
        "response_id": RESPONSE_ID,
        "reply": reply("Thank you for the kind words about our staff!"),
        "uniqueness": UniquenessResult(
            max_similarity=0.2, store_max_similarity=0.1, uniqueness_score=0.8, threshold=0.85
        ),
        "attempts": 1,
        "guardrail_status": GuardrailStatus.Passed,
        "processing_date": NOW,
    }
    data.update(overrides)
    return ResponseOutput.model_validate(data)


def _failed() -> ResponseOutput:
    return ResponseOutput(
        review_id="R209",
        business_name="ABC Cafe - Anna Nagar",
        status=RowStatus.Failed,
        error_details="Agent 3 analysis failed: x",
        processing_date=NOW,
    )


def _published() -> ResponseOutput:
    return _output(
        approval_status=ApprovalStatus.Approved,
        publishing_status=PublishingStatus.Published,
        published_at=NOW,
    )


# --- pure transitions -------------------------------------------------------------------


def test_approve_pending() -> None:
    approved = approve(_output(), now=NOW)
    assert approved.approval_status == ApprovalStatus.Approved
    assert approved.reviewed_at == NOW


def test_approve_flagged_reply_is_allowed_for_humans() -> None:
    from core.schemas import GuardrailFinding

    finding = GuardrailFinding(source="rule", category=GuardrailCategory.LegalComplaint, reason="x")
    flagged = _output(
        guardrail_status=GuardrailStatus.Flagged,
        guardrail_findings=[finding],
        approval_required=True,
        manual_review_reasons=["Legal Complaint: x"],
    )
    assert approve(flagged, now=NOW).approval_status == ApprovalStatus.Approved


@pytest.mark.parametrize(
    "output",
    [
        _output(approval_status=ApprovalStatus.Approved),
        _output(approval_status=ApprovalStatus.Rejected),
        _failed(),
    ],
)
def test_approve_rejects_invalid_states(output: ResponseOutput) -> None:
    with pytest.raises(ApprovalTransitionError):
        approve(output, now=NOW)


def test_reject_pending_and_auto_approved() -> None:
    rejected = reject(_output(), reason="  Too generic  ", now=NOW)
    assert rejected.approval_status == ApprovalStatus.Rejected
    assert rejected.rejection_reason == "Too generic"

    auto = _output(approval_status=ApprovalStatus.Approved, auto_approved=True)
    undone = reject(auto, reason=None, now=NOW)
    assert undone.approval_status == ApprovalStatus.Rejected
    assert undone.auto_approved is False and undone.rejection_reason is None


@pytest.mark.parametrize(
    "output", [_published(), _output(approval_status=ApprovalStatus.Rejected), _failed()]
)
def test_reject_invalid_states(output: ResponseOutput) -> None:
    with pytest.raises(ApprovalTransitionError):
        reject(output, reason="no", now=NOW)


def test_publish_requires_approved_and_unpublished() -> None:
    for output in (_output(), _output(approval_status=ApprovalStatus.Rejected), _published()):
        with pytest.raises(ApprovalTransitionError):
            ensure_publishable(output)


def test_apply_publish_success_and_failure_then_retry() -> None:
    approved = _output(approval_status=ApprovalStatus.Approved)
    failed = apply_publish_result(approved, PublishResult(success=False, error="boom"))
    assert failed.publishing_status == PublishingStatus.Failed
    assert failed.error_details == "boom" and failed.published_at is None

    ok = PublishResult(success=True, published_at=NOW, published_reply_id="mock-1")
    published = apply_publish_result(failed, ok)
    assert published.publishing_status == PublishingStatus.Published
    assert published.published_at == NOW and published.published_reply_id == "mock-1"
    assert published.error_details is None


def test_rejection_reason_only_on_rejected() -> None:
    with pytest.raises(ValueError, match="rejection_reason"):
        _output(rejection_reason="x")


# --- actions with Qdrant ----------------------------------------------------------------


def _run_actions(
    test: Callable[[ResponseApprovalActions, Any], Awaitable[None]],
    *,
    publisher: MockGBPPublisher | None = None,
) -> None:
    async def _main() -> None:
        deps = dependencies(ScriptedLLM(lambda prompt: reply("unused")))
        await deps.store.ensure_collection()
        actions = ResponseApprovalActions(
            store=deps.store,
            embedder=deps.embedder,
            publisher=publisher or MockGBPPublisher(now=lambda: NOW),
            settings=settings(),
            now=lambda: NOW,
        )
        try:
            await test(actions, deps)
        finally:
            await deps.close()

    asyncio.run(_main())


async def _store_pending(deps: Any, text: str = "Thank you for the kind words about our staff!"):
    vector = (await deps.embedder.embed([text]))[0]
    stored = StoredResponse(
        response_id=RESPONSE_ID,
        review_id="R201",
        brand_name="ABC Cafe",
        business_name="ABC Cafe - Anna Nagar",
        gbp_location_id="locations/anna-nagar",
        approval_status=ApprovalStatus.Pending,
        generated_response=text,
        response_language="en",
        created_at=NOW,
    )
    await deps.store.upsert(stored, vector)


def test_approve_and_reject_sync_qdrant() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        await _store_pending(deps)
        approved = await actions.approve(_output())
        stored = await deps.store.retrieve(RESPONSE_ID)
        assert stored.approval_status == ApprovalStatus.Approved

        rejected = await actions.reject(approved, reason="changed mind")
        stored = await deps.store.retrieve(RESPONSE_ID)
        assert stored.approval_status == ApprovalStatus.Rejected
        assert rejected.rejection_reason == "changed mind"

    _run_actions(_test)


def test_approve_fails_when_point_missing() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        with pytest.raises(ResponseNotStoredError):
            await actions.approve(_output())

    _run_actions(_test)


def test_sync_auto_approved_marks_only_auto_rows() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        await _store_pending(deps)
        auto = _output(approval_status=ApprovalStatus.Approved, auto_approved=True)
        count = await actions.sync_auto_approved([auto, _failed()])
        assert count == 1
        stored = await deps.store.retrieve(RESPONSE_ID)
        assert stored.approval_status == ApprovalStatus.Approved

    _run_actions(_test)


def test_edit_rechecks_guardrails_and_replaces_point() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        await _store_pending(deps)
        auto = _output(approval_status=ApprovalStatus.Approved, auto_approved=True)
        text = "So sorry! We will refund you within 24 hours."
        edited = await actions.edit(auto, request("R201", "Good Staff"), text=text)

        assert edited.edited is True
        assert edited.reply is not None and edited.reply.generated_response == text
        assert edited.approval_status == ApprovalStatus.Pending
        assert edited.auto_approved is False and edited.approval_required is True
        assert edited.guardrail_status == GuardrailStatus.Flagged
        categories = {f.category for f in edited.guardrail_findings}
        assert GuardrailCategory.RefundOrCompensationPromise in categories
        assert edited.manual_review_reasons[0] == EDITED_REASON

        stored = await deps.store.retrieve(RESPONSE_ID)
        assert stored.generated_response == text
        assert stored.approval_status == ApprovalStatus.Pending

    _run_actions(_test)


def test_edit_clean_text_passes_guardrails() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        await _store_pending(deps)
        text = "Our team loved hearing that the staff made your evening special."
        edited = await actions.edit(_output(), request("R201", "Good Staff"), text=text)
        assert edited.guardrail_status == GuardrailStatus.Passed
        assert edited.uniqueness is not None

    _run_actions(_test)


@pytest.mark.parametrize(
    "output", [_published(), _output(approval_status=ApprovalStatus.Rejected), _failed()]
)
def test_edit_invalid_states(output: ResponseOutput) -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        with pytest.raises(ApprovalTransitionError):
            await actions.edit(output, request("R201", "Good Staff"), text="New text")

    _run_actions(_test)


def test_publish_success_and_missing_location() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        approved = _output(approval_status=ApprovalStatus.Approved)
        published = await actions.publish(approved, gbp_location_id="locations/anna-nagar")
        assert published.publishing_status == PublishingStatus.Published
        assert published.published_at == NOW

        failed = await actions.publish(approved, gbp_location_id=None)
        assert failed.publishing_status == PublishingStatus.Failed
        assert failed.error_details == MISSING_LOCATION_ERROR

        with pytest.raises(ApprovalTransitionError):
            await actions.publish(_output(), gbp_location_id="locations/anna-nagar")

    _run_actions(_test)


def test_embedder_dimension_mismatch_rejected() -> None:
    async def _main() -> None:
        deps = dependencies(ScriptedLLM(lambda prompt: reply("unused")))
        try:
            with pytest.raises(ValueError, match="dimensions"):
                ResponseApprovalActions(
                    store=deps.store,
                    embedder=FakeEmbedder(8),
                    publisher=MockGBPPublisher(),
                    settings=settings(),
                )
        finally:
            await deps.close()

    asyncio.run(_main())


def test_approve_recovers_missing_qdrant_point_when_review_provided() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        rev = request("R201", "Good Staff").review
        approved = await actions.approve(_output(), review=rev)
        assert approved.approval_status == ApprovalStatus.Approved

        stored = await deps.store.retrieve(RESPONSE_ID)
        assert stored is not None
        assert stored.response_id == RESPONSE_ID
        assert stored.review_id == "R201"
        assert stored.brand_name == rev.brand_name
        assert stored.business_name == rev.business_name
        assert stored.gbp_location_id == rev.gbp_location_id
        assert stored.approval_status == ApprovalStatus.Approved
        assert stored.generated_response == "Thank you for the kind words about our staff!"
        assert stored.response_language == "en"

    _run_actions(_test)


def test_reject_recovers_missing_qdrant_point_when_review_provided() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        rev = request("R201", "Good Staff").review
        rejected = await actions.reject(_output(), reason="Too generic", review=rev)
        assert rejected.approval_status == ApprovalStatus.Rejected
        assert rejected.rejection_reason == "Too generic"

        stored = await deps.store.retrieve(RESPONSE_ID)
        assert stored is not None
        assert stored.approval_status == ApprovalStatus.Rejected

    _run_actions(_test)


def test_recovery_preserves_approved_and_published_protections() -> None:
    async def _test(actions: ResponseApprovalActions, deps: Any) -> None:
        rev = request("R201", "Good Staff").review
        with pytest.raises(ApprovalTransitionError):
            await actions.approve(_output(approval_status=ApprovalStatus.Approved), review=rev)
        with pytest.raises(ApprovalTransitionError):
            await actions.reject(_published(), reason="nope", review=rev)
        assert await deps.store.retrieve(RESPONSE_ID) is None

    _run_actions(_test)


def test_recovery_propagates_embedding_and_qdrant_errors() -> None:
    from core.agents.response_generator import VectorStoreError
    from core.llm import LLMRateLimitError

    class _FailingEmbedder(FakeEmbedder):
        async def embed(self, texts: Any) -> list[list[float]]:
            raise LLMRateLimitError("embedder down")

    async def _main() -> None:
        deps = dependencies(ScriptedLLM(lambda prompt: reply("unused")))
        rev = request("R201", "Good Staff").review
        try:
            await deps.store.ensure_collection()
            actions_bad_embed = ResponseApprovalActions(
                store=deps.store,
                embedder=_FailingEmbedder(deps.store.dimensions),
                publisher=MockGBPPublisher(),
                settings=settings(),
            )
            with pytest.raises(LLMRateLimitError):
                await actions_bad_embed.approve(_output(), review=rev)
            assert await deps.store.retrieve(RESPONSE_ID) is None

            async def _fail_upsert(*_args: object, **_kwargs: object) -> None:
                raise VectorStoreError("qdrant write failed")

            deps.store.upsert = _fail_upsert  # type: ignore[method-assign]
            actions_bad_upsert = ResponseApprovalActions(
                store=deps.store,
                embedder=deps.embedder,
                publisher=MockGBPPublisher(),
                settings=settings(),
            )
            with pytest.raises(VectorStoreError):
                await actions_bad_upsert.reject(_output(), reason="x", review=rev)
        finally:
            await deps.close()

    asyncio.run(_main())
