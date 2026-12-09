"""Human approval workflow for Agent 4 replies (PDF FR 12-14): approve, reject, edit, publish.

Pure transition functions validate the current state and return a new `ResponseOutput`.
`ResponseApprovalActions` adds the side effects: Qdrant status sync, re-embedding an
edited reply, and the publisher call. Persisting the returned output is the caller's job.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from core.agents.response_generator.errors import (
    ApprovalTransitionError,
    ResponseNotStoredError,
)
from core.agents.response_generator.uniqueness import (
    BatchMemory,
    UniquenessChecker,
    low_uniqueness_reason,
)
from core.agents.response_generator.vector_store import ResponseVectorStore
from core.config import Settings
from core.embeddings import Embedder
from core.guardrails import check_reply, check_review, evaluate_guardrails
from core.publishing import Publisher
from core.schemas import (
    ApprovalStatus,
    GeneratedReply,
    PublishingStatus,
    PublishRequest,
    PublishResult,
    ResponseOutput,
    ResponseRequest,
    ReviewInput,
    RowStatus,
    StoredResponse,
    UniquenessCheck,
)

EDITED_REASON = "Edited by a human reviewer; approve the edited reply explicitly"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _require_success(output: ResponseOutput, action: str) -> None:
    if output.status != RowStatus.Success or output.reply is None:
        raise ApprovalTransitionError(f"Cannot {action} a Failed response (no reply)")


def _require_unpublished(output: ResponseOutput, action: str) -> None:
    if output.publishing_status == PublishingStatus.Published:
        raise ApprovalTransitionError(f"Cannot {action} a response that is already Published")


def approve(output: ResponseOutput, *, now: datetime) -> ResponseOutput:
    """Pending -> Approved. A human approval also covers Flagged replies (PDF C)."""
    _require_success(output, "approve")
    if output.approval_status != ApprovalStatus.Pending:
        raise ApprovalTransitionError(
            f"Only a Pending response can be approved (current: {output.approval_status.value})"
        )
    return ResponseOutput.model_validate(
        {**output.model_dump(), "approval_status": ApprovalStatus.Approved, "reviewed_at": now}
    )


def reject(output: ResponseOutput, *, reason: str | None, now: datetime) -> ResponseOutput:
    """Pending or Approved (not yet Published) -> Rejected; also undoes an auto-approval."""
    _require_success(output, "reject")
    _require_unpublished(output, "reject")
    if output.approval_status == ApprovalStatus.Rejected:
        raise ApprovalTransitionError("Response is already Rejected")
    clean_reason = reason.strip() if reason else None
    return ResponseOutput.model_validate(
        {
            **output.model_dump(),
            "approval_status": ApprovalStatus.Rejected,
            "auto_approved": False,
            "rejection_reason": clean_reason or None,
            "reviewed_at": now,
        }
    )


def ensure_editable(output: ResponseOutput) -> None:
    """Edits are allowed until the reply is Rejected or Published."""
    _require_success(output, "edit")
    _require_unpublished(output, "edit")
    if output.approval_status == ApprovalStatus.Rejected:
        raise ApprovalTransitionError("Cannot edit a Rejected response")


def apply_edit(
    output: ResponseOutput,
    request: ResponseRequest,
    *,
    text: str,
    uniqueness: UniquenessCheck,
    now: datetime,
) -> ResponseOutput:
    """Replace the reply text and re-run the rule guardrails on it.

    The result is always Pending with approval required, so an edit never publishes without
    an explicit approval of the new text. The LLM judge is not re-run on human text.
    """
    ensure_editable(output)
    if output.reply is None:
        raise ApprovalTransitionError("Cannot edit a response without a reply")
    reply = GeneratedReply.model_validate(
        {**output.reply.model_dump(), "generated_response": text}
    )
    review_findings = check_review(request.review, request.analysis)
    reply_findings = check_reply(
        reply.generated_response,
        review_text=request.review.review_text,
        reply_language=reply.response_language,
    )
    outcome = evaluate_guardrails(review_findings, reply_findings, None, judge_error=None)
    low_uniqueness = uniqueness.needs_regeneration
    reasons = [EDITED_REASON, *outcome.manual_review_reasons]
    if low_uniqueness:
        reasons.append(low_uniqueness_reason(uniqueness, attempts=output.attempts))
    return ResponseOutput.model_validate(
        {
            **output.model_dump(),
            "reply": reply,
            "uniqueness": uniqueness.result,
            "store_check_skipped": uniqueness.store_check_skipped,
            "guardrail_status": outcome.status,
            "guardrail_findings": outcome.findings,
            "approval_required": True,
            "manual_review_reasons": reasons,
            "approval_status": ApprovalStatus.Pending,
            "auto_approved": False,
            "low_uniqueness": low_uniqueness,
            "edited": True,
            "reviewed_at": now,
        }
    )


def ensure_publishable(output: ResponseOutput) -> None:
    """Only Approved replies are published; a Failed publish may be retried."""
    _require_success(output, "publish")
    if output.approval_status != ApprovalStatus.Approved:
        raise ApprovalTransitionError(
            f"Only an Approved response can be published (current: {output.approval_status.value})"
        )
    _require_unpublished(output, "publish")


def apply_publish_result(output: ResponseOutput, result: PublishResult) -> ResponseOutput:
    """Set Publishing Status, Published Date and Error Details from the publisher result."""
    ensure_publishable(output)
    if result.success:
        update = {
            "publishing_status": PublishingStatus.Published,
            "published_at": result.published_at,
            "published_reply_id": result.published_reply_id,
            "error_details": None,
        }
    else:
        update = {
            "publishing_status": PublishingStatus.Failed,
            "published_at": None,
            "published_reply_id": None,
            "error_details": result.error,
        }
    return ResponseOutput.model_validate({**output.model_dump(), **update})


class ResponseApprovalActions:
    """Approval workflow with side effects. Qdrant is updated before the caller persists the
    returned output, so a failed Qdrant call leaves the database unchanged."""

    def __init__(
        self,
        *,
        store: ResponseVectorStore,
        embedder: Embedder,
        publisher: Publisher,
        settings: Settings,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._checker = UniquenessChecker(embedder, store, settings.response_similarity_threshold)
        self._publisher = publisher
        self._now = now

    async def approve(
        self, output: ResponseOutput, *, review: ReviewInput | None = None
    ) -> ResponseOutput:
        approved = approve(output, now=self._now())
        await self._sync(approved, review=review)
        return approved

    async def reject(
        self,
        output: ResponseOutput,
        *,
        reason: str | None,
        review: ReviewInput | None = None,
    ) -> ResponseOutput:
        rejected = reject(output, reason=reason, now=self._now())
        await self._sync(rejected, review=review)
        return rejected

    async def edit(
        self, output: ResponseOutput, request: ResponseRequest, *, text: str
    ) -> ResponseOutput:
        """Re-score uniqueness of the edited text and replace the stored Qdrant point."""
        ensure_editable(output)
        if output.response_id is None or output.reply is None:
            raise ApprovalTransitionError("Cannot edit a response without a stored reply")
        review = request.review
        check = await self._checker.check(
            text,
            review_id=review.review_id,
            brand_voice=request.brand_voice,
            brand_name=review.brand_name,
            gbp_location_id=review.gbp_location_id,
            batch=BatchMemory(),
        )
        edited = apply_edit(output, request, text=text, uniqueness=check, now=self._now())
        stored = StoredResponse(
            response_id=output.response_id,
            review_id=review.review_id,
            brand_name=review.brand_name,
            business_name=review.business_name,
            gbp_location_id=review.gbp_location_id,
            approval_status=ApprovalStatus.Pending,
            generated_response=text,
            response_language=output.reply.response_language,
            created_at=self._now(),
        )
        await self._store.upsert(stored, check.vector)
        return edited

    async def publish(
        self, output: ResponseOutput, *, gbp_location_id: str | None
    ) -> ResponseOutput:
        ensure_publishable(output)
        if output.response_id is None or output.reply is None:
            raise ApprovalTransitionError("Cannot publish a response without a stored reply")
        result = await self._publisher.publish(
            PublishRequest(
                response_id=output.response_id,
                review_id=output.review_id,
                gbp_location_id=gbp_location_id,
                reply_text=output.reply.generated_response,
            )
        )
        return apply_publish_result(output, result)

    async def sync_auto_approved(self, outputs: Sequence[ResponseOutput]) -> int:
        """Generation stores every reply as Pending; mark auto-approved ones Approved."""
        synced = 0
        for output in outputs:
            if output.auto_approved and output.response_id is not None:
                await self._store.set_approval_status(output.response_id, ApprovalStatus.Approved)
                synced += 1
        return synced

    async def _sync(self, output: ResponseOutput, *, review: ReviewInput | None = None) -> None:
        if output.response_id is None:
            raise ApprovalTransitionError("Response has no stored reply to sync")
        if review is not None:
            await self._store.ensure_collection()
        try:
            await self._store.set_approval_status(output.response_id, output.approval_status)
        except ResponseNotStoredError:
            if review is None:
                raise
            await self._restore_and_sync(output, review)

    async def _restore_and_sync(self, output: ResponseOutput, review: ReviewInput) -> None:
        """Recreate a missing Qdrant point from persisted response + review metadata."""
        if output.response_id is None or output.reply is None:
            raise ApprovalTransitionError("Response has no stored reply to restore")
        vectors = await self._embedder.embed([output.reply.generated_response])
        await self._store.ensure_collection()
        stored = StoredResponse(
            response_id=output.response_id,
            review_id=review.review_id,
            brand_name=review.brand_name,
            business_name=review.business_name,
            gbp_location_id=review.gbp_location_id,
            approval_status=output.approval_status,
            generated_response=output.reply.generated_response,
            response_language=output.reply.response_language,
            created_at=output.processing_date,
        )
        await self._store.upsert(stored, vectors[0])
